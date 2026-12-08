"""Consulta solo administrativa e ingesta idempotente."""

import uuid

import httpx
import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from app.configuracion import Configuracion
from app.main import crear_app
from app.modelos import auditorias, incidencias, metadatos, procesados, usuarios, ahora


@pytest.fixture
def entorno():
    motor = (create_engine("sqlite://", connect_args={"check_same_thread": False},
                          poolclass=StaticPool).execution_options(schema_translate_map={'uc_identidad': None, 'uc_catalogos': None, 'uc_incidencias': None, 'uc_notificaciones': None, 'uc_auditoria': None, 'uc_integracion': None}))
    metadatos.create_all(motor)
    with motor.begin() as db:
        db.execute(usuarios.insert().values(id=1, nombre="Admin"))
        db.execute(incidencias.insert().values(id=uuid.uuid4(), codigo="URB-1"))
        db.execute(auditorias.insert().values(
            usuario_id=1, accion="configuracion_actualizada",
            entidad="configuraciones_sistema",
            valores_nuevos={"umbral_confianza_ia": 74},
            created_at=ahora(),
        ))
    identidad = FastAPI()

    @identidad.get("/dashboard")
    async def validar(solicitud: Request):
        cookie = solicitud.headers.get("cookie", "")
        if not cookie:
            return JSONResponse({"mensaje": "Sesión terminada."}, status_code=401)
        rol = "Administrador" if "uc_access=admin" in cookie else "Ciudadano"
        return {"usuario": {"id": 1, "rol": rol}}

    config = Configuracion("sqlite://", "http://monolito.interno", "secreto-prueba")
    app = crear_app(config, httpx.ASGITransport(app=identidad), motor)
    with TestClient(app) as cliente:
        yield cliente, motor
    motor.dispose()


def test_consulta_admin_y_rechazo_otros_roles(entorno):
    cliente, _ = entorno
    assert cliente.get("/administracion/auditoria").status_code == 401
    cliente.cookies.set("uc_access", "ciudadano")
    assert cliente.get("/administracion/auditoria").status_code == 403
    cliente.cookies.set("uc_access", "admin")
    lista = cliente.get("/administracion/auditoria").json()
    assert lista["total"] == 1
    assert lista["data"][0]["responsable"] == "Admin"
    assert lista["data"][0]["detalle"] == {"umbral_confianza_ia": 74}
    assert cliente.get("/administracion/auditoria?page=0").status_code == 422


def test_evento_solo_interno_y_sin_duplicados(entorno):
    cliente, motor = entorno
    evento = {
        "id_evento": str(uuid.uuid4()), "tipo": "auditoria.registrada",
        "version": 1,
        "carga": {
            "usuario_id": 1, "incidencia_id": None,
            "accion": "prueba", "entidad": "usuarios", "entidad_id": "1",
            "valores_anteriores": None, "valores_nuevos": {"activo": True},
        },
    }
    assert cliente.post("/interno/eventos", json=evento).status_code == 403
    cabeceras = {"X-Evento-Token": "secreto-prueba"}
    assert cliente.post("/interno/eventos", json=evento, headers=cabeceras).json()["duplicado"] is False
    assert cliente.post("/interno/eventos", json=evento, headers=cabeceras).json()["duplicado"] is True
    with motor.connect() as db:
        assert len(db.execute(auditorias.select()).all()) == 2
        assert len(db.execute(procesados.select()).all()) == 1


# ---- Planes de suscripción -------------------------------------------------

def _con_plan(entorno_motor, funciones, caido=False):
    def identidad(_solicitud):
        return httpx.Response(200, json={"usuario": {"id": 1, "rol": "Administrador"}})

    def suscripciones(_solicitud):
        if caido:
            raise httpx.ConnectError("sin conexión")
        return httpx.Response(200, json={"plan": {"funciones": funciones}})

    config = Configuracion("sqlite://", "http://monolito.interno", "secreto-prueba",
                           "http://suscripciones:8009")
    return TestClient(crear_app(config, httpx.MockTransport(identidad), entorno_motor,
                                httpx.MockTransport(suscripciones)))


def test_la_consulta_de_auditoria_depende_del_plan(entorno):
    _, motor = entorno
    with _con_plan(motor, {"auditoria": False}) as cliente:
        cliente.cookies.set("uc_access", "admin")
        respuesta = cliente.get("/administracion/auditoria")
        assert respuesta.status_code == 403
        assert "plan actual no incluye" in respuesta.json()["mensaje"]
    with _con_plan(motor, {"auditoria": True}) as cliente:
        cliente.cookies.set("uc_access", "admin")
        assert cliente.get("/administracion/auditoria").status_code == 200


def test_exportar_auditoria_solo_con_esa_funcion_y_sin_formulas(entorno):
    _, motor = entorno
    with motor.begin() as db:
        db.execute(auditorias.insert().values(
            usuario_id=1, accion="=HYPERLINK(\"http://x\")", entidad="e",
            valores_nuevos={"a": 1}, created_at=ahora()))
    with _con_plan(motor, {"auditoria": True, "exportar_auditoria": False}) as cliente:
        cliente.cookies.set("uc_access", "admin")
        assert cliente.get("/administracion/auditoria/exportar").status_code == 403
    with _con_plan(motor, {"auditoria": True, "exportar_auditoria": True}) as cliente:
        cliente.cookies.set("uc_access", "admin")
        respuesta = cliente.get("/administracion/auditoria/exportar")
        assert respuesta.status_code == 200
        assert respuesta.headers["content-type"].startswith("text/csv")
        assert "attachment" in respuesta.headers["content-disposition"]
        texto = respuesta.content.decode("utf-8-sig")
        assert texto.splitlines()[0] == "id,fecha,accion,responsable,incidencia,detalle"
        assert "configuracion_actualizada" in texto
        assert "'=HYPERLINK" in texto and ",=HYPERLINK" not in texto


def test_auditoria_sin_plan_conocido_no_concede_la_funcion(entorno):
    _, motor = entorno
    with _con_plan(motor, {}, caido=True) as cliente:
        cliente.cookies.set("uc_access", "admin")
        assert cliente.get("/administracion/auditoria").status_code == 503
