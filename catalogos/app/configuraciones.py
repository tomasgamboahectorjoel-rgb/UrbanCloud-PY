"""Lectura y edición atómica de los ajustes administrativos existentes."""

from datetime import datetime, timezone

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import (
    JSON, BigInteger, Column, DateTime, Engine, MetaData, String, Table,
    Text, select, update,
)


metadatos = MetaData()
ajustes = Table(
    "configuraciones_sistema", metadatos,
    Column("clave", String(255), primary_key=True),
    Column("valor", Text, nullable=False),
    Column("descripcion", Text),
    schema="uc_catalogos",
)
auditorias = Table(
    "auditorias", metadatos,
    Column("usuario_id", BigInteger),
    Column("accion", String(255), nullable=False),
    Column("entidad", String(255), nullable=False),
    Column("valores_anteriores", JSON),
    Column("valores_nuevos", JSON),
    Column("created_at", DateTime(timezone=True), nullable=False),
    schema="uc_auditoria",
)


class ConfiguracionNueva(BaseModel):
    umbral_confianza_ia: int = Field(ge=0, le=100)
    alertas_duplicados_activas: bool


def _listar(conexion) -> list[dict]:
    filas = conexion.execute(select(
        ajustes.c.clave, ajustes.c.valor, ajustes.c.descripcion,
    ).where(
        ~ajustes.c.clave.startswith("INSTITUCION_", autoescape=True)
    ).order_by(ajustes.c.clave))
    return [dict(fila._mapping) for fila in filas]


def listar(motor: Engine) -> list[dict]:
    with motor.connect() as conexion:
        return _listar(conexion)


def guardar(motor: Engine, actor_id: int, datos: ConfiguracionNueva) -> list[dict]:
    nuevos = {
        "UMBRAL_CONFIANZA_IA": str(datos.umbral_confianza_ia),
        "ALERTAS_DUPLICADOS_ACTIVAS": (
            "true" if datos.alertas_duplicados_activas else "false"
        ),
    }
    with motor.begin() as conexion:
        consulta = select(ajustes.c.clave, ajustes.c.valor).where(
            ajustes.c.clave.in_(nuevos)
        )
        if motor.dialect.name == "postgresql":
            consulta = consulta.with_for_update()
        anteriores = dict(conexion.execute(consulta).all())
        if set(anteriores) != set(nuevos):
            raise HTTPException(503, "Configuración del sistema incompleta.")

        for clave, valor in nuevos.items():
            conexion.execute(update(ajustes).where(
                ajustes.c.clave == clave
            ).values(valor=valor))
        conexion.execute(auditorias.insert().values(
            usuario_id=actor_id,
            accion="configuracion_actualizada",
            entidad="configuraciones_sistema",
            valores_anteriores=anteriores,
            valores_nuevos=datos.model_dump(),
            created_at=datetime.now(timezone.utc),
        ))
        return _listar(conexion)
