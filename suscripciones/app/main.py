"""API de planes y suscripción, y consulta interna para el resto de servicios."""

import hmac
import logging
import uuid
from contextlib import asynccontextmanager

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import Engine, create_engine
from sqlalchemy.exc import SQLAlchemyError

from .configuracion import Configuracion, configurar
from . import repositorios

registro = logging.getLogger(__name__)
SERVICIO_NO_DISPONIBLE = "El servidor no está disponible."


class CambioPlan(BaseModel):
    plan: str = Field(min_length=1, max_length=30)
    distritos_habilitados: list[int] = Field(min_length=1, max_length=20)


class Uso(BaseModel):
    cantidad: int = Field(default=1, ge=1, le=1000)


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
                transport=transporte, timeout=5, trust_env=False, follow_redirects=False,
            ) as cliente:
                aplicacion.state.cliente = cliente
                yield
        finally:
            if propio:
                aplicacion.state.motor.dispose()

    app = FastAPI(title="UrbanCloud AI - Suscripciones", version="0.1.0", lifespan=ciclo_vida)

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
            {"mensaje": "Revisa los datos ingresados.", "errors": errores}, status_code=422)

    async def sesion(solicitud: Request) -> dict:
        """Valida la sesión contra Identidad; las escrituras exigen además el token CSRF."""
        cookie = solicitud.headers.get("cookie")
        if not cookie:
            raise HTTPException(401, "Tu sesión terminó. Inicia sesión nuevamente.")
        escritura = solicitud.method != "GET"
        cabeceras = {"Cookie": cookie}
        if escritura:
            cabeceras["X-CSRF-TOKEN"] = solicitud.headers.get("X-CSRF-TOKEN", "")
        try:
            respuesta = await solicitud.app.state.cliente.request(
                "POST" if escritura else "GET",
                config.identidad_url + ("/sesion/validar" if escritura else "/dashboard"),
                headers=cabeceras)
        except httpx.RequestError:
            raise HTTPException(503, SERVICIO_NO_DISPONIBLE) from None
        if respuesta.status_code != 200:
            raise HTTPException(respuesta.status_code,
                                respuesta.json().get("mensaje", "Sesión no válida."))
        return respuesta.json()["usuario"]

    async def exigir_administrador(usuario: dict = Depends(sesion)) -> dict:
        if usuario.get("rol") != "Administrador":
            raise HTTPException(403, "No tienes permiso para realizar esta acción.")
        return usuario

    def exigir_token(solicitud: Request) -> None:
        token = solicitud.headers.get("X-Evento-Token", "")
        if not config.eventos_token:
            raise HTTPException(503, "Consulta interna no configurada.")
        if not hmac.compare_digest(token, config.eventos_token):
            raise HTTPException(403, "No tienes permiso para realizar esta acción.")

    async def avisar_auditoria(solicitud: Request, actor: int, anterior: dict, nuevo: dict) -> None:
        """Registra el cambio de plan en Auditoría; si falla, el cambio ya hecho se conserva."""
        if not config.auditoria_url or not config.eventos_token:
            return
        evento = {
            "id_evento": str(uuid.uuid4()), "tipo": "auditoria.registrada", "version": 1,
            "carga": {
                "usuario_id": actor, "incidencia_id": None, "accion": "cambiar_plan",
                "entidad": "suscripcion", "entidad_id": "1",
                "valores_anteriores": {"plan": anterior["plan"]["codigo"],
                                       "distritos": anterior["distritos_habilitados"]},
                "valores_nuevos": {"plan": nuevo["plan"]["codigo"],
                                   "distritos": nuevo["distritos_habilitados"]},
            },
        }
        try:
            respuesta = await solicitud.app.state.cliente.post(
                config.auditoria_url + "/interno/eventos", json=evento,
                headers={"X-Evento-Token": config.eventos_token})
            if respuesta.status_code != 200:
                registro.warning("Auditoría rechazó el evento de cambio de plan (%s).",
                                 respuesta.status_code)
        except httpx.RequestError:
            registro.warning("Auditoría no disponible; el cambio de plan no quedó registrado allí.")

    def con_base(operacion):
        try:
            return operacion()
        except SQLAlchemyError:
            registro.exception("Error de base de datos en suscripciones.")
            raise HTTPException(503, SERVICIO_NO_DISPONIBLE) from None

    @app.get("/health", tags=["Operación"])
    def salud():
        return {"estado": "ok", "componente": "suscripciones", "base_verificada": False}

    @app.get("/planes", tags=["Planes"])
    def ver_planes(solicitud: Request):
        """Lista pública de planes para la página de precios."""
        return {"planes": con_base(lambda: repositorios.listar_planes(solicitud.app.state.motor))}

    @app.get("/suscripcion", tags=["Suscripción"])
    def ver_suscripcion(solicitud: Request, _admin: dict = Depends(exigir_administrador)):
        return con_base(lambda: repositorios.suscripcion_actual(solicitud.app.state.motor))

    @app.get("/suscripcion/funciones", tags=["Suscripción"])
    def ver_funciones(solicitud: Request, _usuario: dict = Depends(sesion)):
        """Funciones y límites del plan vigente, para ocultar o bloquear opciones en pantalla."""
        actual = con_base(lambda: repositorios.suscripcion_actual(solicitud.app.state.motor))
        return {"plan": actual["plan"]["codigo"], "nombre": actual["plan"]["nombre"],
                "funciones": actual["plan"]["funciones"], "limites": actual["plan"]["limites"],
                "distritos_habilitados": actual["distritos_habilitados"]}

    @app.patch("/suscripcion", tags=["Suscripción"])
    async def cambiar(solicitud: Request, datos: CambioPlan,
                      admin: dict = Depends(exigir_administrador)):
        # La escritura es síncrona: va a un hilo para no bloquear el bucle de eventos.
        anterior, nuevo = await run_in_threadpool(con_base, lambda: repositorios.cambiar_plan(
            solicitud.app.state.motor, int(admin["id"]), datos.plan, datos.distritos_habilitados))
        await avisar_auditoria(solicitud, int(admin["id"]), anterior, nuevo)
        return {"mensaje": "Plan actualizado. El pago es simulado: no se realizó ningún cobro.",
                **nuevo}

    @app.get("/interno/plan", tags=["Interno"])
    def plan_interno(solicitud: Request):
        exigir_token(solicitud)
        return con_base(lambda: repositorios.suscripcion_actual(solicitud.app.state.motor))

    @app.post("/interno/uso", tags=["Interno"])
    def uso_interno(solicitud: Request, datos: Uso):
        exigir_token(solicitud)
        total = con_base(lambda: repositorios.registrar_uso(
            solicitud.app.state.motor, datos.cantidad))
        return {"reportes": total}

    return app


app = crear_app()
