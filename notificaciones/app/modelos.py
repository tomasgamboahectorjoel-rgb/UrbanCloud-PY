"""Mapeo mínimo de tablas existentes y recibos idempotentes."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import BigInteger, Column, DateTime, Integer, MetaData, String, Table, Text, Uuid

metadatos = MetaData()
entero = BigInteger().with_variant(Integer, "sqlite")
notificaciones = Table(
    "notificaciones_incidencia", metadatos,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("usuario_id", entero, nullable=False),
    Column("incidencia_id", Uuid(as_uuid=True)),
    Column("titulo", String(255), nullable=False),
    Column("mensaje", Text, nullable=False),
    Column("leida_en", DateTime(timezone=True)),
    Column("created_at", DateTime(timezone=True)),
    Column("updated_at", DateTime(timezone=True)),
    schema="uc_notificaciones",
)
procesados = Table(
    "eventos_procesados", metadatos,
    Column("id_evento", Uuid(as_uuid=True), primary_key=True),
    Column("destino", String(30), nullable=False),
    Column("procesado_en", DateTime(timezone=True), nullable=False),
    schema="uc_integracion",
)


def ahora() -> datetime:
    return datetime.now(timezone.utc)
