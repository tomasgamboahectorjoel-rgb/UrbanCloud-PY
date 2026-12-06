import uuid

import httpx
import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from app.almacenamiento import Local
from app.configuracion import Configuracion
from app.main import crear_app


INCIDENCIA = uuid.uuid4()
EVIDENCIA = uuid.uuid4()
RUTA = f"/incidencias/{INCIDENCIA}/evidencias/{EVIDENCIA}"


def config(tmp_path, token="secreto-de-prueba"):
    return Configuracion("http://monolito.interno", token, "local",
                         str(tmp_path), "", "")


def autorizador(estado=200):
    app = FastAPI()

    @app.get("/interno/evidencias/{incidencia_id}/{evidencia_id}")
    def resolver(incidencia_id: uuid.UUID, evidencia_id: uuid.UUID, solicitud: Request):
        assert incidencia_id == INCIDENCIA and evidencia_id == EVIDENCIA
        assert solicitud.headers["x-evidencias-token"] == "secreto-de-prueba"
        if solicitud.headers.get("cookie") != "uc_access=propietario":
            return JSONResponse({"mensaje": "No tienes permiso para ver esta evidencia."},
                                status_code=403)
        if estado != 200:
            return JSONResponse({"mensaje": "No encontramos lo que buscas."},
                                status_code=estado)
        return {"clave": "reportes/2026/11/foto.jpg"}

    return httpx.ASGITransport(app=app)


def test_lectura_binaria_y_cabeceras(tmp_path):
    archivo = tmp_path / "reportes/2026/11/foto.jpg"
    archivo.parent.mkdir(parents=True)
    archivo.write_bytes(b"\xff\xd8foto")
    app = crear_app(config(tmp_path), autorizador())
    with TestClient(app) as cliente:
        for sufijo, disposicion in [("", "attachment"), ("/ver", "inline")]:
            respuesta = cliente.get(RUTA + sufijo,
                                    headers={"Cookie": "uc_access=propietario"})
            assert respuesta.status_code == 200
            assert respuesta.content == b"\xff\xd8foto"
            assert respuesta.headers["content-type"] == "image/jpeg"
            assert respuesta.headers["content-disposition"] == (
                f'{disposicion}; filename="foto.jpg"')
            assert respuesta.headers["cache-control"] == "private, no-store"


@pytest.mark.parametrize("cookie,estado", [(None, 401), ("uc_access=ajeno", 403)])
def test_sesion_y_permisos(tmp_path, cookie, estado):
    app = crear_app(config(tmp_path), autorizador())
    with TestClient(app) as cliente:
        cabeceras = {"Cookie": cookie} if cookie else {}
        assert cliente.get(RUTA, headers=cabeceras).status_code == estado


def test_evidencia_inexistente_y_objeto_perdido(tmp_path):
    app = crear_app(config(tmp_path), autorizador(404))
    with TestClient(app) as cliente:
        assert cliente.get(RUTA, headers={"Cookie": "uc_access=propietario"}).status_code == 404
    app = crear_app(config(tmp_path), autorizador())
    with TestClient(app) as cliente:
        respuesta = cliente.get(RUTA, headers={"Cookie": "uc_access=propietario"})
        assert respuesta.status_code == 404
        assert respuesta.json()["mensaje"] == "No encontramos el archivo."


def test_sin_token_falla_cerrado(tmp_path):
    app = crear_app(config(tmp_path, token=""), autorizador())
    with TestClient(app) as cliente:
        assert cliente.get(RUTA, headers={"Cookie": "uc_access=propietario"}).status_code == 503


def test_ruta_fuera_de_almacenamiento(tmp_path):
    with pytest.raises(ValueError):
        Local(str(tmp_path)).leer("../../secreto")


@pytest.mark.parametrize("error,estado", [
    (httpx.ConnectError("sin conexión"), 503),
    (httpx.ReadTimeout("sin respuesta"), 504),
])
def test_autorizacion_no_disponible(tmp_path, error, estado):
    transporte = httpx.MockTransport(lambda _: (_ for _ in ()).throw(error))
    app = crear_app(config(tmp_path), transporte)
    with TestClient(app) as cliente:
        assert cliente.get(RUTA, headers={"Cookie": "uc_access=propietario"}).status_code == estado


def test_almacenamiento_no_disponible_no_expone_detalles(tmp_path):
    class DiscoCaido:
        def leer(self, _clave):
            raise RuntimeError("detalle privado del bucket")

    app = crear_app(config(tmp_path), autorizador(), disco=DiscoCaido())
    with TestClient(app) as cliente:
        respuesta = cliente.get(RUTA, headers={"Cookie": "uc_access=propietario"})
        assert respuesta.status_code == 503
        assert "detalle privado" not in respuesta.text
