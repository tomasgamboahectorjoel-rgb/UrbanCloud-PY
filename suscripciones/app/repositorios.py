"""Lectura y cambios del plan de la instalación, sus pagos y el uso mensual."""

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import Engine, select, update
from sqlalchemy.dialects.postgresql import insert as insert_pg
from sqlalchemy.dialects.sqlite import insert as insert_sqlite

from .modelos import (
    ahora, historial_planes, pagos, periodo_actual, planes, suscripcion, uso_mensual,
)

DIAS = {"mensual": 30, "anual": 365}
# Estados de Mercado Pago que cierran un intento; cualquier otro sigue pendiente.
ESTADOS_PASARELA = {"approved": "APROBADO", "rejected": "RECHAZADO", "cancelled": "RECHAZADO"}


def _utc(instante: datetime | None) -> datetime | None:
    """SQLite devuelve fechas sin zona; todas se guardan en UTC."""
    if instante is None or instante.tzinfo is not None:
        return instante
    return instante.replace(tzinfo=timezone.utc)


def _iso(instante: datetime | None) -> str | None:
    return _utc(instante).isoformat() if instante else None


def _plan(fila) -> dict:
    return {
        "codigo": fila["codigo"], "nombre": fila["nombre"],
        "descripcion": fila["descripcion"],
        "precio_mensual": float(fila["precio_mensual"]),
        "precio_anual": float(fila["precio_anual"] or 0),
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
    """Plan vigente y uso del mes. Un plan pagado y vencido responde como el plan gratuito."""
    periodo = periodo_actual()
    with motor.connect() as conexion:
        fila = conexion.execute(
            select(planes, suscripcion.c.updated_at, suscripcion.c.periodo,
                   suscripcion.c.vence_el)
            .join(suscripcion, suscripcion.c.plan_id == planes.c.id)
            .where(suscripcion.c.id == 1)
        ).mappings().first()
        if fila is None:
            raise HTTPException(503, "El servicio de planes no está configurado.")
        reportes = _reportes_del_mes(conexion, periodo)
        vence = _utc(fila["vence_el"])
        vigente, vencido, periodo_pago = fila, None, fila["periodo"]
        if vence is not None and vence <= ahora():
            gratuito = conexion.execute(
                select(planes).where(planes.c.precio_mensual == 0, planes.c.activo.is_(True))
                .order_by(planes.c.orden).limit(1)
            ).mappings().first()
            if gratuito is not None:
                vigente, vencido, periodo_pago = gratuito, fila["nombre"], None
    actualizado = fila["updated_at"]
    return {
        "plan": _plan(vigente),
        "uso": {"periodo": periodo, "reportes": reportes},
        "actualizado_en": actualizado.isoformat() if actualizado else None,
        "periodo": periodo_pago,
        "vence_en": _iso(vence),
        "plan_vencido": vencido,
    }


def cambiar_plan(motor: Engine, usuario_id: int, codigo: str,
                 exigir_gratuito: bool = False) -> tuple[dict, dict]:
    """Aplica un plan sin cobro y devuelve el estado anterior y el nuevo."""
    anterior = suscripcion_actual(motor)
    with motor.begin() as conexion:
        nuevo = conexion.execute(
            select(planes).where(planes.c.codigo == codigo, planes.c.activo.is_(True))
        ).mappings().first()
        if nuevo is None:
            raise HTTPException(404, "No encontramos lo que buscas.")
        if exigir_gratuito and nuevo["precio_mensual"] > 0:
            raise HTTPException(409, "Este plan requiere pago.")
        instante = ahora()
        conexion.execute(
            update(suscripcion).where(suscripcion.c.id == 1).values(
                plan_id=nuevo["id"], actualizado_por=usuario_id, updated_at=instante,
                periodo=None, vence_el=None)
        )
        previo = conexion.execute(
            select(planes.c.id).where(planes.c.codigo == anterior["plan"]["codigo"])
        ).scalar()
        conexion.execute(historial_planes.insert().values(
            id=uuid.uuid4(), plan_anterior_id=previo, plan_nuevo_id=nuevo["id"],
            usuario_id=usuario_id, created_at=instante))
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


def cotizar(motor: Engine, codigo: str, periodo: str) -> dict:
    """Plan, monto y moneda de un pago. El monto sale de la base, nunca del navegador."""
    actual = suscripcion_actual(motor)
    with motor.connect() as conexion:
        plan = conexion.execute(
            select(planes).where(planes.c.codigo == codigo, planes.c.activo.is_(True))
        ).mappings().first()
    if plan is None:
        raise HTTPException(404, "No encontramos lo que buscas.")
    monto = float(plan["precio_anual" if periodo == "anual" else "precio_mensual"] or 0)
    if monto <= 0:
        raise HTTPException(422, "Ese plan no admite ese tipo de pago.")
    if actual["plan"]["codigo"] == codigo and actual["vence_en"] is None:
        raise HTTPException(409, "Tu plan actual no tiene vencimiento: no necesita pago.")
    return {"plan_id": plan["id"], "nombre": plan["nombre"], "periodo": periodo,
            "monto": monto, "moneda": plan["moneda"].strip()}


def guardar_pago(motor: Engine, pago_id: uuid.UUID, usuario_id: int, cotizacion: dict,
                 preferencia_id: str) -> None:
    instante = ahora()
    with motor.begin() as conexion:
        conexion.execute(pagos.insert().values(
            id=pago_id, plan_id=cotizacion["plan_id"], periodo=cotizacion["periodo"],
            usuario_id=usuario_id, monto=cotizacion["monto"], moneda=cotizacion["moneda"],
            estado="PENDIENTE", preferencia_id=preferencia_id,
            created_at=instante, updated_at=instante))


# Marca en «detalle» de un enlace que se cerró porque se generó otro.
ANULADO = "anulado"


def _enlace_abierto(fila, minutos_enlace: int) -> bool:
    return (fila["detalle"] != ANULADO
            and _utc(fila["created_at"]) + timedelta(minutes=minutos_enlace) > ahora())


def _pago(fila, minutos_enlace: int) -> dict:
    # Sin ningún pago informado: o el comprador no llegó a pagar o aún no se le ha preguntado.
    sin_intento = fila["estado"] == "PENDIENTE" and not fila["pago_externo_id"]
    return {
        "sin_intento": sin_intento,
        "enlace_vencido": sin_intento and not _enlace_abierto(fila, minutos_enlace),
        "id": str(fila["id"]), "plan": fila["codigo"], "nombre": fila["nombre"],
        "periodo": fila["periodo"], "monto": float(fila["monto"]),
        "moneda": fila["moneda"].strip(), "estado": fila["estado"],
        "fecha": _iso(fila["created_at"]), "vence_en": _iso(fila["vence_el"]),
        "operacion": fila["pago_externo_id"] if fila["estado"] == "APROBADO" else None,
        "medio": fila["medio"] if fila["estado"] == "APROBADO" else None,
    }


def _consulta_pagos():
    return select(pagos, planes.c.codigo, planes.c.nombre).join(
        planes, planes.c.id == pagos.c.plan_id)


def listar_pagos(motor: Engine, minutos_enlace: int, limite: int = 20) -> list[dict]:
    with motor.connect() as conexion:
        filas = conexion.execute(
            _consulta_pagos().order_by(pagos.c.created_at.desc()).limit(limite)
        ).mappings().all()
    return [_pago(fila, minutos_enlace) for fila in filas]


def enlaces_abiertos(motor: Engine, minutos_enlace: int) -> list[tuple[uuid.UUID, str]]:
    """Cobros que todavía se podrían pagar: (identificador propio, orden de la pasarela)."""
    with motor.connect() as conexion:
        filas = conexion.execute(
            select(pagos).where(pagos.c.estado != "APROBADO")
            .order_by(pagos.c.created_at.desc()).limit(5)
        ).mappings().all()
    return [(fila["id"], fila["preferencia_id"]) for fila in filas
            if fila["preferencia_id"] and _enlace_abierto(fila, minutos_enlace)]


def marcar_anulado(motor: Engine, pago_id: uuid.UUID) -> None:
    with motor.begin() as conexion:
        conexion.execute(update(pagos).where(
            pagos.c.id == pago_id, pagos.c.estado != "APROBADO"
        ).values(detalle=ANULADO, updated_at=ahora()))


def orden_de(motor: Engine, pago_id: uuid.UUID) -> str:
    """Identificador que la pasarela dio al cobro (columna «preferencia_id»)."""
    with motor.connect() as conexion:
        return conexion.scalar(
            select(pagos.c.preferencia_id).where(pagos.c.id == pago_id)) or ""


def buscar_pago(motor: Engine, pago_id: uuid.UUID, minutos_enlace: int) -> dict | None:
    """Un cobro por su referencia. Si se pagó dos veces, el que deja el plan más lejos."""
    with motor.connect() as conexion:
        fila = conexion.execute(
            _consulta_pagos().where(pagos.c.id == pago_id)).mappings().first()
        if fila and fila["estado"] == "APROBADO":
            fila = conexion.execute(_consulta_pagos().where(
                pagos.c.preferencia_id == fila["preferencia_id"], pagos.c.estado == "APROBADO")
                .order_by(pagos.c.vence_el.desc()).limit(1)).mappings().first()
    return _pago(fila, minutos_enlace) if fila else None


def _coincide(pago, datos: dict) -> bool:
    try:
        monto = float(datos.get("transaction_amount"))
    except (TypeError, ValueError):
        return False
    return (str(datos.get("external_reference")) == str(pago["id"])
            and datos.get("currency_id") == pago["moneda"].strip()
            and abs(monto - float(pago["monto"])) < 0.005)


def _registrar_repetido(conexion, pago, externo: str) -> uuid.UUID | None:
    """Otro pago aprobado sobre un cobro ya cobrado: también es dinero recibido.

    Devuelve el registro nuevo, o None si ese pago ya estaba anotado.
    """
    anotado = conexion.scalar(select(pagos.c.id).where(pagos.c.pago_externo_id == externo))
    if anotado is not None:
        return None
    nuevo_id, instante = uuid.uuid4(), ahora()
    conexion.execute(pagos.insert().values(
        id=nuevo_id, plan_id=pago["plan_id"], periodo=pago["periodo"],
        usuario_id=pago["usuario_id"], monto=pago["monto"], moneda=pago["moneda"],
        estado="PENDIENTE", preferencia_id=pago["preferencia_id"],
        created_at=instante, updated_at=instante))
    return nuevo_id


def confirmar_pago(motor: Engine, pago_id: uuid.UUID, datos: dict) -> dict | None:
    """Aplica lo que la pasarela dice de un pago. Devuelve el cambio de plan si lo activó.

    Las filas se bloquean: el aviso de la pasarela y la verificación desde la pantalla
    pueden llegar a la vez y el plan solo debe activarse una vez.
    """
    estado = ESTADOS_PASARELA.get(datos.get("status"), "PENDIENTE")
    with motor.begin() as conexion:
        pago = conexion.execute(
            select(pagos).where(pagos.c.id == pago_id).with_for_update()
        ).mappings().first()
        if pago is None or not _coincide(pago, datos):
            return None
        externo = str(datos.get("id") or "")
        destino = pago_id
        if pago["estado"] == "APROBADO":
            # La fila original está bloqueada: dos avisos del segundo pago no lo anotan dos veces.
            if estado != "APROBADO" or not externo or externo == pago["pago_externo_id"]:
                return None
            destino = _registrar_repetido(conexion, pago, externo)
            if destino is None:
                return None
        instante = ahora()
        cambios = {"estado": estado, "updated_at": instante,
                   "pago_externo_id": externo or None,
                   "detalle": str(datos.get("status_detail") or "")[:80] or None,
                   "medio": str(datos.get("medio") or "")[:60] or None}
        activacion = None
        if estado == "APROBADO":
            actual = conexion.execute(
                select(suscripcion).where(suscripcion.c.id == 1).with_for_update()
            ).mappings().one()
            desde = instante
            vence_actual = _utc(actual["vence_el"])
            if actual["plan_id"] == pago["plan_id"] and vence_actual and vence_actual > instante:
                desde = vence_actual  # renovación: no se pierden los días que quedan
            vence = desde + timedelta(days=DIAS[pago["periodo"]])
            conexion.execute(update(suscripcion).where(suscripcion.c.id == 1).values(
                plan_id=pago["plan_id"], periodo=pago["periodo"], vence_el=vence,
                actualizado_por=pago["usuario_id"], updated_at=instante))
            if actual["plan_id"] != pago["plan_id"]:
                conexion.execute(historial_planes.insert().values(
                    id=uuid.uuid4(), plan_anterior_id=actual["plan_id"],
                    plan_nuevo_id=pago["plan_id"], usuario_id=pago["usuario_id"],
                    created_at=instante))
            codigos = dict(conexion.execute(select(planes.c.id, planes.c.codigo)).all())
            cambios["vence_el"] = vence
            activacion = {
                "usuario_id": pago["usuario_id"],
                "anterior": {"plan": codigos[actual["plan_id"]]},
                "nuevo": {"plan": codigos[pago["plan_id"]], "periodo": pago["periodo"],
                          "monto": float(pago["monto"]), "moneda": pago["moneda"].strip(),
                          "vence_el": vence.isoformat()},
            }
        conexion.execute(update(pagos).where(pagos.c.id == destino).values(**cambios))
    return activacion
