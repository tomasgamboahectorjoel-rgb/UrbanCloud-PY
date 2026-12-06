"""Sesiones SQLAlchemy; nunca crea tablas fuera de pruebas aisladas."""

from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.configuracion.ajustes import ajustes


class Base(DeclarativeBase):
    pass


@lru_cache
def motor():
    config = ajustes()
    opciones = {"pool_pre_ping": True}
    if config.database_url.startswith("sqlite"):
        opciones["connect_args"] = {"check_same_thread": False}
    else:
        opciones.update(
            connect_args={"prepare_threshold": None},
            pool_size=config.db_pool_size,
            max_overflow=config.db_max_overflow,
            pool_timeout=config.db_pool_timeout,
        )
    return create_engine(config.database_url, **opciones)


def sesion_bd():
    fabrica = sessionmaker(bind=motor(), autoflush=False, expire_on_commit=False)
    with fabrica() as sesion:
        yield sesion
