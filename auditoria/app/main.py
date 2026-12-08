"""API de auditoría administrativa e ingesta interna de eventos."""

import hmac
import uuid
from contextlib import asynccontextmanager

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from .configuracion import Configuracion, configurar
from .modelos import procesados
from .planes import ConsultaPlan
from . import repositorios


class Evento(BaseModel):
    id_evento: uuid.UUID
    tipo: str
    version: int
    carga: dict = Field(default_factory=dict)


def crear_app(config: Configuracion | None = None,
              transporte: httpx.AsyncBaseTransport | None = None,
              motor_bd: Engine | None = None,
              transporte_planes: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    config = config or configurar()

    @asynccontextmanager
    async def ciclo_vida(aplicacion: FastAPI):
        propio = motor_bd is None
        opciones = {"pool_pre_ping": True}
        if config.database_url.startswith("postgresql+psycopg://"):
            opciones["connect_args"] = {"prepare_threshold": None}
        aplicacion.state.motor = motor_bd or create_engine(config.database_url, **opciones)
        aplicacion.state.planes = ConsultaPlan(
            config.suscripciones_url, config.eventos_token, transporte_planes)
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

    app = FastAPI(title="UrbanCloud AI - Auditoría", version="0.1.0",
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

    async def exigir_administrador(solicitud: Request) -> int:
        cookie = solicitud.headers.get("cookie")
        if not cookie:
            raise HTTPException(401, "Tu sesión terminó. Inicia sesión nuevamente.")
        try:
            respuesta = await solicitud.app.state.autenticacion.get(
                config.identidad_url + "/dashboard", headers={"Cookie": cookie},
            )
        except httpx.RequestError:
            raise HTTPException(503, "El servidor no está disponible.") from None
        if respuesta.status_code != 200:
            raise HTTPException(respuesta.status_code,
                                respuesta.json().get("mensaje", "Sesión no válida."))
        usuario = respuesta.json()["usuario"]
        if usuario["rol"] != "Administrador":
            raise HTTPException(403, "No tienes permiso para realizar esta acción.")
        return int(usuario["id"])

    @app.get("/health", tags=["Operación"])
    def salud():
        return {"estado": "ok", "componente": "auditoria",
                "base_verificada": False}

    def exigir_funcion(nombre: str):
        async def verificar(solicitud: Request,
                            administrador: int = Depends(exigir_administrador)) -> int:
            await solicitud.app.state.planes.exigir_funcion(nombre)
            return administrador
        return verificar

    @app.get("/administracion/auditoria", tags=["Auditoría"])
    def listar(solicitud: Request, page: int = Query(default=1, ge=1),
               _administrador: int = Depends(exigir_funcion("auditoria"))):
        try:
            return repositorios.listar(solicitud.app.state.motor, page)
        except SQLAlchemyError:
            raise HTTPException(503, "El servidor no está disponible.") from None

    @app.get("/administracion/auditoria/exportar", tags=["Auditoría"])
    async def exportar(solicitud: Request,
                       _administrador: int = Depends(exigir_funcion("exportar_auditoria"))):
        try:
            contenido = await run_in_threadpool(repositorios.exportar_csv, solicitud.app.state.motor)
        except SQLAlchemyError:
            raise HTTPException(503, "El servidor no está disponible.") from None
        return Response(
            content="\ufeff" + contenido, media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="auditoria.csv"'})

    @app.post("/interno/eventos", tags=["Interno"])
    def recibir_evento(solicitud: Request, evento: Evento):
        token = solicitud.headers.get("X-Evento-Token", "")
        if not config.eventos_token:
            raise HTTPException(503, "Ingesta de eventos no configurada.")
        if not hmac.compare_digest(token, config.eventos_token):
            raise HTTPException(403, "No tienes permiso para realizar esta acción.")
        if evento.tipo != "auditoria.registrada" or evento.version != 1:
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
