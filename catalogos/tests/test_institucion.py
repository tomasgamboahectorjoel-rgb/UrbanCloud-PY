"""Datos de la institución: lectura pública, edición solo del administrador y auditoría."""

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.pool import StaticPool

from app.configuracion import Configuracion
from app.main import crear_app


CAMPOS = ("nombre", "nombre_corto", "correo", "telefono", "direccion")
ADMIN = {"Cookie": "uc_access=vigente; rol=admin", "X-CSRF-TOKEN": "correcto"}


def _datos(**cambios):
    base = {c: "" for c in CAMPOS}
    base.update(nombre="Municipalidad Distrital de Prueba", nombre_corto="Prueba",
                correo="atencion@prueba.gob.pe", telefono="043 123456")
    base.update(cambios)
    return base


def _crear_motor(con_claves: bool):
    motor = (create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool,
    ).execution_options(schema_translate_map={
        "uc_identidad": None, "uc_catalogos": None, "uc_incidencias": None,
        "uc_notificaciones": None, "uc_auditoria": None}))
    with motor.begin() as conexion:
        conexion.execute(text("""CREATE TABLE configuraciones_sistema (
            id INTEGER PRIMARY KEY, clave TEXT UNIQUE, valor TEXT NOT NULL, descripcion TEXT)"""))
        conexion.execute(text("""CREATE TABLE auditorias (
            id INTEGER PRIMARY KEY, usuario_id INTEGER, accion TEXT, entidad TEXT,
            valores_anteriores JSON, valores_nuevos JSON, created_at DATETIME NOT NULL)"""))
        conexion.execute(text("INSERT INTO configuraciones_sistema (clave, valor) VALUES "
                              "('UMBRAL_CONFIANZA_IA', '70'), ('ALERTAS_DUPLICADOS_ACTIVAS', 'true')"))
        if con_claves:
            for campo in CAMPOS:
                conexion.execute(text("INSERT INTO configuraciones_sistema (clave, valor) VALUES (:c, '')"),
                                 {"c": "INSTITUCION_" + campo.upper()})
    return motor


def _cliente(motor):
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

    return TestClient(crear_app(Configuracion("sqlite://", "http://identidad:8006"),
                                httpx.MockTransport(identidad), motor))


@pytest.fixture
def entorno():
    motor = _crear_motor(con_claves=True)
    with _cliente(motor) as cliente:
        yield cliente, motor
    motor.dispose()


def test_lectura_publica_con_valores_por_defecto():
    motor = _crear_motor(con_claves=False)   # base sin migrar: debe responder igual
    with _cliente(motor) as cliente:
        respuesta = cliente.get("/institucion")      # sin cookie: es pública
        assert respuesta.status_code == 200
        assert respuesta.json()["nombre_corto"] == "Nuevo Chimbote"
        assert set(respuesta.json()) == set(CAMPOS)
    motor.dispose()


def test_guardar_actualiza_audita_y_no_mezcla_con_configuracion(entorno):
    cliente, motor = entorno
    respuesta = cliente.patch("/administracion/institucion", headers=ADMIN, json=_datos())
    assert respuesta.status_code == 200
    assert respuesta.json()["nombre"] == "Municipalidad Distrital de Prueba"
    assert cliente.get("/institucion").json()["telefono"] == "043 123456"
    with motor.connect() as conexion:
        filas = conexion.execute(text("SELECT usuario_id, accion, entidad FROM auditorias")).all()
        assert filas == [(3, "institucion_actualizada", "institucion")]
    # La pantalla de Configuración no debe recibir las claves de la institución.
    claves = {f["clave"] for f in cliente.get("/administracion/configuracion", headers=ADMIN).json()}
    assert claves == {"UMBRAL_CONFIANZA_IA", "ALERTAS_DUPLICADOS_ACTIVAS"}


def test_sin_cambios_no_audita(entorno):
    cliente, motor = entorno
    assert cliente.patch("/administracion/institucion", headers=ADMIN, json=_datos()).status_code == 200
    assert cliente.patch("/administracion/institucion", headers=ADMIN, json=_datos()).status_code == 200
    with motor.connect() as conexion:
        assert conexion.scalar(text("SELECT COUNT(*) FROM auditorias")) == 1


def test_permisos_y_csrf(entorno):
    cliente, _ = entorno
    ruta = "/administracion/institucion"
    assert cliente.get(ruta).status_code == 401
    assert cliente.get(ruta, headers={"Cookie": "uc_access=vigente"}).status_code == 403
    assert cliente.patch(ruta, headers={"Cookie": "uc_access=vigente; rol=admin"},
                         json=_datos()).status_code == 419
    assert cliente.patch(ruta, headers={"Cookie": "uc_access=vigente", "X-CSRF-TOKEN": "correcto"},
                         json=_datos()).status_code == 403


@pytest.mark.parametrize("cambio", [
    {"nombre": "ab"}, {"correo": "no-es-correo"}, {"nombre_corto": "x" * 61},
    {"direccion": "Av. 1\nAv. 2"}, {"campo_extra": "x"},
])
def test_validacion(entorno, cambio):
    cliente, motor = entorno
    assert cliente.patch("/administracion/institucion", headers=ADMIN,
                         json=_datos(**cambio)).status_code == 422
    with motor.connect() as conexion:
        assert conexion.scalar(text("SELECT COUNT(*) FROM auditorias")) == 0


def test_base_sin_claves_no_deja_guardar():
    motor = _crear_motor(con_claves=False)
    with _cliente(motor) as cliente:
        r = cliente.patch("/administracion/institucion", headers=ADMIN, json=_datos())
        assert r.status_code == 503
    motor.dispose()
