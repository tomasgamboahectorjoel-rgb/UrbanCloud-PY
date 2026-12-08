"""Inicia la aplicación de microservicios local sin depender del monolito histórico."""

import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import unquote, urlsplit

import httpx
from dotenv import dotenv_values


RAIZ = Path(__file__).resolve().parent
SERVICIOS = (
    ("identidad", 8006),
    ("catalogos", 8002),
    ("notificaciones", 8003),
    ("auditoria", 8004),
    ("incidencias", 8007),
    ("asignaciones_flujo", 8008),
    ("evidencias", 8005),
    ("suscripciones", 8009),
    ("gateway", 8001),
)
URL_AISLADA = {
    "identidad": "UC_IDENTIDAD_DATABASE_URL",
    "catalogos": "UC_CATALOGOS_DATABASE_URL",
    "notificaciones": "UC_NOTIFICACIONES_DATABASE_URL",
    "auditoria": "UC_AUDITORIA_DATABASE_URL",
    "incidencias": "UC_INCIDENCIAS_DATABASE_URL",
    "asignaciones_flujo": "UC_FLUJO_DATABASE_URL",
    "suscripciones": "UC_SUSCRIPCIONES_DATABASE_URL",
    "despachador": "UC_EVENTOS_DATABASE_URL",
}
ROL_ESPERADO = {
    "identidad": "uc_identidad_app",
    "catalogos": "uc_catalogos_app",
    "notificaciones": "uc_notificaciones_app",
    "auditoria": "uc_auditoria_app",
    "incidencias": "uc_incidencias_app",
    "asignaciones_flujo": "uc_flujo_ro",
    "suscripciones": "uc_suscripciones_app",
    "despachador": "uc_eventos_worker",
}


def urls_aisladas(entorno: dict[str, str]) -> dict[str, str]:
    """Exige credenciales distintas por proceso sin mostrar sus valores."""
    faltantes = [clave for clave in URL_AISLADA.values() if not entorno.get(clave)]
    if faltantes:
        raise ValueError("Faltan variables de base aislada: " + ", ".join(faltantes))
    urls = {nombre: entorno[clave] for nombre, clave in URL_AISLADA.items()}
    admin = urlsplit(entorno.get("DATABASE_URL", ""))
    for nombre, url in urls.items():
        partes = urlsplit(url)
        usuario = unquote(partes.username or "")
        esperado = ROL_ESPERADO[nombre]
        if (partes.scheme != "postgresql+psycopg" or not partes.hostname
                or (usuario != esperado and not usuario.startswith(esperado + "."))
                or url == entorno.get("DATABASE_URL")
                or partes.hostname != admin.hostname
                or partes.port != admin.port
                or partes.path != admin.path):
            raise ValueError(f"La URL SQL aislada de {nombre} no usa su rol esperado.")
    return urls


def puerto_libre(puerto: int) -> bool:
    with socket.socket() as conexion:
        return conexion.connect_ex(("127.0.0.1", puerto)) != 0


def entorno_local() -> dict[str, str]:
    ruta = RAIZ / ".env"
    if not ruta.is_file():
        raise SystemExit("Crea .env en la raíz a partir de .env.example.")
    entorno = os.environ.copy()
    entorno.update({clave: valor for clave, valor in dotenv_values(ruta).items()
                    if valor is not None})
    entorno["APP_ENV"] = "development"
    # Todos los procesos leen la misma carpeta local. Conservar la ubicación
    # usada hasta ahora por el servicio escritor para recuperar fotos existentes.
    if entorno.get("STORAGE_BACKEND", "local") == "local":
        raiz_almacenamiento = Path(entorno.get("STORAGE_ROOT") or "./storage")
        if not raiz_almacenamiento.is_absolute():
            raiz_almacenamiento = RAIZ / "incidencias" / raiz_almacenamiento
        entorno["STORAGE_ROOT"] = str(raiz_almacenamiento.resolve())
    entorno["IDENTIDAD_URL"] = "http://127.0.0.1:8006"
    entorno["AUTORIZACION_URL"] = "http://127.0.0.1:8007"
    entorno["FASTAPI_URL"] = "http://127.0.0.1:8001"
    entorno["FLUJO_URL"] = "http://127.0.0.1:8008"
    for nombre, puerto in SERVICIOS:
        entorno[nombre.upper() + "_URL"] = f"http://127.0.0.1:{puerto}"
    return entorno


def esperar_salud(procesos: list[tuple[str, int, subprocess.Popen]]) -> None:
    pendientes = {(nombre, puerto) for nombre, puerto, _ in procesos}
    inicio = time.monotonic()
    with httpx.Client(timeout=2, trust_env=False) as cliente:
        while pendientes and time.monotonic() - inicio < 45:
            for nombre, puerto, proceso in procesos:
                if (nombre, puerto) not in pendientes:
                    continue
                if proceso.poll() is not None:
                    raise RuntimeError(f"{nombre} terminó antes de responder.")
                try:
                    ruta = "/" if nombre == "frontend" else "/health"
                    if cliente.get(f"http://127.0.0.1:{puerto}{ruta}").status_code == 200:
                        pendientes.remove((nombre, puerto))
                except httpx.RequestError:
                    pass
            if pendientes:
                time.sleep(0.3)
    if pendientes:
        raise RuntimeError(f"No respondieron: {sorted(pendientes)}")


def main() -> None:
    node = shutil.which("node.exe") or shutil.which("node")
    if not node:
        raise SystemExit("Instala Node.js antes de iniciar React.")
    puertos = [puerto for _, puerto in SERVICIOS] + [5173]
    ocupados = [puerto for puerto in puertos if not puerto_libre(puerto)]
    if ocupados:
        raise SystemExit(f"Puertos ocupados: {ocupados}")
    entorno = entorno_local()
    urls = urls_aisladas(entorno)
    procesos = []
    try:
        for nombre, puerto in SERVICIOS:
            entorno_servicio = entorno.copy()
            if nombre in urls:
                entorno_servicio["DATABASE_URL"] = urls[nombre]
            elif nombre in {"evidencias", "gateway"}:
                entorno_servicio.pop("DATABASE_URL", None)
            proceso = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "app.main:app", "--host",
                 "127.0.0.1", "--port", str(puerto)],
                cwd=RAIZ / nombre, env=entorno_servicio,
            )
            procesos.append((nombre, puerto, proceso))
        frontend = subprocess.Popen(
            [node, str(RAIZ / "frontend" / "node_modules" / "vite" / "bin" / "vite.js"),
             "--host", "127.0.0.1", "--port", "5173"],
            cwd=RAIZ / "frontend", env=entorno,
        )
        procesos.append(("frontend", 5173, frontend))
        esperar_salud(procesos)
        print("Aplicación lista: http://127.0.0.1:5173")
        print("Gateway: http://127.0.0.1:8001")
        print("Ctrl+C cierra los procesos iniciados por este comando.")
        while all(proceso.poll() is None for _, _, proceso in procesos):
            time.sleep(1)
        raise RuntimeError("Un proceso terminó; consulta su salida anterior.")
    except KeyboardInterrupt:
        pass
    finally:
        for _, _, proceso in reversed(procesos):
            proceso.terminate()
        for _, _, proceso in reversed(procesos):
            try:
                proceso.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proceso.kill()
                proceso.wait()


if __name__ == "__main__":
    main()
