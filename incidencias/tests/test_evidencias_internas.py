"""La autorización privada depende del recurso y de la sesión real."""

import uuid

from sqlalchemy import select

from app.configuracion.ajustes import ajustes
from app.modelos.dominio import EvidenciaIncidencia
from test_servicio import actor, crear, entorno, ia_valida


def test_permiso_por_recurso_y_token(entorno, monkeypatch):
    cliente, fabrica, usuarios, sesiones, _ = entorno
    monkeypatch.setattr("app.servicios.incidencias.analizar", ia_valida)
    monkeypatch.setenv("EVIDENCIAS_TOKEN", "token-servicio-privado")
    ajustes.cache_clear()
    cabeceras = actor(cliente, "ana", usuarios, sesiones)
    creada = crear(cliente, cabeceras)
    assert creada.status_code == 201
    incidencia_id = creada.json()["id"]
    with fabrica() as db:
        foto = db.scalar(select(EvidenciaIncidencia).where(
            EvidenciaIncidencia.incidencia_id == uuid.UUID(incidencia_id)
        ))
        assert foto is not None
        evidencia_id = foto.id
    ruta = f"/interno/evidencias/{incidencia_id}/{evidencia_id}"
    token = {"X-Evidencias-Token": "token-servicio-privado"}

    assert cliente.get(ruta).status_code == 403
    assert cliente.get(ruta, headers=token).status_code == 200

    actor(cliente, "beto", usuarios, sesiones)
    assert cliente.get(ruta, headers=token).status_code == 403
    actor(cliente, "admin", usuarios, sesiones)
    assert cliente.get(ruta, headers=token).status_code == 403
    actor(cliente, "tecnico", usuarios, sesiones)
    assert cliente.get(ruta, headers=token).status_code == 403
    actor(cliente, "operador", usuarios, sesiones)
    assert cliente.get(ruta, headers=token).status_code == 200
    assert cliente.get(
        f"/interno/evidencias/{incidencia_id}/{uuid.uuid4()}", headers=token,
    ).status_code == 404

    cliente.cookies.clear()
    assert cliente.get(ruta, headers=token).status_code == 401
