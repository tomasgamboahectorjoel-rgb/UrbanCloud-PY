"""Consultas administrativas y registro transaccional de acciones."""

import csv
import io
import json
import math
import uuid

from sqlalchemy import Engine, func, select

from .modelos import ahora, auditorias, incidencias, procesados, usuarios


def listar(motor: Engine, pagina: int) -> dict:
    with motor.connect() as conexion:
        total = conexion.scalar(
            select(func.count()).select_from(auditorias)
        ) or 0
        filas = conexion.execute(
            select(
                auditorias.c.id, auditorias.c.created_at, auditorias.c.accion,
                auditorias.c.valores_nuevos, usuarios.c.nombre,
                incidencias.c.codigo,
            )
            .select_from(auditorias.outerjoin(
                usuarios, usuarios.c.id == auditorias.c.usuario_id,
            ).outerjoin(
                incidencias, incidencias.c.id == auditorias.c.incidencia_id,
            ))
            .order_by(auditorias.c.id.desc())
            .limit(20).offset((pagina - 1) * 20)
        ).mappings()
        datos = [{
            "id": fila["id"],
            "fecha": fila["created_at"].isoformat() if fila["created_at"] else None,
            "accion": fila["accion"],
            "responsable": fila["nombre"],
            "incidencia": fila["codigo"],
            "detalle": fila["valores_nuevos"],
        } for fila in filas]
    return {
        "data": datos, "current_page": pagina,
        "last_page": max(1, math.ceil(total / 20)), "per_page": 20,
        "total": total,
        "from": (pagina - 1) * 20 + 1 if total else None,
        "to": min(pagina * 20, total) if total else None,
    }


LIMITE_EXPORTACION = 5000


def _celda(valor) -> str:
    """Texto seguro para una hoja de cálculo: evita que una celda se interprete como fórmula."""
    texto = "" if valor is None else str(valor)
    return "'" + texto if texto[:1] in ("=", "+", "-", "@", "\t", "\r") else texto


def exportar_csv(motor: Engine) -> str:
    """Los últimos registros de auditoría (hasta LIMITE_EXPORTACION) en formato CSV."""
    with motor.connect() as conexion:
        filas = conexion.execute(
            select(auditorias.c.id, auditorias.c.created_at, auditorias.c.accion,
                   auditorias.c.valores_nuevos, usuarios.c.nombre, incidencias.c.codigo)
            .select_from(auditorias.outerjoin(
                usuarios, usuarios.c.id == auditorias.c.usuario_id,
            ).outerjoin(
                incidencias, incidencias.c.id == auditorias.c.incidencia_id,
            ))
            .order_by(auditorias.c.id.desc()).limit(LIMITE_EXPORTACION)
        ).mappings().all()
    salida = io.StringIO()
    escritor = csv.writer(salida)
    escritor.writerow(["id", "fecha", "accion", "responsable", "incidencia", "detalle"])
    for fila in filas:
        escritor.writerow([
            fila["id"], fila["created_at"].isoformat() if fila["created_at"] else "",
            _celda(fila["accion"]), _celda(fila["nombre"]), _celda(fila["codigo"]),
            _celda(json.dumps(fila["valores_nuevos"], ensure_ascii=False)
                   if fila["valores_nuevos"] is not None else ""),
        ])
    return salida.getvalue()


def recibir(motor: Engine, id_evento: uuid.UUID, carga: dict) -> bool:
    with motor.begin() as conexion:
        if conexion.scalar(
            select(procesados.c.id_evento).where(procesados.c.id_evento == id_evento)
        ):
            return False
        instante = ahora()
        conexion.execute(auditorias.insert().values(
            usuario_id=carga["usuario_id"],
            incidencia_id=uuid.UUID(carga["incidencia_id"]) if carga["incidencia_id"] else None,
            accion=carga["accion"],
            entidad=carga["entidad"],
            entidad_id=carga["entidad_id"],
            valores_anteriores=carga["valores_anteriores"],
            valores_nuevos=carga["valores_nuevos"],
            created_at=instante,
        ))
        conexion.execute(procesados.insert().values(
            id_evento=id_evento, destino="auditoria", procesado_en=instante,
        ))
    return True
