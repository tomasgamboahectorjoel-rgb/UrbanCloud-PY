"""Solo las seis tablas de lectura que forman el contrato público."""

from sqlalchemy import (
    BigInteger, Boolean, Column, Integer, MetaData, SmallInteger, String, Table,
)

metadatos = MetaData()
identificador = BigInteger().with_variant(Integer, "sqlite")

distritos = Table(
    "distritos", metadatos,
    Column("id", identificador, primary_key=True),
    Column("nombre", String(255), nullable=False),
    Column("activo", Boolean, nullable=False),
    schema="uc_catalogos",
)
categorias = Table(
    "categorias", metadatos,
    Column("id", identificador, primary_key=True),
    Column("nombre", String(255), nullable=False),
    Column("activo", Boolean, nullable=False),
    schema="uc_catalogos",
)
prioridades = Table(
    "prioridades", metadatos,
    Column("id", identificador, primary_key=True),
    Column("nombre", String(255), nullable=False),
    Column("nivel", SmallInteger, nullable=False),
    schema="uc_catalogos",
)
areas = Table(
    "areas", metadatos,
    Column("id", identificador, primary_key=True),
    Column("nombre", String(255), nullable=False),
    Column("activo", Boolean, nullable=False),
    schema="uc_catalogos",
)
estados = Table(
    "estados_incidencia", metadatos,
    Column("id", identificador, primary_key=True),
    Column("nombre", String(255), nullable=False),
    schema="uc_catalogos",
)
roles = Table(
    "roles", metadatos,
    Column("id", identificador, primary_key=True),
    Column("nombre", String(255), nullable=False),
    schema="uc_catalogos",
)
