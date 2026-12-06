"""API pública de notificaciones y recepción interna de eventos."""

import hmac
import logging
import uuid
from contextlib import asynccontextmanager

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from .configuracion import Configuracion, configurar
from .modelos import procesados
from . import repositorios

registro = logging.getLogger(__name__)


class Evento(BaseModel):
    id_evento: uuid.UUID
    tipo: str
    version: int
    carga: dict = Field(default_factory=dict)


def crear_app(config: Configuracion | None = None,
              transporte: httpx.AsyncBaseTransport | None = None,
              motor_bd: Engine | None = None) -> FastAPI:
    config = config or configurar()

    @asynccontextmanager
    async def ciclo_vida(aplicacion: FastAPI):
        propio = motor_bd is None
        opciones = {"pool_pre_ping": True}
        if config.database_url.startswith("postgresql+psycopg://"):
            opciones["connect_args"] = {"prepare_threshold": None}
        aplicacion.state.motor = motor_bd or create_engine(config.database_url, **opciones)
        try:
            async with httpx.AsyncClient(
                transport=transporte, timeout=5, trust_env=False,
                follow_redirects=False,
            ) as cliente:
                aplicacion.state.autenticacion = cliente
                yield
        finally:
            if propio:
                aplicacion.state.motor.dispose()

    app = FastAPI(title="UrbanCloud AI - Notificaciones", version="0.1.0",
                  lifespan=ciclo_vida)

    @app.exception_handler(HTTPException)
    async def error_http(_solicitud: Request, error: HTTPException):
        return JSONResponse({"mensaje": str(error.detail)}, status_code=error.status_code)

    @app.exception_handler(RequestValidationError)
    async def error_validacion(_solicitud: Request, error: RequestValidationError):
        errores = {}
        for item in error.errors():
            campo = ".".join(str(parte) for parte in item["loc"] if parte not in {"body", "query"})
            errores.setdefault(campo or "datos", []).append(item["msg"])
        return JSONResponse(
            {"mensaje": "Revisa los datos ingresados.", "errors": errores},
            status_code=422,
        )

    async def usuario_actual(solicitud: Request) -> int:
        cookie = solicitud.headers.get("cookie")
        if not cookie:
            raise HTTPException(401, "Tu sesión terminó. Inicia sesión nuevamente.")
        escritura = solicitud.method == "PATCH"
        ruta = "/sesion/validar" if escritura else "/dashboard"
        cabeceras = {"Cookie": cookie}
        if escritura:
            cabeceras["X-CSRF-TOKEN"] = solicitud.headers.get("X-CSRF-TOKEN", "")
        try:
            respuesta = await solicitud.app.state.autenticacion.request(
                "POST" if escritura else "GET", config.identidad_url + ruta,
                headers=cabeceras,
            )
        except httpx.RequestError:
            raise HTTPException(503, "El servidor no está disponible.") from None
        if respuesta.status_code != 200:
            raise HTTPException(respuesta.status_code,
                                respuesta.json().get("mensaje", "Sesión no válida."))
        return int(respuesta.json()["usuario"]["id"])

    @app.get("/health", tags=["Operación"])
    def salud():
        return {"estado": "ok", "componente": "notificaciones",
                "base_verificada": False}

    @app.get("/notificaciones", tags=["Notificaciones"])
    def listar(solicitud: Request, page: int = Query(default=1, ge=1),
               usuario_id: int = Depends(usuario_actual)):
        try:
            return repositorios.listar(solicitud.app.state.motor, usuario_id, page)
        except SQLAlchemyError:
            registro.exception("Error de lectura de notificaciones.")
            raise HTTPException(503, "El servidor no está disponible.") from None

    @app.patch("/notificaciones/leer-todas", tags=["Notificaciones"])
    def leer_todas(solicitud: Request, usuario_id: int = Depends(usuario_actual)):
        try:
            return repositorios.marcar_todas(solicitud.app.state.motor, usuario_id)
        except SQLAlchemyError:
            raise HTTPException(503, "El servidor no está disponible.") from None

    @app.patch("/notificaciones/{notificacion_id}/leer", tags=["Notificaciones"])
    def leer_una(solicitud: Request, notificacion_id: uuid.UUID,
                 usuario_id: int = Depends(usuario_actual)):
        try:
            return repositorios.marcar_una(
                solicitud.app.state.motor, usuario_id, notificacion_id,
            )
        except SQLAlchemyError:
            raise HTTPException(503, "El servidor no está disponible.") from None

    @app.post("/interno/eventos", tags=["Interno"])
    def recibir_evento(solicitud: Request, evento: Evento):
        token = solicitud.headers.get("X-Evento-Token", "")
        if not config.eventos_token:
            raise HTTPException(503, "Ingesta de eventos no configurada.")
        if not hmac.compare_digest(token, config.eventos_token):
            raise HTTPException(403, "No tienes permiso para realizar esta acción.")
        if evento.tipo != "notificacion.creada" or evento.version != 1:
            raise HTTPException(422, "Tipo o versión de evento no admitido.")
        try:
            creado = repositorios.recibir(
                solicitud.app.state.motor, evento.id_evento, evento.carga,
            )
        except (KeyError, ValueError, TypeError):
            raise HTTPException(422, "Carga de evento no válida.") from None
        except IntegrityError:
            with solicitud.app.state.motor.connect() as conexion:
                repetido = conexion.scalar(
                    select(procesados.c.id_evento)
                    .where(procesados.c.id_evento == evento.id_evento)
                )
            if not repetido:
                raise HTTPException(503, "El servidor no está disponible.") from None
            creado = False
        except SQLAlchemyError:
            raise HTTPException(503, "El servidor no está disponible.") from None
        return {"recibido": True, "duplicado": not creado}

    return app


app = crear_app()
