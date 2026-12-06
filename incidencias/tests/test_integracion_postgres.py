"""Integración optativa de Fase 6 en Supabase; crea y limpia solo datos FASE6TEST."""

import io
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

pytestmark = pytest.mark.skipif(os.getenv("FASE6_PG_PRUEBA") != "1",
                                reason="Integración real requiere activación explícita.")


def foto():
    salida = io.BytesIO()
    Image.new("RGB", (20, 20), "blue").save(salida, format="JPEG")
    return salida.getvalue()


def test_transiciones_concurrencia_y_limpieza(tmp_path, monkeypatch):
    from app.configuracion.ajustes import ajustes
    from app.configuracion.base import motor
    from app.main import app
    from app.modelos.dominio import (
        ActualizacionIncidencia, AnalisisIA, Area, AsignacionIncidencia,
        Auditoria, Categoria, Distrito, EstadoIncidencia, EvidenciaIncidencia,
        HistorialEstadoIncidencia, Incidencia, Notificacion, Prioridad, Rol,
        IdempotenciaIncidencia,
        SeguidorIncidencia, SesionRenovacion, TokenCorreo, Usuario,
        ValidacionReporte, ahora,
    )
    from app.seguridad.sesiones import _access, token_csrf
    from app.servicios.incidencias import crear_reporte

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("EVENTOS_ASINCRONOS", "false")
    monkeypatch.setenv("RESEND_API_KEY", "")
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("STORAGE_ROOT", str(tmp_path / "evidencias"))
    monkeypatch.setenv("SECRET_KEY", "fase6-test-sesion-local-secreto-no-productivo")
    ajustes.cache_clear()
    motor.cache_clear()
    engine = motor()
    names = ("Ciudadano", "Operador", "Supervisor", "Personal técnico", "Administrador")
    suffix = uuid.uuid4().hex[:10]
    prefix = f"FASE6TEST-{suffix}"
    users = {}
    sessions = {}
    created = False

    try:
        with Session(engine) as db:
            roles = {r.nombre: r.id for r in db.scalars(select(Rol).where(Rol.nombre.in_(names)))}
            area = db.scalar(select(Area).where(Area.activo.is_(True)).order_by(Area.id))
            categoria = db.scalar(select(Categoria).where(Categoria.activo.is_(True)).order_by(Categoria.id))
            prioridad = db.scalar(select(Prioridad).order_by(Prioridad.id))
            distrito = db.scalar(select(Distrito).where(Distrito.activo.is_(True)).order_by(Distrito.id))
            assert len(roles) == 5 and all((area, categoria, prioridad, distrito))
            catalog = (area.nombre, categoria.nombre, prioridad.nombre, distrito.id,
                       area.id, categoria.id, prioridad.id)
            for name, role, test_area in [
                ("ana", "Ciudadano", None), ("beto", "Ciudadano", None),
                ("operador", "Operador", None), ("supervisor", "Supervisor", None),
                ("tecnico", "Personal técnico", area.id),
                ("tecnico2", "Personal técnico", area.id),
                ("admin", "Administrador", None),
            ]:
                user = Usuario(nombre=f"{prefix}-{name}",
                               email=f"{prefix.lower()}-{name}@example.invalid",
                               password="hash-prueba-no-iniciable", rol_id=roles[role],
                               area_id=test_area, activo=True)
                db.add(user)
                db.flush()
                users[name] = user.id
                session = SesionRenovacion(usuario_id=user.id,
                                          token_hash=uuid.uuid4().hex + uuid.uuid4().hex,
                                          vence_en=ahora() + timedelta(hours=2))
                db.add(session)
                db.flush()
                sessions[name] = session.id
            db.commit()
            created = True

        area_name, category_name, priority_name, district_id, area_id, category_id, priority_id = catalog
        def ia_valida(*_):
            return {"valido": True, "categoria": category_name,
                    "prioridad": priority_name, "areaResponsable": area_name,
                    "confianza": 0.94}

        monkeypatch.setattr("app.servicios.incidencias.analizar", ia_valida)
        def actor(client, name):
            client.cookies.clear()
            client.cookies.set("uc_access", _access(users[name], sessions[name]))
            csrf = token_csrf()
            client.cookies.set("uc_csrf", csrf)
            return {"X-CSRF-TOKEN": csrf}

        def create_api(client, headers):
            return client.post("/incidencias", headers=headers,
                               data={"titulo": f"{prefix} Poste apagado",
                                     "descripcion": "Poste sin luz desde ayer por la noche.",
                                     "distrito_id": str(district_id),
                                     "direccion": f"{prefix} Av. Principal"},
                               files={"fotografia": ("prueba.jpg", foto(), "image/jpeg")})

        with TestClient(app) as client:
            assert client.get("/incidencias/mias").status_code == 401
            actor(client, "admin")
            assert client.get("/incidencias/mias").status_code == 403
            citizen = actor(client, "ana")
            monkeypatch.setattr("app.servicios.incidencias.analizar",
                                lambda *_: {"valido": False, "motivo": "Foto no válida."})
            rejected = create_api(client, citizen)
            assert rejected.status_code == 422 and rejected.json()["aceptado"] is False
            with Session(engine) as db:
                assert db.scalars(select(Incidencia).where(
                    Incidencia.ciudadano_id == users["ana"])).all() == []
            monkeypatch.setattr("app.servicios.incidencias.analizar", ia_valida)
            from app.servicios import incidencias as incident_service
            original_notify = incident_service.notificar_evento
            def failed_notify(*_):
                raise RuntimeError("fallo simulado antes del commit")
            before_files = len(list((tmp_path / "evidencias").rglob("*.jpg")))
            monkeypatch.setattr(incident_service, "notificar_evento", failed_notify)
            with pytest.raises(RuntimeError, match="fallo simulado"):
                create_api(client, citizen)
            monkeypatch.setattr(incident_service, "notificar_evento", original_notify)
            assert len(list((tmp_path / "evidencias").rglob("*.jpg"))) == before_files
            with Session(engine) as db:
                assert db.scalars(select(Incidencia).where(
                    Incidencia.ciudadano_id == users["ana"])).all() == []
            citizen["Idempotency-Key"] = f"{prefix}-primer-reporte"
            result = create_api(client, citizen)
            assert result.status_code == 201, result.text
            replay = create_api(client, citizen)
            assert replay.status_code == 201 and replay.json() == result.json()
            iid = uuid.UUID(result.json()["id"])
            assert result.json()["codigo"].startswith("URB-")
            follower = actor(client, "beto")
            assert client.get(f"/incidencias/seguidas/{iid}").status_code == 403
            followed = client.post(f"/incidencias/{iid}/seguir", headers=follower)
            assert followed.status_code == 201
            assert client.post(f"/incidencias/{iid}/seguir", headers=follower).status_code == 200
            assert client.get(f"/incidencias/seguidas/{iid}").status_code == 200
            operator = actor(client, "operador")
            review = client.post(f"/operacion/incidencias/{iid}/revisar", headers=operator,
                                 json={"categoria_id": category_id,
                                       "prioridad_id": priority_id, "area_id": area_id})
            assert review.status_code == 200 and review.json()["estado"] == "Derivado"
            supervisor = actor(client, "supervisor")
            assign = f"/supervision/incidencias/{iid}/asignar"
            assert client.post(assign, headers=supervisor,
                               json={"tecnico_id": users["tecnico"]}).status_code == 200
            # Repetir con el mismo técnico no crea una segunda asignación.
            assert client.post(assign, headers=supervisor,
                               json={"tecnico_id": users["tecnico"]}).status_code == 422
            assert client.post(assign, headers=supervisor,
                               json={"tecnico_id": users["tecnico2"]}).status_code == 200
            tech = actor(client, "tecnico2")
            update = f"/tecnico/tareas/{iid}/actualizar"
            assert client.post(update, headers=tech,
                               data={"accion": "iniciar", "comentario": "Atención iniciada."}).json()["estado"] == "En atención"
            assert client.post(update, headers=tech,
                               data={"accion": "atendido", "comentario": "Luminaria reparada."}).json()["estado"] == "Atendido"
            supervisor = actor(client, "supervisor")
            assert client.post(f"/supervision/incidencias/{iid}/cerrar", headers=supervisor,
                               json={}).json()["estado"] == "Cerrado"
            citizen = actor(client, "ana")
            requested = client.post(f"/incidencias/{iid}/solicitar-revision", headers=citizen,
                                    json={"motivo": "La luz volvió a fallar esta noche."})
            assert requested.status_code == 200 and requested.json()["estado"] == "Revisión solicitada"
            operator = actor(client, "operador")
            resolved = client.post(f"/operacion/incidencias/{iid}/resolver-revision", headers=operator,
                                   json={"decision": "reabrir",
                                         "motivo": "La incidencia necesita nueva atención."})
            assert resolved.status_code == 200 and resolved.json()["estado"] == "En revisión"
            review_again = client.post(f"/operacion/incidencias/{iid}/revisar", headers=operator,
                                       json={"categoria_id": category_id,
                                             "prioridad_id": priority_id, "area_id": area_id})
            assert review_again.status_code == 200
            supervisor = actor(client, "supervisor")
            assert client.post(assign, headers=supervisor,
                               json={"tecnico_id": users["tecnico"]}).status_code == 200
            tech = actor(client, "tecnico")
            impeded = client.post(update, headers=tech,
                                  data={"accion": "impedido",
                                        "comentario": "No hay acceso seguro al poste."})
            assert impeded.status_code == 200 and impeded.json()["estado"] == "Impedido"
            supervisor = actor(client, "supervisor")
            returned = client.post(f"/supervision/incidencias/{iid}/devolver-operador",
                                   headers=supervisor,
                                   json={"motivo": "Revisar el acceso bloqueado al poste."})
            assert returned.status_code == 200 and returned.json()["estado"] == "En revisión"

        def concurrent_create(_):
            with Session(engine) as db:
                user = db.get(Usuario, users["ana"])
                return crear_reporte(db, user, {
                    "titulo": f"{prefix} Reporte simultáneo", "descripcion": "Otra luminaria apagada.",
                    "distrito_id": district_id, "direccion": f"{prefix} Calle adicional",
                }, foto(), "image/jpeg", ia_valida)[0]

        with ThreadPoolExecutor(max_workers=2) as executor:
            parallel = list(executor.map(concurrent_create, range(2)))
        assert len({x["codigo"] for x in parallel}) == 2
        def concurrent_same_key(_):
            with Session(engine) as db:
                user = db.get(Usuario, users["ana"])
                return crear_reporte(db, user, {
                    "titulo": f"{prefix} Reintento simultáneo", "descripcion": "Mismo problema y archivo.",
                    "distrito_id": district_id, "direccion": f"{prefix} Calle de prueba",
                }, foto(), "image/jpeg", ia_valida,
                    clave_idempotencia=f"{prefix}-reintento-paralelo")[0]

        with ThreadPoolExecutor(max_workers=2) as executor:
            same = list(executor.map(concurrent_same_key, range(2)))
        assert same[0] == same[1]
        with Session(engine) as db:
            incident_ids = db.scalars(select(Incidencia.id).where(
                Incidencia.ciudadano_id == users["ana"])).all()
            assert len(incident_ids) == 4
            active = db.scalars(select(AsignacionIncidencia).where(
                AsignacionIncidencia.incidencia_id == iid,
                AsignacionIncidencia.activa.is_(True))).all()
            assert len(active) == 0  # cierre e impedimento desactivaron asignaciones
            assert len(db.scalars(select(HistorialEstadoIncidencia).where(
                HistorialEstadoIncidencia.incidencia_id == iid)).all()) >= 8
            print("FASE6TEST PostgreSQL: ciclo, roles, bloqueo URB y reasignación verificados")
    finally:
        if created:
            with Session(engine) as db:
                user_ids = list(users.values())
                ids = db.scalars(select(Incidencia.id).where(
                    Incidencia.ciudadano_id.in_(user_ids))).all()
                if ids:
                    for model in (ActualizacionIncidencia, AnalisisIA, AsignacionIncidencia,
                                  Auditoria, EvidenciaIncidencia, HistorialEstadoIncidencia,
                                  Notificacion, SeguidorIncidencia, ValidacionReporte):
                        if hasattr(model, "incidencia_id"):
                            db.execute(delete(model).where(model.incidencia_id.in_(ids)))
                db.execute(delete(ValidacionReporte).where(ValidacionReporte.ciudadano_id.in_(user_ids)))
                db.execute(delete(Notificacion).where(Notificacion.usuario_id.in_(user_ids)))
                db.execute(delete(Auditoria).where(Auditoria.usuario_id.in_(user_ids)))
                db.execute(delete(TokenCorreo).where(TokenCorreo.usuario_id.in_(user_ids)))
                db.execute(delete(SesionRenovacion).where(SesionRenovacion.usuario_id.in_(user_ids)))
                db.execute(delete(IdempotenciaIncidencia).where(IdempotenciaIncidencia.actor_id.in_(user_ids)))
                db.execute(delete(Incidencia).where(Incidencia.id.in_(ids)))
                db.execute(delete(Usuario).where(Usuario.id.in_(user_ids)))
                db.commit()
        motor.cache_clear()
        ajustes.cache_clear()


def test_outbox_y_rollback_en_postgresql(monkeypatch):
    from sqlalchemy import func
    from app.configuracion.ajustes import ajustes
    from app.configuracion.base import motor
    from app.main import app  # noqa: F401 - registra listener transaccional
    from app.modelos.dominio import EventoOutbox, Notificacion, Usuario

    monkeypatch.setenv("EVENTOS_ASINCRONOS", "true")
    ajustes.cache_clear()
    engine = motor()
    with Session(engine) as db:
        user_id = db.scalar(select(Usuario.id).order_by(Usuario.id).limit(1))
        before = db.scalar(select(func.count()).select_from(EventoOutbox))
        db.add(Notificacion(usuario_id=user_id, incidencia_id=None,
                            titulo="FASE6TEST rollback", mensaje="No se publicará."))
        db.flush()
        assert db.scalar(select(func.count()).select_from(EventoOutbox)) == before + 1
        db.rollback()
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(EventoOutbox)) == before
    ajustes.cache_clear()
