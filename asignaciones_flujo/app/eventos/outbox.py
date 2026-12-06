"""Convierte inserciones existentes en eventos de la misma transacción."""

import uuid

from sqlalchemy import event
from sqlalchemy.orm import Session

from app.configuracion.ajustes import ajustes
from app.modelos.dominio import Auditoria, EventoOutbox, Notificacion


@event.listens_for(Session, "before_flush")
def capturar_eventos(sesion: Session, _contexto, _instancias) -> None:
    if not ajustes().eventos_asincronos:
        return
    for objeto in list(sesion.new):
        if isinstance(objeto, Notificacion):
            carga = {
                "id": str(objeto.id or uuid.uuid4()),
                "usuario_id": objeto.usuario_id,
                "incidencia_id": str(objeto.incidencia_id) if objeto.incidencia_id else None,
                "titulo": objeto.titulo,
                "mensaje": objeto.mensaje,
            }
            destino, tipo = "notificaciones", "notificacion.creada"
            agregado_id = carga["incidencia_id"]
        elif isinstance(objeto, Auditoria):
            carga = {
                "usuario_id": objeto.usuario_id,
                "incidencia_id": str(objeto.incidencia_id) if objeto.incidencia_id else None,
                "accion": objeto.accion,
                "entidad": objeto.entidad,
                "entidad_id": objeto.entidad_id,
                "valores_anteriores": objeto.valores_anteriores,
                "valores_nuevos": objeto.valores_nuevos,
            }
            destino, tipo = "auditoria", "auditoria.registrada"
            agregado_id = carga["incidencia_id"] or carga["entidad_id"]
        else:
            continue
        sesion.expunge(objeto)
        sesion.add(EventoOutbox(
            destino=destino, tipo=tipo, version=1,
            agregado_id=agregado_id, carga=carga,
        ))
