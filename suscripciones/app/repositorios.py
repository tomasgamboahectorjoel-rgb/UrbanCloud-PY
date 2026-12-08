"""Lectura y cambios del plan de la instalación y del uso mensual."""

import uuid

from fastapi import HTTPException
from sqlalchemy import Engine, select, update
from sqlalchemy.dialects.postgresql import insert as insert_pg
from sqlalchemy.dialects.sqlite import insert as insert_sqlite

from .modelos import ahora, historial_planes, periodo_actual, planes, suscripcion, uso_mensual


def _plan(fila) -> dict:
    return {
        "codigo": fila["codigo"], "nombre": fila["nombre"],
        "descripcion": fila["descripcion"],
        "precio_mensual": float(fila["precio_mensual"]),
        "moneda": fila["moneda"], "nivel_ia": fila["nivel_ia"],
        "limites": fila["limites"], "funciones": fila["funciones"],
        "orden": fila["orden"],
    }


def listar_planes(motor: Engine) -> list[dict]:
    with motor.connect() as conexion:
        filas = conexion.execute(
            select(planes).where(planes.c.activo.is_(True)).order_by(planes.c.orden)
        ).mappings().all()
    return [_plan(fila) for fila in filas]


def _reportes_del_mes(conexion, periodo: str) -> int:
    return conexion.scalar(
        select(uso_mensual.c.reportes).where(uso_mensual.c.periodo == periodo)
    ) or 0


def suscripcion_actual(motor: Engine) -> dict:
    """Plan vigente, distritos habilitados y uso del mes."""
    periodo = periodo_actual()
    with motor.connect() as conexion:
        fila = conexion.execute(
            select(planes, suscripcion.c.distritos_habilitados, suscripcion.c.updated_at)
            .join(suscripcion, suscripcion.c.plan_id == planes.c.id)
            .where(suscripcion.c.id == 1)
        ).mappings().first()
        if fila is None:
            raise HTTPException(503, "El servicio de planes no está configurado.")
        reportes = _reportes_del_mes(conexion, periodo)
    actualizado = fila["updated_at"]
    return {
        "plan": _plan(fila),
        "distritos_habilitados": fila["distritos_habilitados"],
        "uso": {"periodo": periodo, "reportes": reportes},
        "actualizado_en": actualizado.isoformat() if actualizado else None,
    }


def cambiar_plan(motor: Engine, usuario_id: int, codigo: str, distritos: list[int]) -> tuple[dict, dict]:
    """Aplica el plan elegido (el pago es simulado) y devuelve el estado anterior y el nuevo."""
    unicos = sorted(set(distritos))
    if not unicos or any(d < 1 for d in unicos):
        raise HTTPException(422, "Elige al menos un distrito válido.")
    anterior = suscripcion_actual(motor)
    with motor.begin() as conexion:
        nuevo = conexion.execute(
            select(planes).where(planes.c.codigo == codigo, planes.c.activo.is_(True))
        ).mappings().first()
        if nuevo is None:
            raise HTTPException(404, "No encontramos lo que buscas.")
        maximo = nuevo["limites"].get("distritos")
        if maximo is not None and len(unicos) > maximo:
            raise HTTPException(
                422, f"El plan {nuevo['nombre']} permite hasta {maximo} distrito(s).")
        instante = ahora()
        conexion.execute(
            update(suscripcion).where(suscripcion.c.id == 1).values(
                plan_id=nuevo["id"], distritos_habilitados=unicos,
                actualizado_por=usuario_id, updated_at=instante)
        )
        previo = conexion.execute(
            select(planes.c.id).where(planes.c.codigo == anterior["plan"]["codigo"])
        ).scalar()
        conexion.execute(historial_planes.insert().values(
            id=uuid.uuid4(), plan_anterior_id=previo, plan_nuevo_id=nuevo["id"],
            distritos_anteriores=anterior["distritos_habilitados"],
            distritos_nuevos=unicos, usuario_id=usuario_id, created_at=instante))
    return anterior, suscripcion_actual(motor)


def registrar_uso(motor: Engine, cantidad: int) -> int:
    """Suma envíos al mes en curso de forma atómica y devuelve el total."""
    periodo = periodo_actual()
    insertar = insert_pg if motor.dialect.name == "postgresql" else insert_sqlite
    instante = ahora()
    with motor.begin() as conexion:
        sentencia = insertar(uso_mensual).values(
            periodo=periodo, reportes=cantidad, updated_at=instante)
        conexion.execute(sentencia.on_conflict_do_update(
            index_elements=[uso_mensual.c.periodo],
            set_={"reportes": uso_mensual.c.reportes + cantidad, "updated_at": instante}))
        return _reportes_del_mes(conexion, periodo)
