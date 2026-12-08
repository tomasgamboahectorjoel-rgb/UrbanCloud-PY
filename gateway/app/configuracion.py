"""Orígenes HTTP de los ocho servicios; no existe ruta al monolito."""
import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit
from dotenv import load_dotenv

@dataclass(frozen=True)
class Configuracion:
    timeout_conexion: float = 5.0
    timeout_lectura: float = 30.0
    catalogos_url: str = "http://127.0.0.1:8002"
    notificaciones_url: str = "http://127.0.0.1:8003"
    auditoria_url: str = "http://127.0.0.1:8004"
    evidencias_url: str = "http://127.0.0.1:8005"
    identidad_url: str = "http://127.0.0.1:8006"
    incidencias_url: str = "http://127.0.0.1:8007"
    flujo_url: str = "http://127.0.0.1:8008"
    suscripciones_url: str = "http://127.0.0.1:8009"


def validar_origen(valor: str, nombre: str) -> str:
    origen = valor.rstrip("/")
    partes = urlsplit(origen)
    if (partes.scheme not in {"http", "https"} or not partes.hostname
            or partes.username or partes.password or partes.path
            or partes.query or partes.fragment):
        raise ValueError(f"{nombre} debe ser un origen HTTP(S) sin ruta ni credenciales.")
    return origen


def configurar() -> Configuracion:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
    conexion = float(os.getenv("GATEWAY_TIMEOUT_CONEXION", "5"))
    lectura = float(os.getenv("GATEWAY_TIMEOUT_LECTURA", "30"))
    if conexion <= 0 or lectura <= 0:
        raise ValueError("Los timeouts del Gateway deben ser positivos.")
    nombres = ("CATALOGOS", "NOTIFICACIONES", "AUDITORIA", "EVIDENCIAS",
               "IDENTIDAD", "INCIDENCIAS", "FLUJO", "SUSCRIPCIONES")
    urls = {nombre.lower() + "_url": validar_origen(
        os.getenv(nombre + "_URL", f"http://127.0.0.1:{puerto}"), nombre + "_URL")
        for nombre, puerto in zip(nombres, (8002, 8003, 8004, 8005, 8006, 8007, 8008, 8009))}
    return Configuracion(conexion, lectura, **urls)
