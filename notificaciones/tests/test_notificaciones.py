"""Aislamiento, CSRF, contrato e idempotencia en SQLite temporal."""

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
from app.modelos import metadatos, notificaciones, procesados


@pytest.fixture
def entorno():
    motor = (create_engine("sqlite://", connect_args={"check_same_thread": False},
                          poolclass=StaticPool).execution_options(schema_translate_map={'uc_identidad': None, 'uc_catalogos': None, 'uc_incidencias': None, 'uc_notificaciones': None, 'uc_auditoria': None, 'uc_integracion': None}))
    metadatos.create_all(motor)
    primera, ajena = uuid.uuid4(), uuid.uuid4()
    with motor.begin() as db:
        db.execute(notificaciones.insert(), [
            {"id": primera, "usuario_id": 1, "titulo": "Propia",
             "mensaje": "Aviso", "created_at": None},
            {"id": ajena, "usuario_id": 2, "titulo": "Ajena",
             "mensaje": "Aviso", "created_at": None},
        ])
    identidad = FastAPI()

    @identidad.api_route("/{ruta:path}", methods=["GET", "POST"])
    async def validar(ruta: str, solicitud: Request):
        cookie = solicitud.headers.get("cookie", "")
        if "uc_access=vigente" not in cookie:
            return JSONResponse({"mensaje": "Sesión terminada."}, status_code=401)
        if solicitud.method == "POST" and solicitud.headers.get("x-csrf-token") != "csrf":
            return JSONResponse({"mensaje": "Solicitud no válida."}, status_code=419)
        return {"usuario": {"id": 1, "rol": "Ciudadano"}}

    config = Configuracion("sqlite://", "http://monolito.interno", "secreto-prueba")
    app = crear_app(config, httpx.ASGITransport(app=identidad), motor)
    with TestClient(app) as cliente:
        yield cliente, motor, primera, ajena
    motor.dispose()


def test_listar_solo_propias_y_marcar(entorno):
    cliente, motor, primera, ajena = entorno
    cliente.cookies.set("uc_access", "vigente")
    lista = cliente.get("/notificaciones").json()
    assert lista["no_leidas"] == 1
    assert lista["notificaciones"]["total"] == 1
    assert lista["notificaciones"]["data"][0]["id"] == str(primera)
    assert cliente.patch(f"/notificaciones/{primera}/leer").status_code == 419
    cabeceras = {"X-CSRF-TOKEN": "csrf"}
    assert cliente.patch(f"/notificaciones/{ajena}/leer", headers=cabeceras).status_code == 403
    assert cliente.patch(f"/notificaciones/{primera}/leer", headers=cabeceras).status_code == 200
    assert cliente.get("/notificaciones").json()["no_leidas"] == 0
    assert cliente.patch("/notificaciones/leer-todas", headers=cabeceras).status_code == 200
    assert cliente.get("/notificaciones?page=0").status_code == 422


def test_sin_sesion_no_expone_notificaciones(entorno):
    cliente, _, _, _ = entorno
    assert cliente.get("/notificaciones").status_code == 401


def test_ingesta_interna_repetida_no_duplica(entorno):
    cliente, motor, _, _ = entorno
    evento = {
        "id_evento": str(uuid.uuid4()), "tipo": "notificacion.creada",
        "version": 1,
        "carga": {
            "id": str(uuid.uuid4()), "usuario_id": 1,
            "incidencia_id": None, "titulo": "Nueva", "mensaje": "Estado",
        },
    }
    assert cliente.post("/interno/eventos", json=evento).status_code == 403
    cabeceras = {"X-Evento-Token": "secreto-prueba"}
    primero = cliente.post("/interno/eventos", json=evento, headers=cabeceras)
    segundo = cliente.post("/interno/eventos", json=evento, headers=cabeceras)
    assert primero.json() == {"recibido": True, "duplicado": False}
    assert segundo.json() == {"recibido": True, "duplicado": True}
    with motor.connect() as db:
        assert len(db.execute(procesados.select()).all()) == 1
        assert len(db.execute(notificaciones.select()).all()) == 3
