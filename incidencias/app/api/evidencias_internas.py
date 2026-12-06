"""Autoriza una foto privada por sesión vigente y recurso concreto."""

import hmac
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.configuracion.ajustes import ajustes
from app.configuracion.base import sesion_bd
from app.modelos.dominio import (
    AsignacionIncidencia, EvidenciaIncidencia, Incidencia, SeguidorIncidencia,
    Usuario,
)
from app.seguridad.sesiones import rol_usuario, usuario_actual

router = APIRouter()


@router.get("/interno/evidencias/{incidencia_id}/{evidencia_id}",
            include_in_schema=False)
def autorizar_evidencia(
    incidencia_id: uuid.UUID,
    evidencia_id: uuid.UUID,
    token: str | None = Header(default=None, alias="X-Evidencias-Token"),
    usuario: Usuario = Depends(usuario_actual),
    db: Session = Depends(sesion_bd),
):
    secreto = ajustes().evidencias_token
    if not secreto or not token or not hmac.compare_digest(token, secreto):
        raise HTTPException(403, "No tienes permiso para realizar esta acción.")

    incidencia = db.get(Incidencia, incidencia_id)
    evidencia = db.get(EvidenciaIncidencia, evidencia_id)
    if incidencia is None or evidencia is None or evidencia.incidencia_id != incidencia.id:
        raise HTTPException(404, "No encontramos lo que buscas.")

    rol = rol_usuario(db, usuario)
    permitido = False
    if rol == "Ciudadano":
        permitido = incidencia.ciudadano_id == usuario.id or db.scalar(
            select(SeguidorIncidencia.id).where(
                SeguidorIncidencia.incidencia_id == incidencia.id,
                SeguidorIncidencia.ciudadano_id == usuario.id,
            )
        ) is not None
    elif rol in {"Operador", "Supervisor"}:
        permitido = True
    elif rol == "Personal técnico":
        permitido = db.scalar(select(AsignacionIncidencia.id).where(
            AsignacionIncidencia.incidencia_id == incidencia.id,
            AsignacionIncidencia.tecnico_id == usuario.id,
            AsignacionIncidencia.activa.is_(True),
        )) is not None
    if not permitido:
        raise HTTPException(403, "No tienes permiso para ver esta evidencia.")
    return {"clave": evidencia.ruta_archivo}
