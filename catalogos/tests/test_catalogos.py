"""Contrato, autorización y fallos con SQLite temporal y autenticación simulada."""

import json
import os
import subprocess
import sys
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from app.configuracion import Configuracion, origen_http
from app.main import crear_app
from app.modelos import (
    areas, categorias, distritos, estados, metadatos, prioridades, roles,
)

CONFIG = Configuracion("sqlite://", "http://monolito.interno")
ESPERADO = {
    "distritos": [{"id": 2, "nombre": "Chimbote"}],
    "categorias": [{"id": 2, "nombre": "Iluminación"}],
    "prioridades": [
        {"id": 2, "nombre": "Alta", "nivel": 1},
        {"id": 1, "nombre": "Media", "nivel": 2},
    ],
    "areas": [{"id": 2, "nombre": "Alumbrado"}],
    "estados": [
        {"id": 1, "nombre": "En revisión"},
        {"id": 2, "nombre": "Derivado"},
    ],
    "roles": [
        {"id": 1, "nombre": "Ciudadano"},
        {"id": 2, "nombre": "Operador"},
    ],
}


@pytest.fixture
def motor():
    motor_bd = (create_engine(
        "sqlite://", connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    ).execution_options(schema_translate_map={'uc_identidad': None, 'uc_catalogos': None, 'uc_incidencias': None, 'uc_notificaciones': None, 'uc_auditoria': None, 'uc_integracion': None}))
    metadatos.create_all(motor_bd)
    with motor_bd.begin() as conexion:
        conexion.execute(distritos.insert(), [
            {"id": 1, "nombre": "Inactivo", "activo": False},
            {"id": 2, "nombre": "Chimbote", "activo": True},
        ])
        conexion.execute(categorias.insert(), [
            {"id": 1, "nombre": "Otro", "activo": False},
            {"id": 2, "nombre": "Iluminación", "activo": True},
        ])
        conexion.execute(prioridades.insert(), [
            {"id": 1, "nombre": "Media", "nivel": 2},
            {"id": 2, "nombre": "Alta", "nivel": 1},
        ])
        conexion.execute(areas.insert(), [
            {"id": 1, "nombre": "Retirada", "activo": False},
            {"id": 2, "nombre": "Alumbrado", "activo": True},
        ])
        conexion.execute(estados.insert(), [
            {"id": 2, "nombre": "Derivado"},
            {"id": 1, "nombre": "En revisión"},
        ])
        conexion.execute(roles.insert(), [
            {"id": 2, "nombre": "Operador"},
            {"id": 1, "nombre": "Ciudadano"},
        ])
    yield motor_bd
    motor_bd.dispose()


def transporte_autenticacion(solicitud):
    assert solicitud.url == "http://monolito.interno/dashboard"
    if "uc_access=vigente" not in solicitud.headers.get("cookie", ""):
        return httpx.Response(
            401, json={"mensaje": "Tu sesión terminó. Inicia sesión nuevamente."},
        )
    return httpx.Response(200, json={"usuario": {"rol": "Ciudadano"}})


@pytest.fixture
def cliente(motor):
    aplicacion = crear_app(
        CONFIG, httpx.MockTransport(transporte_autenticacion), motor,
    )
    with TestClient(aplicacion) as sesion:
        yield sesion


def test_contrato_y_orden_para_sesion_vigente(cliente):
    respuesta = cliente.get("/catalogos", cookies={"uc_access": "vigente"})
    assert respuesta.status_code == 200
    assert respuesta.json() == ESPERADO


def test_sin_sesion_no_consulta_catalogos(cliente):
    respuesta = cliente.get("/catalogos")
    assert respuesta.status_code == 401
    assert respuesta.json() == {
        "mensaje": "Tu sesión terminó. Inicia sesión nuevamente.",
    }


def test_sesion_rechazada_usa_error_original(cliente):
    respuesta = cliente.get("/catalogos", cookies={"uc_access": "vencida"})
    assert respuesta.status_code == 401
    assert respuesta.json()["mensaje"].startswith("Tu sesión terminó")


def test_autenticacion_no_disponible_falla_cerrado(motor):
    def fallar(_solicitud):
        raise httpx.ConnectError("sin conexión")

    app = crear_app(CONFIG, httpx.MockTransport(fallar), motor)
    with TestClient(app) as sesion:
        respuesta = sesion.get("/catalogos", cookies={"uc_access": "vigente"})
    assert respuesta.status_code == 503


def test_base_no_disponible_no_expone_detalles(cliente, motor):
    with motor.begin() as conexion:
        conexion.exec_driver_sql("DROP TABLE categorias")
    respuesta = cliente.get("/catalogos", cookies={"uc_access": "vigente"})
    assert respuesta.status_code == 503
    assert respuesta.json() == {"mensaje": "El servidor no está disponible."}


def test_solo_consulta_y_openapi(cliente):
    assert cliente.post("/catalogos").status_code == 405
    esquema = cliente.get("/openapi.json").json()
    assert "/catalogos" in esquema["paths"]
    assert "get" in esquema["paths"]["/catalogos"]
    assert "post" not in esquema["paths"]["/catalogos"]
    assert cliente.get("/health").json()["base_verificada"] is False


def test_origen_de_autenticacion_no_admite_credenciales():
    with pytest.raises(ValueError, match="sin ruta ni credenciales"):
        origen_http("http://usuario:clave@localhost:8006", "IDENTIDAD_URL")
