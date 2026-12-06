"""Configuración administrativa: rol, CSRF y auditoría en una transacción."""

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.pool import StaticPool

from app.configuracion import Configuracion
from app.main import crear_app


@pytest.fixture
def entorno():
    motor = (create_engine(
        "sqlite://", connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    ).execution_options(schema_translate_map={'uc_identidad': None, 'uc_catalogos': None, 'uc_incidencias': None, 'uc_notificaciones': None, 'uc_auditoria': None, 'uc_integracion': None}))
    with motor.begin() as conexion:
        conexion.execute(text("""
            CREATE TABLE configuraciones_sistema (
                id INTEGER PRIMARY KEY, clave TEXT UNIQUE, valor TEXT NOT NULL,
                descripcion TEXT
            )
        """))
        conexion.execute(text("""
            CREATE TABLE auditorias (
                id INTEGER PRIMARY KEY, usuario_id INTEGER, accion TEXT,
                entidad TEXT, valores_anteriores JSON, valores_nuevos JSON,
                created_at DATETIME NOT NULL
            )
        """))
        conexion.execute(text("""
            INSERT INTO configuraciones_sistema (clave, valor) VALUES
            ('UMBRAL_CONFIANZA_IA', '70'),
            ('ALERTAS_DUPLICADOS_ACTIVAS', 'true')
        """))

    def identidad(solicitud):
        cookie = solicitud.headers.get("cookie", "")
        if "uc_access=vigente" not in cookie:
            return httpx.Response(401, json={"mensaje": "Sesión no válida."})
        if solicitud.url.path == "/sesion/validar" and solicitud.headers.get(
            "x-csrf-token"
        ) != "correcto":
            return httpx.Response(419, json={"mensaje": "CSRF inválido."})
        rol = "Administrador" if "rol=admin" in cookie else "Operador"
        return httpx.Response(200, json={"usuario": {"id": 3, "rol": rol}})

    with TestClient(crear_app(
        Configuracion("sqlite://", "http://identidad:8006"),
        httpx.MockTransport(identidad), motor,
    )) as cliente:
        yield cliente, motor
    motor.dispose()


def test_configuracion_y_auditoria(entorno):
    cliente, motor = entorno
    cabeceras = {"Cookie": "uc_access=vigente; rol=admin",
                 "X-CSRF-TOKEN": "correcto"}
    assert cliente.get("/administracion/configuracion", headers=cabeceras).status_code == 200
    respuesta = cliente.patch("/administracion/configuracion", headers=cabeceras,
                             json={"umbral_confianza_ia": 85,
                                   "alertas_duplicados_activas": False})
    assert respuesta.status_code == 200
    assert {fila["clave"]: fila["valor"] for fila in respuesta.json()} == {
        "UMBRAL_CONFIANZA_IA": "85", "ALERTAS_DUPLICADOS_ACTIVAS": "false",
    }
    with motor.connect() as conexion:
        auditorias = conexion.execute(text("SELECT usuario_id, accion FROM auditorias")).all()
    assert auditorias == [(3, "configuracion_actualizada")]


def test_permisos_y_validacion(entorno):
    cliente, motor = entorno
    ruta = "/administracion/configuracion"
    assert cliente.get(ruta).status_code == 401
    assert cliente.get(ruta, headers={"Cookie": "uc_access=vigente"}).status_code == 403
    administrador = {"Cookie": "uc_access=vigente; rol=admin"}
    assert cliente.patch(ruta, headers=administrador, json={}).status_code == 419
    administrador["X-CSRF-TOKEN"] = "correcto"
    assert cliente.patch(ruta, headers=administrador, json={
        "umbral_confianza_ia": 101,
        "alertas_duplicados_activas": True,
    }).status_code == 422
    with motor.connect() as conexion:
        assert conexion.scalar(text("SELECT COUNT(*) FROM auditorias")) == 0
