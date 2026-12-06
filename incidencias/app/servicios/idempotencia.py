"""Reintentos con respuesta estable dentro del commit de alta de incidencia."""

import hashlib
import json

from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.modelos.dominio import IdempotenciaIncidencia


def preparar(db: Session, actor_id: int, operacion: str, clave: str | None,
             datos: dict, foto: bytes) -> tuple[str | None, IdempotenciaIncidencia | None]:
    if clave is None:
        return None, None
    if not 8 <= len(clave) <= 128 or any(ord(c) < 33 or ord(c) > 126 for c in clave):
        raise HTTPException(422, "La clave de idempotencia no es válida.")
    carga = json.dumps(datos, sort_keys=True, ensure_ascii=False, default=str).encode()
    huella = hashlib.sha256(carga + b"\x00" + foto).hexdigest()
    if db.bind.dialect.name == "postgresql":
        base = f"{actor_id}:{operacion}:{clave}".encode()
        lock = int.from_bytes(hashlib.sha256(base).digest()[:8], "big", signed=True)
        db.execute(text("SELECT pg_advisory_xact_lock(:lock)"), {"lock": lock})
    previo = db.scalar(select(IdempotenciaIncidencia).where(
        IdempotenciaIncidencia.actor_id == actor_id,
        IdempotenciaIncidencia.operacion == operacion,
        IdempotenciaIncidencia.clave == clave,
    ))
    if previo is not None and previo.huella != huella:
        raise HTTPException(409, "La clave ya se usó con otros datos.")
    return huella, previo


def registrar(db: Session, actor_id: int, operacion: str, clave: str | None,
              huella: str | None, respuesta: dict, estado_http: int) -> None:
    if clave is not None and huella is not None:
        db.add(IdempotenciaIncidencia(
            actor_id=actor_id, operacion=operacion, clave=clave,
            huella=huella, respuesta=respuesta, estado_http=estado_http,
        ))
