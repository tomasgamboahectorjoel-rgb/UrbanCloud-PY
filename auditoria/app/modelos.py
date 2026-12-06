"""Tablas mínimas necesarias para la consulta y la ingesta idempotente."""

from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger, Column, DateTime, Integer, JSON, MetaData, String, Table,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB

metadatos = MetaData()
entero = BigInteger().with_variant(Integer, "sqlite")
json_compatible = JSON().with_variant(JSONB, "postgresql")
auditorias = Table(
    "auditorias", metadatos,
    Column("id", entero, primary_key=True, autoincrement=True),
    Column("usuario_id", entero),
    Column("incidencia_id", Uuid(as_uuid=True)),
    Column("accion", String(255), nullable=False),
    Column("entidad", String(255), nullable=False),
    Column("entidad_id", String(255)),
    Column("valores_anteriores", json_compatible),
    Column("valores_nuevos", json_compatible),
    Column("created_at", DateTime(timezone=True), nullable=False),
    schema="uc_auditoria",
)
usuarios = Table(
    "usuarios", metadatos,
    Column("id", entero, primary_key=True),
    Column("nombre", String(255), nullable=False),
    schema="uc_identidad",
)
incidencias = Table(
    "incidencias", metadatos,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("codigo", String(255), nullable=False),
    schema="uc_incidencias",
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
