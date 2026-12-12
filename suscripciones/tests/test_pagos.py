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
    """Responde como Mercado Pago a lo que usa el servicio."""

    def __init__(self):
        self.preferencias = []
        self.pagos = {}
        self.caida = False
        self.auditoria = []

    def pagar(self, referencia, estado="approved", monto=None, moneda="PEN"):
        cobro = next(p for p in self.preferencias if p["external_reference"] == referencia)
        numero = str(1000 + len(self.pagos))
        self.pagos[numero] = {
            "id": int(numero), "status": estado, "status_detail": estado,
            "external_reference": referencia, "currency_id": moneda,
            "transaction_amount": cobro["items"][0]["unit_price"] if monto is None else monto}
        return numero

    def __call__(self, solicitud: httpx.Request) -> httpx.Response:
        host, ruta = solicitud.url.host, solicitud.url.path
        if host == "auditoria.interno":
            self.auditoria.append(json.loads(solicitud.content)["carga"])
            return httpx.Response(200, json={"recibido": True})
        if host == "api.mercadopago.com":
            assert solicitud.headers["authorization"] == "Bearer TOKEN-DE-PRUEBA"
            if self.caida:
                raise httpx.ConnectError("sin red", request=solicitud)
            if ruta == "/checkout/preferences":
                self.preferencias.append(json.loads(solicitud.content))
                numero = len(self.preferencias)
                return httpx.Response(201, json={
                    "id": f"pref-{numero}", "init_point": f"https://pagar.ejemplo/{numero}"})
            if ruta == "/v1/payments/search":
                referencia = solicitud.url.params["external_reference"]
                return httpx.Response(200, json={"results": [
                    p for p in reversed(list(self.pagos.values()))
                    if p["external_reference"] == referencia]})
            pago = self.pagos.get(ruta.rsplit("/", 1)[1])
            return httpx.Response(200, json=pago) if pago else httpx.Response(404, json={})
        cookie = solicitud.headers.get("cookie", "")
        if "uc_access=" not in cookie:
            return httpx.Response(401, json={"mensaje": "Sesión terminada."})
        if solicitud.method == "POST" and solicitud.headers.get("x-csrf-token") != "csrf":
            return httpx.Response(419, json={"mensaje": "Solicitud no válida."})
        rol = cookie.split("uc_access=")[1].split(";")[0]
        return httpx.Response(200, json={"usuario": {"id": 7, "rol": rol}})


def _motor(plan_inicial=1):
    motor = create_engine("sqlite://", connect_args={"check_same_thread": False},
                          poolclass=StaticPool).execution_options(
        schema_translate_map={"uc_suscripciones": None})
    metadatos.create_all(motor)
    with motor.begin() as db:
        db.execute(planes.insert(), [
            _plan(1, "basico", "Básico", 0, 0, 8),
            _plan(2, "municipal", "Municipal", 199, 1990, 25),
            _plan(3, "integral", "Integral", 349, 3490, 80)])
        db.execute(suscripcion.insert().values(id=1, plan_id=plan_inicial))
    return motor


def _abrir(motor, falsa, activos=True):
    config = Configuracion(
        "sqlite://", "http://identidad.interno", TOKEN, "http://auditoria.interno",
        pagos_activos=activos, mp_token="TOKEN-DE-PRUEBA", mp_secreto=SECRETO,
        url_publica=PUBLICA)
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


def verificar(cliente, pago_id, **datos):
    return cliente.post(f"/suscripcion/pagos/{pago_id}/verificar", json=datos, headers=CSRF)


def actual(cliente):
    return cliente.get("/suscripcion").json()


def dias_hasta(fecha):
    return (datetime.fromisoformat(fecha) - datetime.now(timezone.utc)).total_seconds() / 86400


def filas(motor, tabla):
    with motor.connect() as db:
        return db.execute(select(tabla)).mappings().all()


@pytest.mark.parametrize(("periodo", "monto"), [("mensual", 199), ("anual", 1990)])
def test_el_monto_sale_de_la_base(entorno, periodo, monto):
    cliente, motor, falsa = entorno
    respuesta = cliente.post("/suscripcion/pagos", headers=CSRF,
                             json={"plan": "municipal", "periodo": periodo, "monto": 1})
    assert respuesta.status_code == 201
    pago_id = respuesta.json()["id"]
    assert respuesta.json()["url"] == "https://pagar.ejemplo/1"
    cobro = falsa.preferencias[0]
    assert cobro["items"][0]["unit_price"] == monto and cobro["items"][0]["currency_id"] == "PEN"
    assert cobro["external_reference"] == pago_id and cobro["auto_return"] == "approved"
    assert cobro["back_urls"]["success"] == f"{PUBLICA}/administrador/plan?pago={pago_id}"
    (fila,) = filas(motor, pagos)
    assert (fila["estado"], fila["monto"], fila["usuario_id"]) == ("PENDIENTE", monto, 7)
    assert actual(cliente)["plan"]["codigo"] == "basico"  # crear el cobro no activa nada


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
    numero = falsa.pagar(pago_id)
    respuesta = verificar(cliente, pago_id, pago_externo_id=numero)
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


def test_verificar_sin_identificador_busca_por_referencia(entorno):
    cliente, _, falsa = entorno
    pago_id = cobrar(cliente).json()["id"]
    assert verificar(cliente, pago_id).json()["estado"] == "PENDIENTE"
    falsa.pagar(pago_id)
    assert verificar(cliente, pago_id).json()["estado"] == "APROBADO"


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
def test_un_segundo_pago_del_mismo_cobro_tambien_se_acredita_una_vez(entorno, por_aviso):
    cliente, motor, falsa = entorno
    pago_id = cobrar(cliente).json()["id"]
    primero = falsa.pagar(pago_id)
    verificar(cliente, pago_id, pago_externo_id=primero)
    segundo = falsa.pagar(pago_id)
    for _ in range(2):  # repetir el aviso o la verificación no vuelve a sumar
        if por_aviso:
            respuesta = cliente.post(f"/pagos/aviso?data.id={segundo}&type=payment",
                                     headers=_firmar(segundo))
        else:
            respuesta = verificar(cliente, pago_id, pago_externo_id=segundo)
        assert respuesta.status_code == 200
    estado = actual(cliente)
    assert 59.9 < dias_hasta(estado["vence_en"]) <= 60
    assert [(f["estado"], f["monto"]) for f in filas(motor, pagos)] == [("APROBADO", 199)] * 2
    assert len(falsa.auditoria) == 2
    assert verificar(cliente, pago_id, pago_externo_id=segundo).json()["vence_en"] == estado["vence_en"]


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
    verificar(cliente, pago_id, pago_externo_id=falsa.pagar(pago_id))
    rechazo = falsa.pagar(pago_id, "rejected")
    assert verificar(cliente, pago_id, pago_externo_id=rechazo).json()["estado"] == "APROBADO"
    falsa.caida = True
    assert verificar(cliente, pago_id, pago_externo_id=rechazo).json()["estado"] == "APROBADO"
    assert len(filas(motor, pagos)) == 1


def test_el_enlace_de_pago_vence_y_no_admite_efectivo(entorno):
    cliente, _, falsa = entorno
    cobrar(cliente)
    cobro = falsa.preferencias[0]
    assert cobro["expires"] is True
    assert cobro["expiration_date_to"].endswith("-05:00")
    assert 4.9 / 1440 < dias_hasta(cobro["expiration_date_to"]) <= 5 / 1440
    assert dias_hasta(cobro["expiration_date_from"]) < 0
    assert cobro["payment_methods"]["excluded_payment_types"] == [{"id": "ticket"}, {"id": "atm"}]
    assert actual(cliente)["minutos_enlace"] == 5


def test_el_historial_distingue_el_enlace_vencido_del_pago_en_curso(entorno):
    cliente, motor, falsa = entorno
    sin_pagar, en_curso, sin_aviso = [cobrar(cliente).json()["id"] for _ in range(3)]
    verificar(cliente, en_curso, pago_externo_id=falsa.pagar(en_curso, "pending"))
    falsa.pagar(sin_aviso)
    vencidos = lambda: {p["id"]: p["enlace_vencido"]
                        for p in cliente.get("/suscripcion/pagos").json()["pagos"]}
    assert set(vencidos().values()) == {False}
    with motor.begin() as db:
        db.execute(update(pagos).values(created_at=datetime.now(timezone.utc) - timedelta(minutes=6)))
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
    ajeno = falsa.pagar(primero)
    segundo = cobrar(cliente, "integral").json()["id"]
    assert verificar(cliente, segundo, pago_externo_id=ajeno).json()["estado"] == "PENDIENTE"
    assert verificar(cliente, segundo, pago_externo_id="../x").status_code == 422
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
    texto = f"id:{data_id};request-id:{solicitud};ts:{marca};"
    firma = hmac.new(secreto.encode(), texto.encode(), hashlib.sha256).hexdigest()
    return {"x-signature": f"ts={marca},v1={firma}", "x-request-id": solicitud}


def test_el_aviso_firmado_activa_sin_sesion(entorno):
    cliente, _, falsa = entorno
    pago_id = cobrar(cliente).json()["id"]
    numero = falsa.pagar(pago_id)
    cliente.cookies.clear()
    ruta = f"/pagos/aviso?data.id={numero}&type=payment"
    assert cliente.post(ruta).status_code == 401
    assert cliente.post(ruta, headers=_firmar(numero, secreto="otro")).status_code == 401
    for _ in range(2):
        respuesta = cliente.post(ruta, headers=_firmar(numero), json={"type": "payment"})
        assert respuesta.status_code == 200
    cliente.cookies.set("uc_access", "Administrador")
    assert actual(cliente)["plan"]["codigo"] == "municipal"
    assert len(falsa.auditoria) == 1


def test_el_aviso_de_un_pago_desconocido_se_recibe_sin_efecto(entorno):
    cliente, _, _ = entorno
    respuesta = cliente.post("/pagos/aviso?data.id=999&type=payment", headers=_firmar("999"))
    assert respuesta.status_code == 200
    assert actual(cliente)["plan"]["codigo"] == "basico"


def test_con_pagos_apagados_todo_queda_como_antes():
    motor, falsa = _motor(), PasarelaFalsa()
    with _abrir(motor, falsa, activos=False) as cliente:
        cliente.cookies.set("uc_access", "Administrador")
        assert cobrar(cliente).status_code == 409
        assert cliente.post("/pagos/aviso?data.id=1", headers=_firmar("1")).status_code == 409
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
])
def test_los_pagos_no_arrancan_mal_configurados(monkeypatch, variables, falla):
    for nombre in ("MP_ACCESS_TOKEN", "PUBLIC_FRONTEND_URL", "MP_WEBHOOK_SECRET", "MP_API_URL",
                   "PAGOS_MINUTOS_ENLACE"):
        monkeypatch.delenv(nombre, raising=False)
    monkeypatch.setenv("PAGOS_ACTIVOS", "true")
    for nombre, valor in variables.items():
        monkeypatch.setenv(nombre, valor)
    with pytest.raises(ValueError, match=falla):
        configurar()
