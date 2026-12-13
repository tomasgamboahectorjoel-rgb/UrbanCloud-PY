"""Mapeo de las tablas del esquema uc_suscripciones."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import (
    JSON, BigInteger, Boolean, CheckConstraint, Column, DateTime, ForeignKey, Integer,
    MetaData, Numeric, SmallInteger, String, Table, Text, Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB

metadatos = MetaData()
entero = BigInteger().with_variant(Integer, "sqlite")
pequeno = SmallInteger().with_variant(Integer, "sqlite")
datos_json = JSON().with_variant(JSONB, "postgresql")
ESQUEMA = "uc_suscripciones"

planes = Table(
    "planes", metadatos,
    Column("id", pequeno, primary_key=True, autoincrement=False),
    Column("codigo", String(30), nullable=False, unique=True),
    Column("nombre", String(60), nullable=False),
    Column("descripcion", Text, nullable=False, default=""),
    Column("precio_mensual", Numeric(10, 2, asdecimal=False), nullable=False),
    Column("precio_anual", Numeric(10, 2, asdecimal=False), nullable=False, default=0),
    Column("moneda", String(3), nullable=False, default="PEN"),
    Column("nivel_ia", String(20), nullable=False),
    Column("limites", datos_json, nullable=False),
    Column("funciones", datos_json, nullable=False),
    Column("orden", pequeno, nullable=False),
    Column("activo", Boolean, nullable=False, default=True),
    Column("created_at", DateTime(timezone=True)),
    Column("updated_at", DateTime(timezone=True)),
    schema=ESQUEMA,
)
suscripcion = Table(
    "suscripcion", metadatos,
    Column("id", pequeno, primary_key=True, autoincrement=False),
    Column("plan_id", pequeno, ForeignKey(f"{ESQUEMA}.planes.id"), nullable=False),
    Column("actualizado_por", entero),
    Column("periodo", String(10)),
    Column("vence_el", DateTime(timezone=True)),
    Column("updated_at", DateTime(timezone=True)),
    CheckConstraint("id = 1", name="suscripcion_unica"),
    schema=ESQUEMA,
)
historial_planes = Table(
    "historial_planes", metadatos,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("plan_anterior_id", pequeno),
    Column("plan_nuevo_id", pequeno, nullable=False),
    Column("usuario_id", entero, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    schema=ESQUEMA,
)
pagos = Table(
    "pagos", metadatos,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("plan_id", pequeno, ForeignKey(f"{ESQUEMA}.planes.id"), nullable=False),
    Column("periodo", String(10), nullable=False),
    Column("usuario_id", entero, nullable=False),
    Column("monto", Numeric(10, 2, asdecimal=False), nullable=False),
    Column("moneda", String(3), nullable=False),
    Column("estado", String(12), nullable=False, default="PENDIENTE"),
    Column("preferencia_id", String(120)),
    Column("pago_externo_id", String(40), unique=True),
    Column("detalle", String(80)),
    Column("medio", String(60)),
    Column("vence_el", DateTime(timezone=True)),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    schema=ESQUEMA,
)
uso_mensual = Table(
    "uso_mensual", metadatos,
    Column("periodo", String(7), primary_key=True),
    Column("reportes", Integer, nullable=False, default=0),
    Column("updated_at", DateTime(timezone=True)),
    schema=ESQUEMA,
)

LIMA = timezone(timedelta(hours=-5))  # Perú no usa horario de verano


def ahora() -> datetime:
    return datetime.now(timezone.utc)


def periodo_actual() -> str:
    """Mes calendario en hora de Lima, con la forma AAAA-MM."""
    return datetime.now(LIMA).strftime("%Y-%m")
