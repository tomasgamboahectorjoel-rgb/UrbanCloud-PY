"""Lecturas de Asignación/Flujo sobre Supabase real con datos FASE6TEST."""

import os
import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

pytestmark = pytest.mark.skipif(os.getenv("FASE6_PG_PRUEBA") != "1",
                                reason="Requiere activación explícita.")


def test_lector_consulta_asignacion_y_permiso_real(monkeypatch):
    from app.configuracion.ajustes import ajustes
    from app.configuracion.base import motor
    from app.main import app
    from app.modelos.dominio import (
        Area, AsignacionIncidencia, Categoria, Distrito, EstadoIncidencia,
        Incidencia, Prioridad, Rol, SesionRenovacion, Usuario, ahora,
    )
    from app.seguridad.sesiones import _access

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("SECRET_KEY", "fase6-lector-local-secreto-de-prueba")
    ajustes.cache_clear()
    motor.cache_clear()
    engine = motor()
    prefix = f"FASE6TEST-{uuid.uuid4().hex[:10]}"
    users, sessions = {}, {}
    incident_id = None
    try:
        with Session(engine) as db:
            roles = {r.nombre: r.id for r in db.scalars(select(Rol).where(Rol.nombre.in_(
                ["Ciudadano", "Supervisor", "Personal técnico", "Administrador", "Operador"]))).all()}
            area = db.scalar(select(Area).where(Area.activo.is_(True)).order_by(Area.id))
            category = db.scalar(select(Categoria).where(Categoria.activo.is_(True)).order_by(Categoria.id))
            priority = db.scalar(select(Prioridad).order_by(Prioridad.id))
            district = db.scalar(select(Distrito).where(Distrito.activo.is_(True)).order_by(Distrito.id))
            state = db.scalar(select(EstadoIncidencia).where(EstadoIncidencia.nombre == "Asignado"))
            assert len(roles) == 5 and all((area, category, priority, district, state))
            for name, role, area_id in [
                ("ana", "Ciudadano", None), ("supervisor", "Supervisor", None),
                ("tecnico", "Personal técnico", area.id),
                ("tecnico2", "Personal técnico", area.id),
                ("admin", "Administrador", None), ("operador", "Operador", None),
            ]:
                user = Usuario(nombre=f"{prefix}-{name}",
                               email=f"{prefix.lower()}-{name}@example.invalid",
                               password="prueba-no-iniciable", rol_id=roles[role],
                               area_id=area_id, activo=True)
                db.add(user)
                db.flush()
                users[name] = user.id
                session = SesionRenovacion(usuario_id=user.id,
                                          token_hash=uuid.uuid4().hex + uuid.uuid4().hex,
                                          vence_en=ahora() + timedelta(hours=2))
                db.add(session)
                db.flush()
                sessions[name] = session.id
            report = Incidencia(codigo=prefix, ciudadano_id=users["ana"],
                                titulo="Poste de prueba", descripcion="Lectura de tarea aislada.",
                                categoria_id=category.id, prioridad_id=priority.id,
                                area_id=area.id, estado_id=state.id,
                                distrito_id=district.id, direccion=f"{prefix} Calle prueba")
            db.add(report)
            db.flush()
            incident_id = report.id
            db.add(AsignacionIncidencia(incidencia_id=report.id,
                                        tecnico_id=users["tecnico"],
                                        asignado_por=users["supervisor"],
                                        fecha_asignacion=ahora(), activa=True))
            db.commit()

        def actor(client, name):
            client.cookies.clear()
            client.cookies.set("uc_access", _access(users[name], sessions[name]))

        with TestClient(app) as client:
            assert client.get("/tecnico/tareas").status_code == 401
            actor(client, "admin")
            assert client.get("/tecnico/tareas").status_code == 403
            actor(client, "tecnico2")
            assert client.get(f"/tecnico/tareas/{incident_id}").status_code == 403
            actor(client, "tecnico")
            tasks = client.get("/tecnico/tareas")
            assert tasks.status_code == 200
            assert any(item["id"] == str(incident_id) for item in tasks.json()["data"])
            assert client.get(f"/tecnico/tareas/{incident_id}").status_code == 200
            actor(client, "supervisor")
            team = client.get("/supervision/equipo")
            assert team.status_code == 200
            assert any(item["id"] == users["tecnico"] for item in team.json())
            assert client.get(f"/supervision/incidencias/{incident_id}").status_code == 200
            actor(client, "operador")
            assert client.get(f"/operacion/incidencias/{incident_id}").status_code == 200
        print("FASE6TEST flujo PostgreSQL: lectura y roles verificados")
    finally:
        if users:
            with Session(engine) as db:
                if incident_id:
                    db.execute(delete(AsignacionIncidencia).where(
                        AsignacionIncidencia.incidencia_id == incident_id))
                    db.execute(delete(Incidencia).where(Incidencia.id == incident_id))
                db.execute(delete(SesionRenovacion).where(
                    SesionRenovacion.usuario_id.in_(list(users.values()))))
                db.execute(delete(Usuario).where(Usuario.id.in_(list(users.values()))))
                db.commit()
        motor.cache_clear()
        ajustes.cache_clear()
