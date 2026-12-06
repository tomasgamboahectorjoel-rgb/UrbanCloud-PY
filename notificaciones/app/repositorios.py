"""Lectura y marcas acotadas al usuario autenticado."""

import math
import uuid

from fastapi import HTTPException
from sqlalchemy import Engine, func, select, update

from .modelos import ahora, notificaciones, procesados


def listar(motor: Engine, usuario_id: int, pagina: int) -> dict:
    with motor.connect() as conexion:
        base = select(notificaciones).where(notificaciones.c.usuario_id == usuario_id)
        total = conexion.scalar(select(func.count()).select_from(base.subquery())) or 0
        no_leidas = conexion.scalar(
            select(func.count()).select_from(notificaciones).where(
                notificaciones.c.usuario_id == usuario_id,
                notificaciones.c.leida_en.is_(None),
            )
        ) or 0
        filas = conexion.execute(
            base.order_by(notificaciones.c.created_at.desc())
            .limit(20).offset((pagina - 1) * 20)
        ).mappings()
        datos = [{
            "id": str(fila["id"]),
            "usuario_id": fila["usuario_id"],
            "incidencia_id": str(fila["incidencia_id"]) if fila["incidencia_id"] else None,
            "titulo": fila["titulo"],
            "mensaje": fila["mensaje"],
            "leida_en": fila["leida_en"].isoformat() if fila["leida_en"] else None,
            "created_at": fila["created_at"].isoformat() if fila["created_at"] else None,
        } for fila in filas]
    return {
        "no_leidas": no_leidas,
        "notificaciones": {
            "data": datos, "current_page": pagina,
            "last_page": max(1, math.ceil(total / 20)), "per_page": 20,
            "total": total,
            "from": (pagina - 1) * 20 + 1 if total else None,
            "to": min(pagina * 20, total) if total else None,
        },
    }


def marcar_todas(motor: Engine, usuario_id: int) -> dict:
    with motor.begin() as conexion:
        conexion.execute(
            update(notificaciones).where(
                notificaciones.c.usuario_id == usuario_id,
                notificaciones.c.leida_en.is_(None),
            ).values(leida_en=ahora())
        )
    return {"mensaje": "Notificaciones leídas."}


def marcar_una(motor: Engine, usuario_id: int, identificador: uuid.UUID) -> dict:
    with motor.begin() as conexion:
        fila = conexion.execute(
            select(notificaciones.c.usuario_id, notificaciones.c.leida_en)
            .where(notificaciones.c.id == identificador)
        ).first()
        if fila is None:
            raise HTTPException(404, "No encontramos lo que buscas.")
        if fila.usuario_id != usuario_id:
            raise HTTPException(403, "No tienes permiso para esta notificación.")
        if fila.leida_en is None:
            conexion.execute(
                update(notificaciones).where(notificaciones.c.id == identificador)
                .values(leida_en=ahora())
            )
    return {"mensaje": "Notificación leída."}


def recibir(motor: Engine, id_evento: uuid.UUID, carga: dict) -> bool:
    """Devuelve False si este evento ya fue aplicado."""
    with motor.begin() as conexion:
        if conexion.scalar(
            select(procesados.c.id_evento).where(procesados.c.id_evento == id_evento)
        ):
            return False
        instante = ahora()
        conexion.execute(notificaciones.insert().values(
            id=uuid.UUID(carga["id"]),
            usuario_id=carga["usuario_id"],
            incidencia_id=uuid.UUID(carga["incidencia_id"]) if carga["incidencia_id"] else None,
            titulo=carga["titulo"],
            mensaje=carga["mensaje"],
            created_at=instante,
            updated_at=instante,
        ))
        conexion.execute(procesados.insert().values(
            id_evento=id_evento, destino="notificaciones", procesado_en=instante,
        ))
    return True
