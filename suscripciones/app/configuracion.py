"""Configuración local del servicio de suscripciones."""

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
    auditoria_url: str = ""


def _origen(valor: str, nombre: str) -> str:
    origen = valor.rstrip("/")
    partes = urlsplit(origen)
    if partes.scheme not in {"http", "https"} or not partes.hostname or any(
        (partes.username, partes.password, partes.path, partes.query, partes.fragment)
    ):
        raise ValueError(f"{nombre} debe ser un origen HTTP(S) fijo.")
    return origen


def configurar() -> Configuracion:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
    url = os.getenv("DATABASE_URL", "postgresql+psycopg://usuario:clave@127.0.0.1:5432/urbancloud_ai")
    if not url.startswith(("postgresql+psycopg://", "sqlite://")):
        raise ValueError("DATABASE_URL no válida.")
    identidad = _origen(os.getenv("IDENTIDAD_URL", "http://127.0.0.1:8006"), "IDENTIDAD_URL")
    auditoria = os.getenv("AUDITORIA_URL", "").strip()
    return Configuracion(url, identidad, os.getenv("EVENTOS_TOKEN", ""),
                         _origen(auditoria, "AUDITORIA_URL") if auditoria else "")
