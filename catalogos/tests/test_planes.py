"""La configuración avanzada depende de la función «configuracion» del plan."""

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.pool import StaticPool

from app.configuracion import Configuracion
from app.main import crear_app

CABECERAS = {"Cookie": "uc_access=vigente; rol=admin", "X-CSRF-TOKEN": "correcto"}


def _motor():
    motor = (create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool,
    ).execution_options(schema_translate_map={
        'uc_identidad': None, 'uc_catalogos': None, 'uc_incidencias': None,
        'uc_notificaciones': None, 'uc_auditoria': None, 'uc_integracion': None}))
    with motor.begin() as conexion:
        conexion.execute(text("CREATE TABLE configuraciones_sistema (id INTEGER PRIMARY KEY, "
                              "clave TEXT UNIQUE, valor TEXT NOT NULL, descripcion TEXT)"))
        conexion.execute(text("INSERT INTO configuraciones_sistema (clave, valor) VALUES "
                              "('UMBRAL_CONFIANZA_IA', '70'), ('ALERTAS_DUPLICADOS_ACTIVAS', 'true')"))
    return motor


def _cliente(funciones=None, caido=False, url="http://suscripciones:8009"):
    def identidad(_solicitud):
        return httpx.Response(200, json={"usuario": {"id": 3, "rol": "Administrador"}})

    def suscripciones(_solicitud):
        if caido:
            raise httpx.ConnectError("sin conexión")
        return httpx.Response(200, json={"plan": {"codigo": "x", "funciones": funciones or {}}})

    return TestClient(crear_app(
        Configuracion("sqlite://", "http://identidad:8006", suscripciones_url=url,
                      eventos_token="token"),
        httpx.MockTransport(identidad), _motor(), httpx.MockTransport(suscripciones)))


def test_plan_sin_la_funcion_no_puede_ver_ni_cambiar_la_configuracion():
    with _cliente({"configuracion": False}) as cliente:
        leer = cliente.get("/administracion/configuracion", headers=CABECERAS)
        assert leer.status_code == 403
        assert "plan actual no incluye" in leer.json()["mensaje"]
        guardar = cliente.patch("/administracion/configuracion", headers=CABECERAS,
                                json={"umbral_confianza_ia": 85, "alertas_duplicados_activas": False})
        assert guardar.status_code == 403


def test_plan_con_la_funcion_puede_usar_la_configuracion():
    with _cliente({"configuracion": True}) as cliente:
        assert cliente.get("/administracion/configuracion", headers=CABECERAS).status_code == 200


def test_si_no_se_puede_conocer_el_plan_no_se_concede_la_funcion():
    with _cliente(caido=True) as cliente:
        assert cliente.get("/administracion/configuracion", headers=CABECERAS).status_code == 503


def test_sin_modulo_de_planes_no_se_restringe_nada():
    with _cliente(url="") as cliente:
        assert cliente.get("/administracion/configuracion", headers=CABECERAS).status_code == 200
