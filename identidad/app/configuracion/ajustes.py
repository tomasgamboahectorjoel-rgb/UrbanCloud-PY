"""Configuración del servicio de identidad; los secretos solo vienen del entorno."""

import os
import secrets
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, Field


_secreto_desarrollo = secrets.token_urlsafe(48)


class Ajustes(BaseModel):
    app_env: str = "development"
    database_url: str = "postgresql+psycopg://localhost/urbancloud_ai"
    frontend_origin: str = "http://localhost:5173"
    secret_key: str = _secreto_desarrollo
    cookie_samesite: str = "lax"
    db_pool_size: int = Field(default=5, ge=1, le=100)
    db_max_overflow: int = Field(default=10, ge=0, le=100)
    db_pool_timeout: int = Field(default=30, ge=1, le=120)
    resend_api_key: str = ""
    email_from: str = "UrbanCloud AI <verificacion@correo.urbancloudai.site>"
    public_frontend_url: str = "http://localhost:5173"
    docs_enabled: bool = False
    suscripciones_url: str = ""
    eventos_token: str = ""

    @property
    def secure_cookies(self) -> bool:
        return self.app_env == "production"

    @property
    def docs_visibles(self) -> bool:
        return self.app_env != "production" or self.docs_enabled


@lru_cache
def ajustes() -> Ajustes:
    load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)
    datos = {campo: os.getenv(campo.upper(), definicion.default)
             for campo, definicion in Ajustes.model_fields.items()}
    config = Ajustes.model_validate(datos)
    if config.app_env == "production" and not os.getenv("SECRET_KEY"):
        raise RuntimeError("SECRET_KEY compartida es obligatoria en producción.")
    if config.app_env == "production" and len(config.secret_key) < 32:
        raise RuntimeError("SECRET_KEY debe contener al menos 32 caracteres en producción.")
    if config.app_env == "production" and not config.database_url.startswith(
        "postgresql+psycopg://"
    ):
        raise RuntimeError("Producción requiere PostgreSQL con psycopg.")
    if "*" in config.frontend_origin:
        raise RuntimeError("FRONTEND_ORIGIN debe indicar orígenes exactos.")
    if config.app_env != "production" and not config.public_frontend_url.startswith(
        ("https://", "http://localhost:", "http://127.0.0.1:")
    ):
        raise RuntimeError("PUBLIC_FRONTEND_URL debe usar HTTPS o localhost.")
    if config.app_env == "production" and not config.public_frontend_url.startswith("https://"):
        raise RuntimeError("PUBLIC_FRONTEND_URL debe usar HTTPS en producción.")
    if config.cookie_samesite not in {"lax", "strict", "none"}:
        raise RuntimeError("COOKIE_SAMESITE no válido.")
    if config.cookie_samesite == "none" and not config.secure_cookies:
        raise RuntimeError("SameSite=None requiere cookies Secure.")
    return config
