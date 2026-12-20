"""El modo de Fase 8 enruta cada contrato sin recurrir al monolito."""

import httpx
import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.configuracion import Configuracion
from app.main import crear_app


@pytest.fixture
def cliente():
    destinos = FastAPI()

    @destinos.api_route("/{ruta:path}", methods=["GET", "POST", "PATCH"])
    async def eco(ruta: str, solicitud: Request):
        return {
            "origen": solicitud.headers.get("host", "").split(":")[0],
            "ruta": ruta,
            "metodo": solicitud.method,
            "cookie": solicitud.headers.get("cookie"),
            "csrf": solicitud.headers.get("x-csrf-token"),
        }

    config = Configuracion(
        1, 1,
        catalogos_url="http://catalogos:8002",
        notificaciones_url="http://notificaciones:8003",
        auditoria_url="http://auditoria:8004",
        evidencias_url="http://evidencias:8005",
        identidad_url="http://identidad:8006",
        incidencias_url="http://incidencias:8007",
        flujo_url="http://flujo:8008",
        suscripciones_url="http://suscripciones:8009",
    )
    with TestClient(crear_app(config, httpx.ASGITransport(app=destinos))) as sesion:
        yield sesion


@pytest.mark.parametrize(("metodo", "ruta", "origen"), [
    ("GET", "/panel/resumen", "flujo"),
    ("GET", "/administracion/configuracion", "catalogos"),
    ("PATCH", "/administracion/configuracion", "catalogos"),
    ("GET", "/institucion", "catalogos"),
    ("GET", "/administracion/institucion", "catalogos"),
    ("PATCH", "/administracion/institucion", "catalogos"),
    ("GET", "/catalogos", "catalogos"),
    ("GET", "/notificaciones", "notificaciones"),
    ("GET", "/administracion/auditoria", "auditoria"),
    ("GET", "/administracion/auditoria/exportar", "auditoria"),
    ("GET", "/administracion/incidencias/exportar", "flujo"),
    ("GET", "/planes", "suscripciones"),
    ("GET", "/suscripcion", "suscripciones"),
    ("GET", "/suscripcion/funciones", "suscripciones"),
    ("PATCH", "/suscripcion", "suscripciones"),
    ("GET", "/suscripcion/pagos", "suscripciones"),
    ("POST", "/suscripcion/pagos", "suscripciones"),
    ("POST", "/suscripcion/pagos/00000000-0000-0000-0000-000000000001/verificar", "suscripciones"),
    ("POST", "/pagos/aviso", "suscripciones"),
    ("GET", "/dashboard", "identidad"),
    ("POST", "/login", "identidad"),
    ("GET", "/incidencias", "incidencias"),
    ("POST", "/operacion/incidencias/uno/revisar", "incidencias"),
    ("GET", "/operacion/incidencias", "flujo"),
    ("GET", "/incidencias/00000000-0000-0000-0000-000000000001/evidencias/00000000-0000-0000-0000-000000000002", "evidencias"),
])
def test_enrutamiento_sin_monolito(cliente, metodo, ruta, origen):
    respuesta = cliente.request(
        metodo, ruta,
        headers={"Cookie": "uc_access=ejemplo", "X-CSRF-TOKEN": "csrf"},
    )
    assert respuesta.status_code == 200
    assert respuesta.json()["origen"] == origen
    assert respuesta.json()["cookie"] == "uc_access=ejemplo"
    assert respuesta.json()["csrf"] == "csrf"


@pytest.mark.parametrize(("metodo", "ruta"), [
    ("GET", "/interno/plan"), ("POST", "/interno/uso"), ("POST", "/suscripcion"),
    ("DELETE", "/suscripcion"), ("GET", "/pagos/aviso"), ("DELETE", "/suscripcion/pagos"),
    ("POST", "/suscripcion/pagos/otro/verificar"),
])
def test_rutas_internas_de_suscripciones_no_se_exponen(cliente, metodo, ruta):
    assert cliente.request(metodo, ruta).status_code == 404


def test_ruta_desconocida_devuelve_404(cliente):
    respuesta = cliente.get("/ruta-desconocida")
    assert respuesta.status_code == 404


def test_el_aviso_de_pago_conserva_firma_y_consulta():
    """La firma se calcula con data.id y x-request-id: el gateway no puede tocarlos."""
    destinos = FastAPI()

    @destinos.post("/pagos/aviso")
    async def eco(solicitud: Request):
        return {"data_id": solicitud.query_params.get("data.id"),
                "firma": solicitud.headers.get("x-signature"),
                "pedido": solicitud.headers.get("x-request-id")}

    config = Configuracion(1, 1, suscripciones_url="http://suscripciones:8009")
    with TestClient(crear_app(config, httpx.ASGITransport(app=destinos))) as sesion:
        respuesta = sesion.post("/pagos/aviso?data.id=123&type=payment",
                                headers={"x-signature": "ts=1,v1=abc", "x-request-id": "p-1"})
    assert respuesta.json() == {"data_id": "123", "firma": "ts=1,v1=abc", "pedido": "p-1"}
