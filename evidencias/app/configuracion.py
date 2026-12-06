"""Configuración local del servicio de lectura de evidencias."""

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv


@dataclass(frozen=True)
class Configuracion:
    autorizacion_url: str
    token: str
    storage_backend: str
    storage_root: str
    s3_bucket: str
    s3_endpoint_url: str
    timeout_autorizacion: float = 5.0


def configurar() -> Configuracion:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
    config = Configuracion(
        os.getenv("AUTORIZACION_URL", "http://127.0.0.1:8007").rstrip("/"),
        os.getenv("EVIDENCIAS_TOKEN", ""),
        os.getenv("STORAGE_BACKEND", "local"),
        os.getenv("STORAGE_ROOT", "./storage"),
        os.getenv("S3_BUCKET", ""),
        os.getenv("S3_ENDPOINT_URL", ""),
        float(os.getenv("EVIDENCIAS_TIMEOUT_AUTORIZACION", "5")),
    )
    partes = urlsplit(config.autorizacion_url)
    if (partes.scheme not in {"http", "https"} or not partes.hostname
            or partes.username or partes.password or partes.path
            or partes.query or partes.fragment):
        raise ValueError("AUTORIZACION_URL debe ser un origen HTTP(S) fijo.")
    if config.storage_backend not in {"local", "s3"}:
        raise ValueError("STORAGE_BACKEND no válido.")
    if config.storage_backend == "s3" and not config.s3_bucket:
        raise ValueError("S3_BUCKET es obligatorio con S3.")
    if config.timeout_autorizacion <= 0:
        raise ValueError("El timeout debe ser positivo.")
    return config
