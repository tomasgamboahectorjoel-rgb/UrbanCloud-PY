"""Configuración del servicio, sin depender del paquete del monolito."""

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv


@dataclass(frozen=True)
class Configuracion:
    database_url: str
    identidad_url: str
    timeout_autenticacion: float = 5.0


def origen_http(valor: str, nombre: str) -> str:
    origen = valor.rstrip("/")
    partes = urlsplit(origen)
    if (
        partes.scheme not in {"http", "https"}
        or not partes.hostname
        or partes.username
        or partes.password
        or partes.path
        or partes.query
        or partes.fragment
    ):
        raise ValueError(f"{nombre} debe ser un origen HTTP(S) sin ruta ni credenciales.")
    return origen


def configurar() -> Configuracion:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
    database_url = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg://usuario:clave@127.0.0.1:5432/urbancloud_ai",
    )
    if not database_url.startswith(("postgresql+psycopg://", "sqlite://")):
        raise ValueError("DATABASE_URL debe usar PostgreSQL/psycopg o SQLite de prueba.")
    identidad_url = origen_http(
        os.getenv("IDENTIDAD_URL", "http://127.0.0.1:8006"), "IDENTIDAD_URL",
    )
    timeout = float(os.getenv("TIMEOUT_AUTENTICACION", "5"))
    if timeout <= 0:
        raise ValueError("TIMEOUT_AUTENTICACION debe ser positivo.")
    return Configuracion(database_url, identidad_url, timeout)
