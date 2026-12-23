"""Pagos de planes con una pasarela falsa: cobro, confirmación, aviso firmado y vencimiento."""

import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, update
from sqlalchemy.pool import StaticPool

from app.configuracion import Configuracion, configurar
from app.main import crear_app
from app.pasarela import MercadoPago
from app.modelos import historial_planes, metadatos, pagos, planes, suscripcion

TOKEN = "secreto-prueba"
SECRETO = "secreto-del-aviso"
CSRF = {"X-CSRF-TOKEN": "csrf"}
PUBLICA = "https://frontend.ejemplo"


def _plan(identificador, codigo, nombre, mensual, anual, cuentas):
    return {"id": identificador, "codigo": codigo, "nombre": nombre, "descripcion": "",
            "precio_mensual": mensual, "precio_anual": anual, "moneda": "PEN", "nivel_ia": codigo,
            "orden": identificador, "limites": {"cuentas_internas": cuentas}, "funciones": {}}


class PasarelaFalsa:
    """Responde como la API de Orders de Mercado Pago a lo que usa el servicio."""

    def __init__(self):
        self.cobros = []      # cuerpos recibidos al crear cada orden
        self.cabeceras = []
        self.ordenes = {}
        self.consultas = []
        self.caida = False
        self.auditoria = []
        self.pagos = 0
        self.anuladas = []
        self.no_anula = False
        self.rechaza_datos_extra = False
        self.rechazados = []

    def pagar(self, referencia, estado="approved", monto=None, moneda="PEN"):
        """Añade un intento a la orden de esa referencia y devuelve el id de la orden."""
        orden = next(o for o in self.ordenes.values() if o["external_reference"] == referencia)
        self.pagos += 1
        situacion = {"approved": "processed", "rejected": "failed", "pending": "processing"}[estado]
        importe = orden["total_amount"] if monto is None else f"{monto:.2f}"
        orden["currency"] = moneda
        orden["transactions"]["payments"].append({
            "id": f"PAY{self.pagos:026d}", "status": situacion, "status_detail": situacion,
            "amount": importe, "paid_amount": importe if estado == "approved" else "0.00",
            "payment_method": {"id": "master", "type": "credit_card", "installments": 1}})
        return orden["id"]

    def __call__(self, solicitud: httpx.Request) -> httpx.Response:
        host, ruta = solicitud.url.host, solicitud.url.path
        if host == "auditoria.interno":
            self.auditoria.append(json.loads(solicitud.content)["carga"])
            return httpx.Response(200, json={"recibido": True})
        if host == "api.mercadopago.com":
            assert solicitud.headers["authorization"] == "Bearer TOKEN-DE-PRUEBA"
            if self.caida:
                raise httpx.ConnectError("sin red", request=solicitud)
            if ruta == "/v1/orders" and solicitud.method == "POST":
                cuerpo = json.loads(solicitud.content)
                if self.rechaza_datos_extra and ("payer" in cuerpo or "statement_descriptor" in cuerpo["config"]):
                    self.rechazados.append(cuerpo)
                    return httpx.Response(400, json={"message": "campo no admitido"})
                self.cobros.append(cuerpo)
                self.cabeceras.append(solicitud.headers)
                identificador = f"ORD{len(self.cobros):026d}"
                self.ordenes[identificador] = {
                    **cuerpo, "id": identificador, "status": "created", "currency": "PEN",
                    "transactions": {"payments": []}}
                return httpx.Response(201, json={
                    "id": identificador, "checkout_url": f"https://pagar.ejemplo/{len(self.cobros)}"})
            if ruta.endswith("/cancel"):
                orden = self.ordenes.get(ruta.split("/")[-2])
                cobrada = orden and any(p["status"] == "processed"
                                        for p in orden["transactions"]["payments"])
                if self.no_anula or not orden or cobrada or orden["status"] == "canceled":
                    return httpx.Response(409, json={})
                assert solicitud.headers["x-idempotency-key"]
                orden["status"] = "canceled"
                self.anuladas.append(orden["id"])
                return httpx.Response(200, json=orden)
            self.consultas.append(ruta)
            orden = self.ordenes.get(ruta.removeprefix("/v1/orders/"))
            return httpx.Response(200, json=orden) if orden else httpx.Response(404, json={})
        cookie = solicitud.headers.get("cookie", "")
        if "uc_access=" not in cookie:
            return httpx.Response(401, json={"mensaje": "Sesión terminada."})
        if solicitud.method == "POST" and solicitud.headers.get("x-csrf-token") != "csrf":
            return httpx.Response(419, json={"mensaje": "Solicitud no válida."})
        rol = cookie.split("uc_access=")[1].split(";")[0]
        return httpx.Response(200, json={"usuario": {"id": 7, "rol": rol, "nombre": "Ana Pérez Rojas",
                                                      "correo": "ana@ejemplo.pe"}})


def _motor(plan_inicial=1):
    motor = create_engine("sqlite://", connect_args={"check_same_thread": False},
                          poolclass=StaticPool).execution_options(
        schema_translate_map={"uc_suscripciones": None})
    metadatos.create_all(motor)
    with motor.begin() as db:
        db.execute(planes.insert(), [
            _plan(1, "basico", "Básico", 0, 0, 8),
            _plan(2, "municipal", "Municipal", 199, 2388, 25),
            _plan(3, "integral", "Integral", 349, 4188, 80)])
        db.execute(suscripcion.insert().values(id=1, plan_id=plan_inicial))
    return motor


def _abrir(motor, falsa, activos=True, **extra):
    config = Configuracion(
        "sqlite://", "http://identidad.interno", TOKEN, "http://auditoria.interno",
        pagos_activos=activos, mp_token="TOKEN-DE-PRUEBA", mp_secreto=SECRETO,
        url_publica=PUBLICA, **extra)
    return TestClient(crear_app(config, httpx.MockTransport(falsa), motor))


@pytest.fixture
def entorno():
    motor, falsa = _motor(), PasarelaFalsa()
    with _abrir(motor, falsa) as cliente:
        cliente.cookies.set("uc_access", "Administrador")
        yield cliente, motor, falsa
    motor.dispose()


def cobrar(cliente, plan="municipal", periodo="mensual"):
    return cliente.post("/suscripcion/pagos", json={"plan": plan, "periodo": periodo}, headers=CSRF)


def verificar(cliente, pago_id):
    return cliente.post(f"/suscripcion/pagos/{pago_id}/verificar", json={}, headers=CSRF)


def actual(cliente):
    return cliente.get("/suscripcion").json()


def dias_hasta(fecha):
    return (datetime.fromisoformat(fecha) - datetime.now(timezone.utc)).total_seconds() / 86400


def filas(motor, tabla):
    with motor.connect() as db:
        return db.execute(select(tabla)).mappings().all()


@pytest.mark.parametrize(("periodo", "monto"), [("mensual", 199), ("anual", 2388)])
def test_el_monto_sale_de_la_base(entorno, periodo, monto):
    cliente, motor, falsa = entorno
    respuesta = cliente.post("/suscripcion/pagos", headers=CSRF,
                             json={"plan": "municipal", "periodo": periodo, "monto": 1})
    assert respuesta.status_code == 201
    pago_id = respuesta.json()["id"]
    assert respuesta.json()["url"] == "https://pagar.ejemplo/1"
    cobro = falsa.cobros[0]
    importe = f"{monto}.00"
    assert cobro["total_amount"] == importe
    (articulo,) = cobro["items"]
    assert (articulo["quantity"], articulo["unit_price"]) == (1, importe)
    assert (cobro["type"], cobro["processing_mode"]) == ("online", "manual")
    assert cobro["external_reference"] == pago_id
    enlaces = cobro["config"]["online"]
    assert enlaces["success_url"] == f"{PUBLICA}/administrador/plan?pago={pago_id}"
    assert enlaces["auto_return"] == "approved"
    assert falsa.cabeceras[0]["x-idempotency-key"] == pago_id
    (fila,) = filas(motor, pagos)
    assert (fila["estado"], fila["monto"], fila["usuario_id"]) == ("PENDIENTE", monto, 7)
    assert actual(cliente)["plan"]["codigo"] == "basico"  # crear el cobro no activa nada


def test_la_orden_lleva_los_datos_del_comprador_y_del_item(entorno):
    cliente, _, falsa = entorno
    pago_id = cobrar(cliente, "integral", "anual").json()["id"]
    cobro = falsa.cobros[0]
    assert cobro["payer"] == {"email": "ana@ejemplo.pe", "first_name": "Ana",
                              "last_name": "Pérez Rojas"}
    assert cobro["config"]["statement_descriptor"] == "URBANCLOUD AI"
    (articulo,) = cobro["items"]
    assert articulo["category_id"] == "services"
    assert articulo["external_code"] == "integral-anual"
    assert "Integral" in articulo["description"] and "anual" in articulo["description"]
    assert cobro["external_reference"] == pago_id


def test_el_pagador_sin_apellido_o_sin_correo():
    pasarela = MercadoPago(None, Configuracion("sqlite://", "http://identidad.interno", TOKEN))
    assert pasarela._pagador({"correo": "a@b.pe", "nombre": "Ana"}) == {
        "email": "a@b.pe", "first_name": "Ana"}
    assert pasarela._pagador({"correo": "a@b.pe"}) == {"email": "a@b.pe"}
    assert pasarela._pagador({"nombre": "Ana"}) is None
    assert pasarela._pagador(None) is None


def test_en_pruebas_se_envia_el_correo_de_comprador_configurado():
    motor, falsa = _motor(), PasarelaFalsa()
    with _abrir(motor, falsa, mp_correo_comprador="comprador@prueba.test") as cliente:
        cliente.cookies.set("uc_access", "Administrador")
        assert cobrar(cliente).status_code == 201
    motor.dispose()
    assert falsa.cobros[0]["payer"] == {"email": "comprador@prueba.test", "first_name": "Ana",
                                        "last_name": "Pérez Rojas"}


def test_si_la_pasarela_rechaza_los_datos_extra_se_cobra_con_el_cuerpo_minimo(entorno):
    cliente, motor, falsa = entorno
    falsa.rechaza_datos_extra = True
    respuesta = cobrar(cliente)
    assert respuesta.status_code == 201
    assert len(falsa.rechazados) == 1
    cobro = falsa.cobros[0]
    assert "payer" not in cobro and "statement_descriptor" not in cobro["config"]
    assert set(cobro["items"][0]) == {"title", "quantity", "unit_price"}
    assert falsa.cabeceras[0]["x-idempotency-key"] == f"{respuesta.json()['id']}-minimo"
    (fila,) = filas(motor, pagos)
    assert fila["estado"] == "PENDIENTE"


def test_quien_puede_pagar_y_que(entorno):
    cliente, motor, _ = entorno
    assert cliente.post("/suscripcion/pagos",
                        json={"plan": "municipal", "periodo": "mensual"}).status_code == 419
    assert cobrar(cliente, "basico").status_code == 422
    assert cobrar(cliente, "otro").status_code == 404
    assert cobrar(cliente, periodo="semanal").status_code == 422
    cliente.cookies.set("uc_access", "Supervisor")
    assert cobrar(cliente).status_code == 403
    assert cliente.get("/suscripcion/pagos").status_code == 403
    assert filas(motor, pagos) == []


def test_pago_aprobado_activa_el_plan_una_sola_vez(entorno):
    cliente, motor, falsa = entorno
    pago_id = cobrar(cliente).json()["id"]
    falsa.pagar(pago_id)
    respuesta = verificar(cliente, pago_id)
    assert respuesta.json()["estado"] == "APROBADO"
    estado = actual(cliente)
    assert estado["plan"]["codigo"] == "municipal" and estado["periodo"] == "mensual"
    assert 29.9 < dias_hasta(estado["vence_en"]) <= 30
    assert verificar(cliente, pago_id).json()["vence_en"] == respuesta.json()["vence_en"]
    assert actual(cliente)["vence_en"] == estado["vence_en"]
    assert len(filas(motor, historial_planes)) == 1
    assert [a["accion"] for a in falsa.auditoria] == ["pago_aprobado"]
    assert falsa.auditoria[0]["valores_nuevos"]["monto"] == 199
    listado = cliente.get("/suscripcion/pagos").json()["pagos"]
    assert listado[0]["nombre"] == "Municipal" and listado[0]["estado"] == "APROBADO"
    # Salen en la constancia del pago.
    assert listado[0]["operacion"] and listado[0]["medio"] == "credit_card:master"


def test_verificar_consulta_la_orden_guardada(entorno):
    cliente, _, falsa = entorno
    pago_id = cobrar(cliente).json()["id"]
    assert verificar(cliente, pago_id).json()["estado"] == "PENDIENTE"
    falsa.pagar(pago_id)
    assert verificar(cliente, pago_id).json()["estado"] == "APROBADO"
    assert set(falsa.consultas) == {"/v1/orders/ORD" + "1".zfill(26)}


def test_rechazado_no_activa_y_un_reintento_si(entorno):
    cliente, _, falsa = entorno
    pago_id = cobrar(cliente).json()["id"]
    falsa.pagar(pago_id, "rejected")
    assert verificar(cliente, pago_id).json()["estado"] == "RECHAZADO"
    assert actual(cliente)["plan"]["codigo"] == "basico"
    falsa.pagar(pago_id)
    assert verificar(cliente, pago_id).json()["estado"] == "APROBADO"
    assert actual(cliente)["plan"]["codigo"] == "municipal"


@pytest.mark.parametrize("por_aviso", [False, True])
def test_un_segundo_pago_de_la_misma_orden_tambien_se_acredita_una_vez(entorno, por_aviso):
    cliente, motor, falsa = entorno
    pago_id = cobrar(cliente).json()["id"]
    falsa.pagar(pago_id)
    verificar(cliente, pago_id)
    orden = falsa.pagar(pago_id)
    for _ in range(2):  # repetir el aviso o la verificación no vuelve a sumar
        if por_aviso:
            respuesta = cliente.post(f"/pagos/aviso?data.id={orden}&type=order",
                                     headers=_firmar(orden))
        else:
            respuesta = verificar(cliente, pago_id)
        assert respuesta.status_code == 200
    estado = actual(cliente)
    assert 59.9 < dias_hasta(estado["vence_en"]) <= 60
    assert [(f["estado"], f["monto"]) for f in filas(motor, pagos)] == [("APROBADO", 199)] * 2
    assert len(falsa.auditoria) == 2
    assert verificar(cliente, pago_id).json()["vence_en"] == estado["vence_en"]


def test_dos_aprobados_sin_aviso_se_acreditan_al_verificar(entorno):
    cliente, _, falsa = entorno
    pago_id = cobrar(cliente).json()["id"]
    falsa.pagar(pago_id)
    falsa.pagar(pago_id)
    assert verificar(cliente, pago_id).json()["estado"] == "APROBADO"
    assert 59.9 < dias_hasta(actual(cliente)["vence_en"]) <= 60


def test_sobre_un_cobro_aprobado_un_rechazo_o_una_pasarela_caida_no_cambian_nada(entorno):
    cliente, motor, falsa = entorno
    pago_id = cobrar(cliente).json()["id"]
    falsa.pagar(pago_id)
    verificar(cliente, pago_id)
    falsa.pagar(pago_id, "rejected")
    assert verificar(cliente, pago_id).json()["estado"] == "APROBADO"
    falsa.caida = True
    assert verificar(cliente, pago_id).json()["estado"] == "APROBADO"
    assert len(filas(motor, pagos)) == 1


def test_el_enlace_de_pago_vence_y_no_admite_efectivo(entorno):
    cliente, _, falsa = entorno
    cobrar(cliente)
    cobro = falsa.cobros[0]
    assert cobro["expiration_time"] == "PT10M"
    medios = cobro["config"]["payment_method"]
    assert medios["not_allowed_types"] == ["ticket", "atm"]
    assert medios["not_allowed_ids"] == ["pagoefectivo_atm", "paycash"]
    assert medios["max_installments"] == 1
    assert actual(cliente)["minutos_enlace"] == 10


def test_el_historial_distingue_el_enlace_vencido_del_pago_en_curso(entorno):
    cliente, motor, falsa = entorno
    falsa.no_anula = True  # aquí se prueba el plazo, no el cierre por un enlace nuevo
    sin_pagar, en_curso, sin_aviso = [cobrar(cliente).json()["id"] for _ in range(3)]
    falsa.pagar(en_curso, "pending")
    verificar(cliente, en_curso)
    falsa.pagar(sin_aviso)
    vencidos = lambda: {p["id"]: p["enlace_vencido"]
                        for p in cliente.get("/suscripcion/pagos").json()["pagos"]}
    assert set(vencidos().values()) == {False}
    with motor.begin() as db:
        db.execute(update(pagos).values(created_at=datetime.now(timezone.utc) - timedelta(minutes=11)))
    assert vencidos() == {sin_pagar: True, en_curso: False, sin_aviso: True}
    assert verificar(cliente, sin_pagar).json()["enlace_vencido"] is True
    # Pagado a tiempo pero sin aviso: verificar después del plazo lo acredita igual.
    respuesta = verificar(cliente, sin_aviso).json()
    assert respuesta["estado"] == "APROBADO" and respuesta["enlace_vencido"] is False


@pytest.mark.parametrize("trampa", [{"monto": 1}, {"moneda": "USD"}])
def test_un_pago_que_no_coincide_no_activa(entorno, trampa):
    cliente, _, falsa = entorno
    pago_id = cobrar(cliente).json()["id"]
    falsa.pagar(pago_id, **trampa)
    assert verificar(cliente, pago_id).json()["estado"] == "PENDIENTE"
    assert actual(cliente)["plan"]["codigo"] == "basico"


def test_el_pago_de_otro_cobro_no_sirve(entorno):
    cliente, _, falsa = entorno
    primero = cobrar(cliente, "municipal").json()["id"]
    falsa.pagar(primero)
    segundo = cobrar(cliente, "integral").json()["id"]
    assert verificar(cliente, segundo).json()["estado"] == "PENDIENTE"
    assert actual(cliente)["plan"]["codigo"] == "basico"


def test_renovar_suma_dias_y_cambiar_de_plan_empieza_de_cero(entorno):
    cliente, _, falsa = entorno
    for esperado in (30, 60):
        pago_id = cobrar(cliente).json()["id"]
        falsa.pagar(pago_id)
        verificar(cliente, pago_id)
        assert esperado - 0.1 < dias_hasta(actual(cliente)["vence_en"]) <= esperado
    pago_id = cobrar(cliente, "integral", "anual").json()["id"]
    falsa.pagar(pago_id)
    verificar(cliente, pago_id)
    estado = actual(cliente)
    assert estado["plan"]["codigo"] == "integral" and 364.9 < dias_hasta(estado["vence_en"]) <= 365


def test_un_plan_vencido_responde_como_basico(entorno):
    cliente, motor, _ = entorno
    ayer = datetime.now(timezone.utc) - timedelta(days=1)
    with motor.begin() as db:
        db.execute(update(suscripcion).values(plan_id=2, periodo="mensual", vence_el=ayer))
    interno = cliente.get("/interno/plan", headers={"X-Evento-Token": TOKEN}).json()
    assert interno["plan"]["codigo"] == "basico"
    assert interno["plan"]["limites"]["cuentas_internas"] == 8
    estado = actual(cliente)
    assert estado["plan_vencido"] == "Municipal" and estado["periodo"] is None
    assert cliente.get("/suscripcion/funciones").json()["plan"] == "basico"


def test_un_plan_sin_vencimiento_no_se_puede_volver_a_pagar(entorno):
    cliente, motor, _ = entorno
    with motor.begin() as db:
        db.execute(update(suscripcion).values(plan_id=3))
    assert cobrar(cliente, "integral").status_code == 409
    assert cobrar(cliente, "municipal").status_code == 201


def test_con_pagos_activos_solo_el_plan_gratuito_se_elige_sin_pagar(entorno):
    cliente, motor, _ = entorno
    respuesta = cliente.patch("/suscripcion", headers=CSRF, json={"plan": "integral"})
    assert respuesta.status_code == 409 and respuesta.json()["mensaje"] == "Este plan requiere pago."
    with motor.begin() as db:
        db.execute(update(suscripcion).values(
            plan_id=2, periodo="anual", vence_el=datetime.now(timezone.utc) + timedelta(days=9)))
    assert cliente.patch("/suscripcion", headers=CSRF, json={"plan": "basico"}).status_code == 200
    estado = actual(cliente)
    assert estado["vence_en"] is None and estado["periodo"] is None and estado["pagos_activos"]


def test_si_la_pasarela_no_responde_no_queda_registro(entorno):
    cliente, motor, falsa = entorno
    falsa.caida = True
    respuesta = cobrar(cliente)
    assert respuesta.status_code == 503 and "pasarela" in respuesta.json()["mensaje"]
    assert filas(motor, pagos) == []


def _firmar(data_id, solicitud="pedido-1", marca="1700000000", secreto=SECRETO):
    texto = f"id:{data_id.lower()};request-id:{solicitud};ts:{marca};"
    firma = hmac.new(secreto.encode(), texto.encode(), hashlib.sha256).hexdigest()
    return {"x-signature": f"ts={marca},v1={firma}", "x-request-id": solicitud}


def test_el_aviso_firmado_activa_sin_sesion(entorno):
    cliente, _, falsa = entorno
    orden = falsa.pagar(cobrar(cliente).json()["id"])
    cliente.cookies.clear()
    ruta = f"/pagos/aviso?data.id={orden}&type=order"
    assert cliente.post(ruta).status_code == 401
    assert cliente.post(ruta, headers=_firmar(orden, secreto="otro")).status_code == 401
    for _ in range(2):
        respuesta = cliente.post(ruta, headers=_firmar(orden), json={"type": "order"})
        assert respuesta.status_code == 200
    cliente.cookies.set("uc_access", "Administrador")
    assert actual(cliente)["plan"]["codigo"] == "municipal"
    assert len(falsa.auditoria) == 1


@pytest.mark.parametrize("orden", ["ORD99999999999999999999999999", "../v1/payments", "123"])
def test_el_aviso_de_una_orden_desconocida_o_rara_no_tiene_efecto(entorno, orden):
    cliente, _, falsa = entorno
    respuesta = cliente.post("/pagos/aviso", params={"data.id": orden, "type": "order"},
                             headers=_firmar(orden))
    assert respuesta.status_code == 200
    assert actual(cliente)["plan"]["codigo"] == "basico"
    assert all(consulta.startswith("/v1/orders/ORD") for consulta in falsa.consultas)


def test_con_pagos_apagados_todo_queda_como_antes():
    motor, falsa = _motor(), PasarelaFalsa()
    with _abrir(motor, falsa, activos=False) as cliente:
        cliente.cookies.set("uc_access", "Administrador")
        assert cobrar(cliente).status_code == 409
        assert cliente.post("/pagos/aviso?data.id=ORD1", headers=_firmar("ORD1")).status_code == 409
        respuesta = cliente.patch("/suscripcion", headers=CSRF, json={"plan": "integral"})
        assert respuesta.status_code == 200 and "simulado" in respuesta.json()["mensaje"]
        assert actual(cliente)["pagos_activos"] is False
    motor.dispose()


@pytest.mark.parametrize(("variables", "falla"), [
    ({}, "MP_ACCESS_TOKEN"),
    ({"MP_ACCESS_TOKEN": "t", "PUBLIC_FRONTEND_URL": "http://sitio.ejemplo"}, "HTTPS"),
    ({"MP_ACCESS_TOKEN": "t", "PUBLIC_FRONTEND_URL": PUBLICA}, "MP_WEBHOOK_SECRET"),
    ({"MP_ACCESS_TOKEN": "t", "PUBLIC_FRONTEND_URL": PUBLICA, "MP_WEBHOOK_SECRET": "s",
      "MP_API_URL": "https://otro.ejemplo"}, "MP_API_URL"),
    ({"MP_ACCESS_TOKEN": "t", "PUBLIC_FRONTEND_URL": PUBLICA, "MP_WEBHOOK_SECRET": "s",
      "PAGOS_MINUTOS_ENLACE": "0"}, "PAGOS_MINUTOS_ENLACE"),
    ({"MP_ACCESS_TOKEN": "t", "PUBLIC_FRONTEND_URL": PUBLICA, "MP_WEBHOOK_SECRET": "s",
      "PAGOS_MINUTOS_ENLACE": "cinco"}, "PAGOS_MINUTOS_ENLACE"),
    ({"MP_ACCESS_TOKEN": "t", "PUBLIC_FRONTEND_URL": PUBLICA, "MP_WEBHOOK_SECRET": "s",
      "MP_CORREO_COMPRADOR": "no-es-un-correo"}, "MP_CORREO_COMPRADOR"),
])
def test_los_pagos_no_arrancan_mal_configurados(monkeypatch, variables, falla):
    for nombre in ("MP_ACCESS_TOKEN", "PUBLIC_FRONTEND_URL", "MP_WEBHOOK_SECRET", "MP_API_URL",
                   "PAGOS_MINUTOS_ENLACE", "MP_CORREO_COMPRADOR"):
        monkeypatch.delenv(nombre, raising=False)
    monkeypatch.setenv("PAGOS_ACTIVOS", "true")
    for nombre, valor in variables.items():
        monkeypatch.setenv(nombre, valor)
    with pytest.raises(ValueError, match=falla):
        configurar()


def historial(cliente):
    return {p["id"]: p for p in cliente.get("/suscripcion/pagos").json()["pagos"]}


def test_un_enlace_nuevo_anula_el_anterior(entorno):
    cliente, _, falsa = entorno
    primero = cobrar(cliente).json()["id"]
    assert falsa.anuladas == []
    segundo = cobrar(cliente, "integral").json()["id"]
    assert falsa.anuladas == [f"ORD{1:026d}"]
    anteriores = historial(cliente)
    assert anteriores[primero]["enlace_vencido"] is True
    assert anteriores[segundo]["enlace_vencido"] is False


def test_tambien_anula_un_rechazado_que_aun_se_puede_reintentar(entorno):
    cliente, _, falsa = entorno
    primero = cobrar(cliente).json()["id"]
    falsa.pagar(primero, "rejected")
    verificar(cliente, primero)
    cobrar(cliente)
    assert falsa.anuladas == [f"ORD{1:026d}"]
    assert historial(cliente)[primero]["estado"] == "RECHAZADO"


def test_no_anula_lo_pagado_ni_lo_vencido(entorno):
    cliente, motor, falsa = entorno
    pagado = cobrar(cliente).json()["id"]
    falsa.pagar(pagado)
    cobrar(cliente, "integral")  # pagado en la pasarela pero aún sin confirmar aquí
    assert falsa.anuladas == []
    assert verificar(cliente, pagado).json()["estado"] == "APROBADO"
    with motor.begin() as db:
        db.execute(update(pagos).values(created_at=datetime.now(timezone.utc) - timedelta(hours=1)))
    cobrar(cliente)
    assert falsa.anuladas == []


def test_si_no_se_puede_anular_la_compra_sigue(entorno):
    cliente, _, falsa = entorno
    primero = cobrar(cliente).json()["id"]
    falsa.no_anula = True
    assert cobrar(cliente).status_code == 201
    assert historial(cliente)[primero]["enlace_vencido"] is False


def test_se_distingue_salir_sin_pagar_de_un_pago_en_revision(entorno):
    cliente, _, falsa = entorno
    pago_id = cobrar(cliente).json()["id"]
    assert verificar(cliente, pago_id).json()["sin_intento"] is True
    falsa.pagar(pago_id, "pending")
    resultado = verificar(cliente, pago_id).json()
    assert (resultado["estado"], resultado["sin_intento"]) == ("PENDIENTE", False)
