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
    Area, AsignacionIncidencia, Categoria, ConfiguracionSistema, Distrito,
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


def imagen():
    salida = io.BytesIO()
    Image.new("RGB", (20, 20), "blue").save(salida, format="JPEG")
    return salida.getvalue()


def crear(client, headers):
    return client.post("/incidencias", headers=headers,
                       data={"titulo": "Poste apagado", "descripcion": "Poste sin luz desde anoche.",
                             "distrito_id": "1", "direccion": "Av. Principal"},
                       files={"fotografia": ("poste.jpg", imagen(), "image/jpeg")})


def ia_valida(*_):
    return {"valido": True, "categoria": "Iluminación", "prioridad": "Media",
            "areaResponsable": "Alumbrado público", "confianza": 0.92}


@pytest.mark.parametrize("descripcion", [" " * 20, "Poste " + " " * 20 + "roto"])
def test_descripcion_sin_texto_suficiente_no_crea_reporte(entorno, descripcion):
    client, fabrica, users, sessions, _ = entorno
    headers = actor(client, "ana", users, sessions)
    respuesta = client.post(
        "/incidencias", headers=headers,
        data={"titulo": "Poste apagado", "descripcion": descripcion,
              "distrito_id": "1", "direccion": "Av. Principal"},
        files={"fotografia": ("poste.jpg", imagen(), "image/jpeg")},
    )
    assert respuesta.status_code == 422
    assert respuesta.json()["mensaje"] == (
        "Escribe al menos 15 caracteres de texto en la descripción, sin contar espacios."
    )
    with fabrica() as db:
        assert db.scalar(select(func.count()).select_from(Incidencia)) == 0


def test_fotografia_de_mas_de_3_mib_se_rechaza_con_aviso_de_peso_y_sin_llamar_a_la_ia(entorno, monkeypatch):
    client, fabrica, users, sessions, _ = entorno
    llamadas = []
    monkeypatch.setattr("app.servicios.incidencias.analizar", lambda *a: llamadas.append(a) or ia_valida())
    headers = actor(client, "ana", users, sessions)
    respuesta = client.post(
        "/incidencias", headers=headers,
        data={"titulo": "Poste apagado", "descripcion": "Poste sin luz desde anoche.",
              "distrito_id": "1", "direccion": "Av. Principal"},
        files={"fotografia": ("grande.jpg", b"\xff\xd8" + b"0" * (3 * 1024 * 1024 + 10), "image/jpeg")},
    )
    assert respuesta.status_code == 422
    assert respuesta.json()["mensaje"] == (
        "La fotografía pesa más de 3 MiB, que es el máximo permitido. Elige una más liviana."
    )
    assert llamadas == []
    with fabrica() as db:
        assert db.scalar(select(func.count()).select_from(Incidencia)) == 0


def test_fotografia_con_formato_no_permitido_se_rechaza_con_aviso_de_formato(entorno):
    client, fabrica, users, sessions, _ = entorno
    headers = actor(client, "ana", users, sessions)
    respuesta = client.post(
        "/incidencias", headers=headers,
        data={"titulo": "Poste apagado", "descripcion": "Poste sin luz desde anoche.",
              "distrito_id": "1", "direccion": "Av. Principal"},
        files={"fotografia": ("animada.gif", imagen(), "image/gif")},
    )
    assert respuesta.status_code == 422
    assert respuesta.json()["mensaje"] == "Usa una fotografía en formato JPG o PNG."


def test_reasignacion_conflicto_y_actualizacion_del_antiguo_tecnico(entorno, monkeypatch):
    client, fabrica, users, sessions, _ = entorno
    monkeypatch.setattr("app.servicios.incidencias.analizar", ia_valida)
    citizen = actor(client, "ana", users, sessions)
    created = crear(client, citizen)
    assert created.status_code == 201
    iid = created.json()["id"]
    operator = actor(client, "operador", users, sessions)
    assert client.post(f"/operacion/incidencias/{iid}/revisar", headers=operator,
                       json={"categoria_id": 1, "prioridad_id": 1, "area_id": 1}).status_code == 200
    supervisor = actor(client, "supervisor", users, sessions)
    route = f"/supervision/incidencias/{iid}/asignar"
    assert client.post(route, headers=supervisor,
                       json={"tecnico_id": users["tecnico"],
                             "responsable_actual_id": None}).status_code == 200
    duplicate = client.post(route, headers=supervisor,
                            json={"tecnico_id": users["tecnico"],
                                  "responsable_actual_id": users["tecnico"]})
    assert duplicate.status_code == 422
    assert client.post(route, headers=supervisor,
                       json={"tecnico_id": users["tecnico2"],
                             "responsable_actual_id": users["tecnico"]}).status_code == 200
    stale = client.post(route, headers=supervisor,
                        json={"tecnico_id": users["tecnico"],
                              "responsable_actual_id": users["tecnico"]})
    assert stale.status_code == 409
    with fabrica() as db:
        active = db.scalars(select(AsignacionIncidencia).where(
            AsignacionIncidencia.incidencia_id == uuid.UUID(iid),
            AsignacionIncidencia.activa.is_(True))).all()
        assert len(active) == 1 and active[0].tecnico_id == users["tecnico2"]

    previous = actor(client, "tecnico", users, sessions)
    rejected = client.post(f"/tecnico/tareas/{iid}/actualizar", headers=previous,
                           data={"accion": "iniciar", "comentario": "Avance no permitido."})
    assert rejected.status_code == 403
    assert rejected.json()["codigo"] == "TAREA_REASIGNADA"
    outsider = actor(client, "admin", users, sessions)
    generic = client.post(f"/tecnico/tareas/{iid}/actualizar", headers=outsider,
                          data={"accion": "iniciar", "comentario": "Avance no permitido."})
    assert generic.status_code == 403 and "codigo" not in generic.json()

    supervisor = actor(client, "supervisor", users, sessions)
    legitimate = client.post(route, headers=supervisor,
                             json={"tecnico_id": users["tecnico"],
                                   "responsable_actual_id": users["tecnico2"]})
    assert legitimate.status_code == 200
    with fabrica() as db:
        active = db.scalars(select(AsignacionIncidencia).where(
            AsignacionIncidencia.incidencia_id == uuid.UUID(iid),
            AsignacionIncidencia.activa.is_(True))).all()
        assert len(active) == 1 and active[0].tecnico_id == users["tecnico"]


def test_cinco_roles_y_ciclo_de_incidencia(entorno, monkeypatch):
    client, fabrica, users, sessions, _ = entorno
    monkeypatch.setattr("app.servicios.incidencias.analizar", ia_valida)
    assert client.get("/incidencias/mias").status_code == 401
    admin = actor(client, "admin", users, sessions)
    assert client.post("/incidencias", headers=admin).status_code == 403
    citizen = actor(client, "ana", users, sessions)
    new = crear(client, citizen)
    assert new.status_code == 201, new.text
    iid = new.json()["id"]
    assert client.get(f"/incidencias/{iid}").status_code == 200
    actor(client, "beto", users, sessions)
    assert client.get(f"/incidencias/{iid}").status_code == 403
    operator = actor(client, "operador", users, sessions)
    review = client.post(f"/operacion/incidencias/{iid}/revisar", headers=operator,
                         json={"categoria_id": 1, "prioridad_id": 1, "area_id": 1})
    assert review.status_code == 200 and review.json()["estado"] == "Derivado"
    supervisor = actor(client, "supervisor", users, sessions)
    route = f"/supervision/incidencias/{iid}/asignar"
    assert client.post(route, headers=supervisor, json={"tecnico_id": users["tecnico"]}).status_code == 200
    assert client.post(route, headers=supervisor, json={"tecnico_id": users["tecnico2"]}).status_code == 200
    with fabrica() as db:
        active = db.scalars(select(AsignacionIncidencia).where(AsignacionIncidencia.activa.is_(True))).all()
        assert len(active) == 1 and active[0].tecnico_id == users["tecnico2"]
    tech = actor(client, "tecnico2", users, sessions)
    update = f"/tecnico/tareas/{iid}/actualizar"
    assert client.post(update, headers=tech, data={"accion": "iniciar", "comentario": "Inicio de atención."}).json()["estado"] == "En atención"
    assert client.post(update, headers=tech, data={"accion": "atendido", "comentario": "Trabajo terminado."}).json()["estado"] == "Atendido"
    supervisor = actor(client, "supervisor", users, sessions)
    assert client.post(f"/supervision/incidencias/{iid}/cerrar", headers=supervisor,
                       json={}).json()["estado"] == "Cerrado"
    citizen = actor(client, "ana", users, sessions)
    revision = client.post(f"/incidencias/{iid}/solicitar-revision", headers=citizen,
                           json={"motivo": "El poste sigue apagado en la noche."})
    assert revision.status_code == 200 and revision.json()["estado"] == "Revisión solicitada"
    with fabrica() as db:
        assert db.scalar(select(func.count()).select_from(HistorialEstadoIncidencia)) >= 7
        assert db.scalar(select(func.count()).select_from(EvidenciaIncidencia)) == 1


def test_ia_invalida_y_fallo_revierten_sin_incidencia(entorno, monkeypatch):
    client, fabrica, users, sessions, root = entorno
    headers = actor(client, "ana", users, sessions)
    monkeypatch.setattr("app.servicios.incidencias.analizar",
                        lambda *_: {"valido": False, "motivo": "Imagen no válida."})
    assert crear(client, headers).status_code == 422
    with fabrica() as db:
        assert db.scalar(select(func.count()).select_from(Incidencia)) == 0

    def fail(*_):
        raise RuntimeError("IA caída")

    monkeypatch.setattr("app.servicios.incidencias.analizar", fail)
    with pytest.raises(RuntimeError, match="IA caída"):
        crear(client, headers)
    with fabrica() as db:
        assert db.scalar(select(func.count()).select_from(Incidencia)) == 0
    assert len(list((root / "fotos").rglob("*.jpg"))) == 1


def test_clave_de_idempotencia_devuelve_mismo_reporte_sin_duplicarlo(entorno, monkeypatch):
    client, fabrica, users, sessions, _ = entorno
    monkeypatch.setattr("app.servicios.incidencias.analizar", ia_valida)
    headers = {**actor(client, "ana", users, sessions),
               "Idempotency-Key": "fase6-alta-0001"}
    first = crear(client, headers)
    second = crear(client, headers)
    assert first.status_code == second.status_code == 201
    assert first.json() == second.json()
    with fabrica() as db:
        assert db.scalar(select(func.count()).select_from(Incidencia)) == 1
        assert db.scalar(select(func.count()).select_from(EvidenciaIncidencia)) == 1
    other = client.post("/incidencias", headers=headers,
                        data={"titulo": "Otro título", "descripcion": "Poste sin luz desde anoche.",
                              "distrito_id": "1", "direccion": "Av. Principal"},
                        files={"fotografia": ("poste.jpg", imagen(), "image/jpeg")})
    assert other.status_code == 409


# ---- Planes de suscripción -------------------------------------------------

def _con_planes(monkeypatch, nivel="intermedio", caido=False):
    """Simula el servicio de suscripciones y devuelve la lista de llamadas recibidas."""
    import httpx
    from app.servicios import planes

    llamadas = []

    def atender(peticion):
        llamadas.append((peticion.method, peticion.url.path))
        if caido:
            raise httpx.ConnectError("sin conexión")
        if peticion.url.path == "/interno/plan":
            return httpx.Response(200, json={
                "plan": {"codigo": "municipal", "nivel_ia": nivel, "limites": {}, "funciones": {}},
                "uso": {"periodo": "2026-12", "reportes": 0}})
        return httpx.Response(200, json={"reportes": 1})

    monkeypatch.setenv("SUSCRIPCIONES_URL", "http://suscripciones.test")
    monkeypatch.setenv("EVENTOS_TOKEN", "token-de-prueba")
    ajustes.cache_clear()
    planes.olvidar()
    monkeypatch.setattr(planes, "_TRANSPORTE", httpx.MockTransport(atender))
    return llamadas


def test_el_plan_define_el_nivel_de_ia_y_cuenta_el_uso(entorno, monkeypatch):
    client, fabrica, users, sessions, _ = entorno
    llamadas = _con_planes(monkeypatch, nivel="avanzado")
    recibido = []

    def ia(*args):
        recibido.append(args[3])
        return ia_valida()

    monkeypatch.setattr("app.servicios.incidencias.analizar", ia)
    headers = actor(client, "ana", users, sessions)
    assert crear(client, headers).status_code == 201
    assert recibido == ["avanzado"]
    assert ("POST", "/interno/uso") in llamadas


def test_si_suscripciones_no_responde_el_ciudadano_sigue_reportando(entorno, monkeypatch):
    client, fabrica, users, sessions, _ = entorno
    _con_planes(monkeypatch, caido=True)
    recibido = []

    def ia(*args):
        recibido.append(args[3])
        return ia_valida()

    monkeypatch.setattr("app.servicios.incidencias.analizar", ia)
    headers = actor(client, "ana", users, sessions)
    assert crear(client, headers).status_code == 201
    assert recibido == [None]   # sin plan conocido el clasificador usa su modelo por defecto


def test_limite_de_envios_por_hora_es_igual_en_todos_los_planes(entorno, monkeypatch):
    client, fabrica, users, sessions, _ = entorno
    monkeypatch.setenv("REPORTES_POR_HORA", "2")
    ajustes.cache_clear()
    monkeypatch.setattr("app.servicios.incidencias.analizar", ia_valida)
    headers = actor(client, "ana", users, sessions)
    assert crear(client, headers).status_code == 201
    assert crear(client, headers).status_code == 201
    tercero = crear(client, headers)
    assert tercero.status_code == 429
    assert "muchos reportes" in tercero.json()["mensaje"]
    with fabrica() as db:
        assert db.scalar(select(func.count()).select_from(Incidencia)) == 2
