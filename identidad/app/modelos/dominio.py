"""Mapeo mínimo de tablas compartidas durante la transición de identidad."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Integer, String, Text, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy import BigInteger
from sqlalchemy.orm import Mapped, mapped_column

from app.configuracion.base import Base


def ahora() -> datetime:
    return datetime.now(timezone.utc)


EnteroGrande = BigInteger().with_variant(Integer, "sqlite")
JsonCompatible = JSON().with_variant(JSONB, "postgresql")


class ConFechas:
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=ahora)
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=ahora, onupdate=ahora,
    )


class Rol(ConFechas, Base):
    __tablename__ = "roles"
    __table_args__ = {"schema": "uc_catalogos"}
    id: Mapped[int] = mapped_column(EnteroGrande, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(255), unique=True)
    descripcion: Mapped[str | None] = mapped_column(Text)


class Area(ConFechas, Base):
    __tablename__ = "areas"
    __table_args__ = {"schema": "uc_catalogos"}
    id: Mapped[int] = mapped_column(EnteroGrande, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(255), unique=True)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)


class Usuario(ConFechas, Base):
    __tablename__ = "usuarios"
    __table_args__ = {"schema": "uc_identidad"}
    id: Mapped[int] = mapped_column(EnteroGrande, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(255))
    email: Mapped[str] = mapped_column(String(255), unique=True)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    password: Mapped[str] = mapped_column(String(255))
    rol_id: Mapped[int] = mapped_column(EnteroGrande)
    area_id: Mapped[int | None] = mapped_column(EnteroGrande)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    remember_token: Mapped[str | None] = mapped_column(String(100))


class TokenCorreo(Base):
    __tablename__ = "tokens_correo"
    __table_args__ = {"schema": "uc_identidad"}
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True,
                                         default=uuid.uuid4)
    usuario_id: Mapped[int] = mapped_column(EnteroGrande, index=True)
    proposito: Mapped[str] = mapped_column(String(20))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    vence_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    usado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)


class SesionRenovacion(Base):
    __tablename__ = "sesiones_renovacion"
    __table_args__ = {"schema": "uc_identidad"}
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True,
                                         default=uuid.uuid4)
    usuario_id: Mapped[int] = mapped_column(EnteroGrande)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    vence_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revocada_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)


class Auditoria(Base):
    __tablename__ = "auditorias"
    __table_args__ = {"schema": "uc_auditoria"}
    id: Mapped[int] = mapped_column(EnteroGrande, primary_key=True)
    usuario_id: Mapped[int | None] = mapped_column(EnteroGrande)
    incidencia_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    accion: Mapped[str] = mapped_column(String(255))
    entidad: Mapped[str] = mapped_column(String(255))
    entidad_id: Mapped[str | None] = mapped_column(String(255))
    valores_anteriores: Mapped[dict | None] = mapped_column(JsonCompatible)
    valores_nuevos: Mapped[dict | None] = mapped_column(JsonCompatible)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)
