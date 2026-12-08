"""Exportación de incidencias en CSV, condicionada a la función «exportar_incidencias» del plan."""

import csv
import io

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.configuracion.base import sesion_bd
from app.modelos.dominio import (
    Area, Categoria, Distrito, EstadoIncidencia, Incidencia, Prioridad,
)
from app.seguridad.sesiones import exigir_rol
from app.servicios import planes

router = APIRouter(prefix="/administracion",
                   dependencies=[Depends(exigir_rol("Administrador", "Supervisor"))])
LIMITE_EXPORTACION = 5000
COLUMNAS = ["codigo", "titulo", "estado", "categoria", "prioridad", "area", "distrito",
            "direccion", "fecha", "fecha_limite"]


def _celda(valor) -> str:
    """Texto seguro para una hoja de cálculo: evita que una celda se interprete como fórmula."""
    if valor is None:
        return ""
    texto = valor.isoformat() if hasattr(valor, "isoformat") else str(valor)
    return "'" + texto if texto[:1] in ("=", "+", "-", "@", "\t", "\r") else texto


@router.get("/incidencias/exportar")
def exportar(estado: str | None = Query(default=None, max_length=50),
             db: Session = Depends(sesion_bd)):
    planes.exigir_funcion("exportar_incidencias")
    consulta = (select(Incidencia.codigo, Incidencia.titulo, EstadoIncidencia.nombre,
                       Categoria.nombre, Prioridad.nombre, Area.nombre, Distrito.nombre,
                       Incidencia.direccion, Incidencia.created_at, Incidencia.fecha_limite)
                .join(EstadoIncidencia, EstadoIncidencia.id == Incidencia.estado_id)
                .join(Categoria, Categoria.id == Incidencia.categoria_id)
                .join(Prioridad, Prioridad.id == Incidencia.prioridad_id)
                .join(Area, Area.id == Incidencia.area_id)
                .join(Distrito, Distrito.id == Incidencia.distrito_id))
    if estado:
        consulta = consulta.where(EstadoIncidencia.nombre == estado)
    filas = db.execute(consulta.order_by(Incidencia.created_at.desc())
                       .limit(LIMITE_EXPORTACION)).all()
    if estado and not filas and db.scalar(
            select(EstadoIncidencia.id).where(EstadoIncidencia.nombre == estado)) is None:
        raise HTTPException(422, "Estado no válido.")
    salida = io.StringIO()
    escritor = csv.writer(salida)
    escritor.writerow(COLUMNAS)
    for fila in filas:
        escritor.writerow([_celda(valor) for valor in fila])
    return Response(
        content="\ufeff" + salida.getvalue(), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="incidencias.csv"'})
