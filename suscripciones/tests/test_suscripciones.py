"""Planes públicos, permisos, cambio de plan, consulta interna y uso mensual (SQLite temporal)."""

import json
import uuid

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, update
from sqlalchemy.pool import StaticPool

from app import repositorios
from app.configuracion import Configuracion
from app.main import crear_app
from app.modelos import historial_planes, metadatos, planes, suscripcion, uso_mensual

TOKEN = "secreto-prueba"
TODAS_FALSAS = {"configuracion": False, "auditoria": False,
                "exportar_incidencias": False, "exportar_auditoria": False}
TODAS_VERDADERAS = {clave: True for clave in TODAS_FALSAS}


def _semilla(db):
    db.execute(planes.insert(), [
        {"id": 1, "codigo": "basico", "nombre": "Básico", "descripcion": "Piloto",
         "precio_mensual": 0, "moneda": "PEN", "nivel_ia": "basico", "orden": 1,
         "limites": {"cuentas_internas": 8, "distritos": 1}, "funciones": dict(TODAS_FALSAS)},
        {"id": 2, "codigo": "municipal", "nombre": "Municipal", "descripcion": "Distrito",
         "precio_mensual": 199, "moneda": "PEN", "nivel_ia": "intermedio", "orden": 2,
         "limites": {"cuentas_internas": 25, "distritos": 1},
         "funciones": {**TODAS_VERDADERAS, "exportar_auditoria": False}},
        {"id": 3, "codigo": "integral", "nombre": "Integral", "descripcion": "Ambos distritos",
         "precio_mensual": 349, "moneda": "PEN", "nivel_ia": "avanzado", "orden": 3,
         "limites": {"cuentas_internas": 80, "distritos": 2}, "funciones": dict(TODAS_VERDADERAS)},
    ])
    db.execute(suscripcion.insert().values(id=1, plan_id=3, distritos_habilitados=[1, 2]))


@pytest.fixture
def entorno():
    motor = create_engine("sqlite://", connect_args={"check_same_thread": False},
                          poolclass=StaticPool).execution_options(
        schema_translate_map={"uc_suscripciones": None})
    metadatos.create_all(motor)
    with motor.begin() as db:
        _semilla(db)
    registro = {"auditoria": [], "auditoria_cae": False}

    def externos(solicitud: httpx.Request) -> httpx.Response:
        if solicitud.url.host == "auditoria.interno":
            if registro["auditoria_cae"]:
                return httpx.Response(503, json={"mensaje": "caído"})
            registro["auditoria"].append((solicitud.headers.get("x-evento-token"),
                                          json.loads(solicitud.content)))
            return httpx.Response(200, json={"recibido": True, "duplicado": False})
        cookie = solicitud.headers.get("cookie", "")
        if "uc_access=" not in cookie:
            return httpx.Response(401, json={"mensaje": "Sesión terminada."})
        if solicitud.method == "POST" and solicitud.headers.get("x-csrf-token") != "csrf":
            return httpx.Response(419, json={"mensaje": "Solicitud no válida."})
        rol = cookie.split("uc_access=")[1].split(";")[0]
        return httpx.Response(200, json={"usuario": {"id": 7, "rol": rol}})

    config = Configuracion("sqlite://", "http://identidad.interno", TOKEN, "http://auditoria.interno")
    app = crear_app(config, httpx.MockTransport(externos), motor)
    with TestClient(app) as cliente:
        yield cliente, motor, registro
    motor.dispose()


def entrar(cliente, rol):
    cliente.cookies.clear()
    cliente.cookies.set("uc_access", rol)


CSRF = {"X-CSRF-TOKEN": "csrf"}


def test_planes_publicos_ordenados_y_sin_sesion(entorno):
    cliente, _, _ = entorno
    cuerpo = cliente.get("/planes").json()
    assert [p["codigo"] for p in cuerpo["planes"]] == ["basico", "municipal", "integral"]
    assert cuerpo["planes"][0]["precio_mensual"] == 0
    assert cuerpo["planes"][2]["limites"]["distritos"] == 2


def test_suscripcion_exige_sesion_y_administrador(entorno):
    cliente, _, _ = entorno
    assert cliente.get("/suscripcion").status_code == 401
    entrar(cliente, "Ciudadano")
    assert cliente.get("/suscripcion").status_code == 403
    entrar(cliente, "Administrador")
    actual = cliente.get("/suscripcion").json()
    assert actual["plan"]["codigo"] == "integral"
    assert actual["distritos_habilitados"] == [1, 2]
    assert actual["uso"]["reportes"] == 0


def test_funciones_visibles_para_cualquier_rol_con_sesion(entorno):
    cliente, _, _ = entorno
    assert cliente.get("/suscripcion/funciones").status_code == 401
    entrar(cliente, "Supervisor")
    cuerpo = cliente.get("/suscripcion/funciones").json()
    assert cuerpo["plan"] == "integral" and cuerpo["funciones"]["exportar_auditoria"] is True


def test_cambiar_plan_exige_csrf_y_registra_historial_y_auditoria(entorno):
    cliente, motor, registro = entorno
    entrar(cliente, "Administrador")
    cambio = {"plan": "basico", "distritos_habilitados": [2]}
    assert cliente.patch("/suscripcion", json=cambio).status_code == 419
    respuesta = cliente.patch("/suscripcion", json=cambio, headers=CSRF)
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["plan"]["codigo"] == "basico" and cuerpo["distritos_habilitados"] == [2]
    assert "simulado" in cuerpo["mensaje"]
    with motor.connect() as db:
        fila = db.execute(select(historial_planes)).mappings().one()
        assert (fila["plan_anterior_id"], fila["plan_nuevo_id"], fila["usuario_id"]) == (3, 1, 7)
    token, evento = registro["auditoria"][0]
    assert token == TOKEN
    assert evento["tipo"] == "auditoria.registrada" and evento["version"] == 1
    assert evento["carga"]["valores_anteriores"]["plan"] == "integral"
    assert evento["carga"]["valores_nuevos"] == {"plan": "basico", "distritos": [2]}


def test_cambio_de_plan_se_conserva_si_auditoria_no_responde(entorno):
    cliente, _, registro = entorno
    registro["auditoria_cae"] = True
    entrar(cliente, "Administrador")
    respuesta = cliente.patch("/suscripcion", headers=CSRF,
                              json={"plan": "municipal", "distritos_habilitados": [1]})
    assert respuesta.status_code == 200
    assert cliente.get("/suscripcion").json()["plan"]["codigo"] == "municipal"


def test_cambiar_plan_valida_distritos_y_plan(entorno):
    cliente, _, _ = entorno
    entrar(cliente, "Administrador")
    demasiados = cliente.patch("/suscripcion", headers=CSRF,
                               json={"plan": "basico", "distritos_habilitados": [1, 2]})
    assert demasiados.status_code == 422 and "hasta 1" in demasiados.json()["mensaje"]
    assert cliente.patch("/suscripcion", headers=CSRF,
                         json={"plan": "inexistente", "distritos_habilitados": [1]}).status_code == 404
    assert cliente.patch("/suscripcion", headers=CSRF,
                         json={"plan": "basico", "distritos_habilitados": []}).status_code == 422
    assert cliente.patch("/suscripcion", headers=CSRF,
                         json={"plan": "basico", "distritos_habilitados": [0]}).status_code == 422
    assert cliente.get("/suscripcion").json()["plan"]["codigo"] == "integral"


def test_solo_el_administrador_cambia_de_plan(entorno):
    cliente, _, _ = entorno
    entrar(cliente, "Operador")
    assert cliente.patch("/suscripcion", headers=CSRF,
                         json={"plan": "basico", "distritos_habilitados": [1]}).status_code == 403


def test_consulta_interna_exige_token(entorno):
    cliente, _, _ = entorno
    assert cliente.get("/interno/plan").status_code == 403
    assert cliente.get("/interno/plan", headers={"X-Evento-Token": "otro"}).status_code == 403
    respuesta = cliente.get("/interno/plan", headers={"X-Evento-Token": TOKEN})
    assert respuesta.status_code == 200 and respuesta.json()["plan"]["nivel_ia"] == "avanzado"


def test_los_planes_son_datos_cambiar_una_funcion_no_toca_codigo(entorno):
    cliente, motor, _ = entorno
    cabecera = {"X-Evento-Token": TOKEN}
    antes = cliente.get("/interno/plan", headers=cabecera).json()["plan"]["funciones"]
    assert antes["exportar_incidencias"] is True
    with motor.begin() as db:
        db.execute(update(planes).where(planes.c.codigo == "integral").values(
            funciones={**TODAS_VERDADERAS, "exportar_incidencias": False}))
    despues = cliente.get("/interno/plan", headers=cabecera).json()["plan"]["funciones"]
    assert despues["exportar_incidencias"] is False


def test_uso_mensual_se_acumula_y_reinicia_al_cambiar_de_mes(entorno, monkeypatch):
    cliente, motor, _ = entorno
    cabecera = {"X-Evento-Token": TOKEN}
    assert cliente.post("/interno/uso", json={}).status_code == 403
    monkeypatch.setattr(repositorios, "periodo_actual", lambda: "2026-12")
    assert cliente.post("/interno/uso", json={}, headers=cabecera).json() == {"reportes": 1}
    assert cliente.post("/interno/uso", json={"cantidad": 4}, headers=cabecera).json() == {"reportes": 5}
    assert cliente.get("/interno/plan", headers=cabecera).json()["uso"] == {"periodo": "2026-12", "reportes": 5}
    monkeypatch.setattr(repositorios, "periodo_actual", lambda: "2027-01")
    assert cliente.get("/interno/plan", headers=cabecera).json()["uso"] == {"periodo": "2027-01", "reportes": 0}
    assert cliente.post("/interno/uso", json={}, headers=cabecera).json() == {"reportes": 1}
    with motor.connect() as db:
        assert len(db.execute(select(uso_mensual)).all()) == 2
    assert cliente.post("/interno/uso", json={"cantidad": 0}, headers=cabecera).status_code == 422
