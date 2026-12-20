"""Contratos reales del proceso escritor con SQLite y proveedores simulados."""

import io
import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app.configuracion.ajustes import ajustes
from app.configuracion.base import Base, sesion_bd
from app.main import app
from app.modelos.dominio import (
    AnalisisIA, Area, AsignacionIncidencia, Categoria, ConfiguracionSistema, Distrito,
    EstadoIncidencia, EvidenciaIncidencia, HistorialEstadoIncidencia,
    Incidencia, Prioridad, Rol, SesionRenovacion, Usuario, ahora,
)
from app.seguridad.sesiones import _access, token_csrf


@pytest.fixture
def entorno(tmp_path, monkeypatch):
    motor = (create_engine(f"sqlite:///{(tmp_path / 'servicio.sqlite').as_posix()}",
                          connect_args={"check_same_thread": False}).execution_options(schema_translate_map={'uc_identidad': None, 'uc_catalogos': None, 'uc_incidencias': None, 'uc_notificaciones': None, 'uc_auditoria': None, 'uc_integracion': None}))
    Base.metadata.create_all(motor)
    fabrica = sessionmaker(motor, expire_on_commit=False)
    with fabrica() as db:
        db.add_all(Rol(nombre=n) for n in
                   ["Ciudadano", "Operador", "Supervisor", "Personal técnico", "Administrador"])
        db.add_all(EstadoIncidencia(nombre=n) for n in
                   ["En revisión", "Derivado", "Asignado", "En atención", "Atendido",
                    "Cerrado", "Revisión solicitada", "Impedido"])
        db.add_all([Area(nombre="Alumbrado público"), Categoria(nombre="Iluminación"),
                    Prioridad(nombre="Media", nivel=2),
                    Distrito(nombre="Chimbote", provincia="Santa", departamento="Áncash"),
                    ConfiguracionSistema(clave="ALERTAS_DUPLICADOS_ACTIVAS", valor="true")])
        db.commit()
        for id_rol, nombre, area in [(1, "ana", None), (1, "beto", None),
                                     (2, "operador", None), (3, "supervisor", None),
                                     (4, "tecnico", 1), (4, "tecnico2", 1),
                                     (5, "admin", None)]:
            db.add(Usuario(nombre=nombre, email=f"{nombre}@example.com", password="no-se-usa",
                           rol_id=id_rol, area_id=area, activo=True))
        db.commit()
        users = {u.nombre: u.id for u in db.scalars(select(Usuario)).all()}
        sessions = {}
        for nombre, usuario_id in users.items():
            session = SesionRenovacion(usuario_id=usuario_id,
                                      token_hash=uuid.uuid4().hex + uuid.uuid4().hex,
                                      vence_en=ahora() + timedelta(days=1))
            db.add(session)
            db.flush()
            sessions[nombre] = session.id
        db.commit()
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    monkeypatch.setenv("SECRET_KEY", "secreto-aislado-con-longitud-para-pruebas-locales")
    monkeypatch.setenv("STORAGE_ROOT", str(tmp_path / "fotos"))
    monkeypatch.setenv("EVENTOS_ASINCRONOS", "false")
    monkeypatch.setenv("RESEND_API_KEY", "")
    ajustes.cache_clear()

    def db_test():
        with fabrica() as db:
            yield db

    app.dependency_overrides[sesion_bd] = db_test
    with TestClient(app) as client:
        yield client, fabrica, users, sessions, tmp_path
    app.dependency_overrides.clear()
    ajustes.cache_clear()
    motor.dispose()


def actor(client, nombre, users, sessions):
    client.cookies.clear()
    client.cookies.set("uc_access", _access(users[nombre], sessions[nombre]))
    csrf = token_csrf()
    client.cookies.set("uc_csrf", csrf)
    return {"X-CSRF-TOKEN": csrf}


def test_consultas_y_permiso_por_recurso(entorno):
    client, fabrica, users, sessions, _ = entorno
    with fabrica() as db:
        item = Incidencia(codigo="FASE6-LECTURA", ciudadano_id=users["ana"],
                         titulo="Poste apagado", descripcion="Sin luz desde anoche.",
                         categoria_id=1, prioridad_id=1, area_id=1,
                         estado_id=3, distrito_id=1, direccion="Av. Principal")
        db.add(item)
        db.flush()
        db.add(AsignacionIncidencia(incidencia_id=item.id,
                                    tecnico_id=users["tecnico"],
                                    asignado_por=users["supervisor"],
                                    fecha_asignacion=ahora(), activa=True))
        db.commit()
        iid = item.id
    assert client.get("/tecnico/tareas").status_code == 401
    actor(client, "ana", users, sessions)
    assert client.get("/tecnico/tareas").status_code == 403
    actor(client, "admin", users, sessions)
    assert client.get("/supervision/equipo").status_code == 403
    actor(client, "tecnico2", users, sessions)
    assert client.get(f"/tecnico/tareas/{iid}").status_code == 403
    actor(client, "tecnico", users, sessions)
    assert client.get("/tecnico/tareas").json()["total"] == 1
    assert client.get(f"/tecnico/tareas/{iid}").status_code == 200
    assert client.get("/tecnico/historial").json()["total"] == 0
    actor(client, "supervisor", users, sessions)
    assert len(client.get("/supervision/equipo").json()) == 2
    assert client.get("/supervision/incidencias").json()["total"] == 1
    assert client.get(f"/supervision/incidencias/{iid}").status_code == 200
    operator_headers = actor(client, "operador", users, sessions)
    assert client.get("/operacion/incidencias/todas").json()["total"] == 1
    assert client.get(f"/operacion/incidencias/{iid}").status_code == 200
    # El servicio lector no publica los comandos de asignación.
    assert client.post(f"/supervision/incidencias/{iid}/asignar", headers=operator_headers,
                       json={"tecnico_id": users["tecnico2"]}).status_code == 404


def test_listas_del_operador_devuelven_la_confianza_de_la_ia_y_las_demas_no(entorno):
    client, fabrica, users, sessions, _ = entorno
    with fabrica() as db:
        con_ia = Incidencia(codigo="IA-CONFIANZA", ciudadano_id=users["ana"], titulo="Parque con basura",
                            descripcion="Basura acumulada.", categoria_id=1, prioridad_id=1, area_id=1,
                            estado_id=1, distrito_id=1, direccion="Av. Principal")
        sin_ia = Incidencia(codigo="IA-SIN-ANALISIS", ciudadano_id=users["ana"], titulo="Poste apagado",
                            descripcion="Sin luz.", categoria_id=1, prioridad_id=1, area_id=1,
                            estado_id=3, distrito_id=1, direccion="Av. Secundaria")
        db.add_all([con_ia, sin_ia])
        db.flush()
        db.add(AnalisisIA(incidencia_id=con_ia.id, categoria_sugerida_id=1, prioridad_sugerida_id=1,
                          area_sugerida_id=1, confianza=0.5))
        db.commit()
    actor(client, "operador", users, sessions)
    todas = {fila["codigo"]: fila for fila in client.get("/operacion/incidencias/todas").json()["data"]}
    assert todas["IA-CONFIANZA"]["confianza"] == 0.5
    assert todas["IA-SIN-ANALISIS"]["confianza"] is None
    bandeja = {fila["codigo"]: fila for fila in client.get("/operacion/incidencias").json()["data"]}
    assert bandeja["IA-CONFIANZA"]["confianza"] == 0.5
    actor(client, "supervisor", users, sessions)
    for fila in client.get("/supervision/incidencias").json()["data"]:
        assert "confianza" not in fila


def test_detalle_reasignado_distingue_antiguo_asignado_de_tercero(entorno):
    client, fabrica, users, sessions, _ = entorno
    with fabrica() as db:
        item = Incidencia(codigo="FASE6-REASIGNADA", ciudadano_id=users["ana"],
                         titulo="Poste apagado", descripcion="Sin luz desde anoche.",
                         categoria_id=1, prioridad_id=1, area_id=1,
                         estado_id=3, distrito_id=1, direccion="Av. Principal")
        db.add(item)
        db.flush()
        primera = AsignacionIncidencia(incidencia_id=item.id,
                                      tecnico_id=users["tecnico"],
                                      asignado_por=users["supervisor"],
                                      fecha_asignacion=ahora(), activa=True)
        db.add(primera)
        db.commit()
        iid = item.id

    actor(client, "tecnico", users, sessions)
    assert client.get(f"/tecnico/tareas/{iid}").status_code == 200
    actor(client, "tecnico2", users, sessions)
    tercero = client.get(f"/tecnico/tareas/{iid}")
    assert tercero.status_code == 403 and "codigo" not in tercero.json()

    with fabrica() as db:
        primera = db.get(AsignacionIncidencia, primera.id)
        primera.activa = False
        primera.fecha_fin = ahora()
        db.add(AsignacionIncidencia(incidencia_id=iid,
                                    tecnico_id=users["tecnico2"],
                                    asignado_por=users["supervisor"],
                                    fecha_asignacion=ahora(), activa=True))
        db.commit()

    actor(client, "tecnico", users, sessions)
    reasignada = client.get(f"/tecnico/tareas/{iid}")
    assert reasignada.status_code == 403
    assert reasignada.json() == {
        "codigo": "TAREA_REASIGNADA",
        "mensaje": "Esta tarea fue reasignada. Ya no se encuentra asignada a tu cuenta.",
    }
    actor(client, "tecnico2", users, sessions)
    assert client.get(f"/tecnico/tareas/{iid}").status_code == 200


# ---- Planes de suscripción: exportar incidencias ---------------------------

def _con_plan(monkeypatch, funciones, caido=False):
    import httpx
    from app.servicios import planes

    def atender(_peticion):
        if caido:
            raise httpx.ConnectError("sin conexión")
        return httpx.Response(200, json={"plan": {"funciones": funciones}})

    monkeypatch.setenv("SUSCRIPCIONES_URL", "http://suscripciones.test")
    monkeypatch.setenv("EVENTOS_TOKEN", "token-de-prueba")
    ajustes.cache_clear()
    planes.olvidar()
    monkeypatch.setattr(planes, "_TRANSPORTE", httpx.MockTransport(atender))


def _incidencia(fabrica, users, titulo="Poste apagado"):
    with fabrica() as db:
        db.add(Incidencia(codigo="FASE6-EXPORTAR", ciudadano_id=users["ana"], titulo=titulo,
                          descripcion="Sin luz desde anoche.", categoria_id=1, prioridad_id=1,
                          area_id=1, estado_id=3, distrito_id=1, direccion="Av. Principal"))
        db.commit()


def test_exportar_incidencias_depende_de_la_funcion_del_plan(entorno, monkeypatch):
    client, fabrica, users, sessions, _ = entorno
    _incidencia(fabrica, users, titulo="=SUMA(1;1)")
    _con_plan(monkeypatch, {"exportar_incidencias": False})
    actor(client, "admin", users, sessions)
    respuesta = client.get("/administracion/incidencias/exportar")
    assert respuesta.status_code == 403
    assert "plan actual no incluye" in respuesta.json()["mensaje"]

    _con_plan(monkeypatch, {"exportar_incidencias": True})
    respuesta = client.get("/administracion/incidencias/exportar")
    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"].startswith("text/csv")
    texto = respuesta.content.decode("utf-8-sig")
    assert texto.splitlines()[0].startswith("codigo,titulo,estado")
    assert "FASE6-EXPORTAR" in texto and "'=SUMA" in texto
    assert client.get("/administracion/incidencias/exportar?estado=Inexistente").status_code == 422

    actor(client, "supervisor", users, sessions)
    assert client.get("/administracion/incidencias/exportar").status_code == 200
    actor(client, "ana", users, sessions)
    assert client.get("/administracion/incidencias/exportar").status_code == 403


def test_exportar_sin_conocer_el_plan_no_concede_la_funcion(entorno, monkeypatch):
    client, _, users, sessions, _ = entorno
    _con_plan(monkeypatch, {}, caido=True)
    actor(client, "admin", users, sessions)
    assert client.get("/administracion/incidencias/exportar").status_code == 503
