"""Lectura autenticada de objetos privados de evidencia."""

import logging
import mimetypes
import uuid
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

from .almacenamiento import Local, S3
from .configuracion import Configuracion, configurar

registro = logging.getLogger(__name__)


def crear_app(configuracion: Configuracion | None = None,
              transporte: httpx.AsyncBaseTransport | None = None,
              disco=None) -> FastAPI:
    config = configuracion or configurar()

    @asynccontextmanager
    async def ciclo_vida(aplicacion: FastAPI):
        async with httpx.AsyncClient(
            transport=transporte, timeout=config.timeout_autorizacion,
            trust_env=False, follow_redirects=False,
        ) as cliente:
            aplicacion.state.autorizacion = cliente
            aplicacion.state.disco = disco or (
                Local(config.storage_root) if config.storage_backend == "local"
                else S3(config.s3_bucket, config.s3_endpoint_url)
            )
            yield

    app = FastAPI(title="UrbanCloud AI - Evidencias", version="0.1.0",
                  lifespan=ciclo_vida)

    @app.get("/health", tags=["Operación"])
    def salud():
        return {"estado": "ok", "componente": "evidencias",
                "autorizacion_verificada": False, "almacenamiento_verificado": False}

    async def leer(incidencia_id: uuid.UUID, evidencia_id: uuid.UUID,
                  solicitud: Request, descarga: bool):
        cookie = solicitud.headers.get("cookie")
        if not cookie:
            return JSONResponse({"mensaje": "Tu sesión terminó. Inicia sesión nuevamente."},
                                status_code=401)
        if not config.token:
            return JSONResponse({"mensaje": "El servidor no está disponible."},
                                status_code=503)
        try:
            respuesta = await solicitud.app.state.autorizacion.get(
                f"{config.autorizacion_url}/interno/evidencias/{incidencia_id}/{evidencia_id}",
                headers={"Cookie": cookie, "X-Evidencias-Token": config.token},
            )
        except httpx.TimeoutException:
            return JSONResponse({"mensaje": "El servidor tardó demasiado en responder."},
                                status_code=504)
        except httpx.RequestError:
            return JSONResponse({"mensaje": "El servidor no está disponible."},
                                status_code=503)
        if respuesta.status_code != 200:
            return Response(content=respuesta.content, status_code=respuesta.status_code,
                            media_type=respuesta.headers.get("content-type", "application/json"))
        try:
            clave = respuesta.json()["clave"]
            if not isinstance(clave, str) or not clave:
                raise ValueError("Clave ausente")
            contenido = solicitud.app.state.disco.leer(clave)
        except FileNotFoundError:
            return JSONResponse({"mensaje": "No encontramos el archivo."}, status_code=404)
        except (KeyError, ValueError, TypeError):
            registro.error("Metadatos de evidencia inválidos.")
            return JSONResponse({"mensaje": "El servidor no está disponible."}, status_code=503)
        except Exception:
            registro.exception("No se pudo leer el objeto privado.")
            return JSONResponse({"mensaje": "El servidor no está disponible."}, status_code=503)
        nombre = clave.rsplit("/", 1)[-1]
        mime = mimetypes.guess_type(clave)[0] or "application/octet-stream"
        return Response(content=contenido, media_type=mime,
                        headers={"Content-Disposition":
                                 f'{"attachment" if descarga else "inline"}; filename="{nombre}"',
                                 "Cache-Control": "private, no-store"})

    @app.get("/incidencias/{incidencia_id}/evidencias/{evidencia_id}", tags=["Evidencias"])
    async def descargar(incidencia_id: uuid.UUID, evidencia_id: uuid.UUID,
                       solicitud: Request):
        return await leer(incidencia_id, evidencia_id, solicitud, True)

    @app.get("/incidencias/{incidencia_id}/evidencias/{evidencia_id}/ver", tags=["Evidencias"])
    async def ver(incidencia_id: uuid.UUID, evidencia_id: uuid.UUID,
                  solicitud: Request):
        return await leer(incidencia_id, evidencia_id, solicitud, False)

    return app


app = crear_app()
