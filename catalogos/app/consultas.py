"""Consultas de solo lectura con el mismo orden y filtros del monolito."""

from sqlalchemy import Engine, select, text

from . import modelos


def _filas(conexion, tabla, columnas, condicion=None, orden=None) -> list[dict]:
    consulta = select(*(tabla.c[nombre] for nombre in columnas))
    if condicion is not None:
        consulta = consulta.where(condicion)
    if orden is not None:
        consulta = consulta.order_by(orden)
    return [dict(fila._mapping) for fila in conexion.execute(consulta)]


def obtener_catalogos(motor: Engine) -> dict:
    with motor.connect() as conexion:
        if motor.dialect.name == "postgresql":
            conexion.execute(text("SET TRANSACTION READ ONLY"))
        return {
            "distritos": _filas(
                conexion, modelos.distritos, ("id", "nombre"),
                modelos.distritos.c.activo.is_(True),
                modelos.distritos.c.nombre,
            ),
            "categorias": _filas(
                conexion, modelos.categorias, ("id", "nombre"),
                modelos.categorias.c.activo.is_(True),
                modelos.categorias.c.nombre,
            ),
            "prioridades": _filas(
                conexion, modelos.prioridades, ("id", "nombre", "nivel"),
                orden=modelos.prioridades.c.nivel,
            ),
            "areas": _filas(
                conexion, modelos.areas, ("id", "nombre"),
                modelos.areas.c.activo.is_(True),
                modelos.areas.c.nombre,
            ),
            "estados": _filas(
                conexion, modelos.estados, ("id", "nombre"),
                orden=modelos.estados.c.id,
            ),
            "roles": _filas(
                conexion, modelos.roles, ("id", "nombre"),
                orden=modelos.roles.c.id,
            ),
        }
