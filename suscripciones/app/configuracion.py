"""Configuración local del servicio de suscripciones."""

import os
import re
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
    # Pagos de planes. Apagados, el servicio se comporta como antes (cambio sin cobro).
    pagos_activos: bool = False
    mp_token: str = ""
    mp_secreto: str = ""
    url_publica: str = ""
    mp_api: str = "https://api.mercadopago.com"
    # Correo de comprador para el entorno de pruebas de la pasarela. Vacío, se envía el de quien paga.
    mp_correo_comprador: str = ""
    # Plazo para pagar un enlace: corto, para que uno viejo no cambie el plan más tarde.
    minutos_enlace: int = 10


API_MERCADO_PAGO = "https://api.mercadopago.com"


def es_local(url: str) -> bool:
    return urlsplit(url).hostname in {"127.0.0.1", "localhost"}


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
                         _origen(auditoria, "AUDITORIA_URL") if auditoria else "",
                         **_configurar_pagos())


def _configurar_pagos() -> dict:
    if os.getenv("PAGOS_ACTIVOS", "").strip().lower() != "true":
        return {}
    token = os.getenv("MP_ACCESS_TOKEN", "").strip()
    if not token:
        raise ValueError("Falta MP_ACCESS_TOKEN para activar los pagos.")
    publica = _origen(os.getenv("PUBLIC_FRONTEND_URL", ""), "PUBLIC_FRONTEND_URL")
    if not publica.startswith("https://") and not es_local(publica):
        raise ValueError("PUBLIC_FRONTEND_URL debe usar HTTPS para activar los pagos.")
    secreto = os.getenv("MP_WEBHOOK_SECRET", "").strip()
    if not secreto and not es_local(publica):
        raise ValueError("Falta MP_WEBHOOK_SECRET para activar los pagos.")
    api = _origen(os.getenv("MP_API_URL", "").strip() or API_MERCADO_PAGO, "MP_API_URL")
    # El token solo viaja a Mercado Pago o a un simulador en el mismo equipo.
    if api != API_MERCADO_PAGO and not (es_local(api) and es_local(publica)):
        raise ValueError("MP_API_URL solo admite la API de Mercado Pago o un simulador local.")
    correo = os.getenv("MP_CORREO_COMPRADOR", "").strip()
    if correo and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", correo):
        raise ValueError("MP_CORREO_COMPRADOR debe ser un correo válido.")
    minutos = os.getenv("PAGOS_MINUTOS_ENLACE", "").strip() or "10"
    if not minutos.isdecimal() or not 1 <= int(minutos) <= 1440:
        raise ValueError("PAGOS_MINUTOS_ENLACE debe ser un número de minutos entre 1 y 1440.")
    return {"pagos_activos": True, "mp_token": token, "mp_secreto": secreto,
            "url_publica": publica, "mp_api": api, "minutos_enlace": int(minutos),
            "mp_correo_comprador": correo}
