"""Configuración local del servicio de auditoría."""

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv


@dataclass(frozen=True)
class Configuracion:
    database_url: str
    identidad_url: str
    eventos_token: str
    suscripciones_url: str = ""   # vacío = sin módulo de planes, sin restricciones


def configurar() -> Configuracion:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
    url = os.getenv("DATABASE_URL", "postgresql+psycopg://usuario:clave@127.0.0.1:5432/urbancloud_ai")
    origen = os.getenv("IDENTIDAD_URL", "http://127.0.0.1:8006").rstrip("/")
    partes = urlsplit(origen)
    if not url.startswith(("postgresql+psycopg://", "sqlite://")):
        raise ValueError("DATABASE_URL no válida.")
    if partes.scheme not in {"http", "https"} or not partes.hostname or any(
        (partes.username, partes.password, partes.path, partes.query, partes.fragment)
    ):
        raise ValueError("IDENTIDAD_URL debe ser un origen HTTP(S) fijo.")
    suscripciones = os.getenv("SUSCRIPCIONES_URL", "").rstrip("/")
    if suscripciones:
        partes = urlsplit(suscripciones)
        if partes.scheme not in {"http", "https"} or not partes.hostname or any(
            (partes.username, partes.password, partes.path, partes.query, partes.fragment)
        ):
            raise ValueError("SUSCRIPCIONES_URL debe ser un origen HTTP(S) fijo.")
    return Configuracion(url, origen, os.getenv("EVENTOS_TOKEN", ""), suscripciones)
