"""La versión que informa el gateway coincide con la del frontend."""
import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import crear_app
from app.version import VERSION


def test_health_informa_la_version():
    respuesta = TestClient(crear_app()).get("/health")
    assert respuesta.status_code == 200
    assert respuesta.json()["version"] == VERSION


def test_version_coincide_con_el_frontend():
    paquete = Path(__file__).resolve().parents[2] / "frontend" / "package.json"
    if not paquete.exists():  # dentro de la imagen del gateway no existe el frontend
        return
    assert json.loads(paquete.read_text(encoding="utf-8"))["version"] == VERSION
