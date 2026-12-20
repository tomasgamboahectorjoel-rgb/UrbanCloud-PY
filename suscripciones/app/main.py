"""API de planes, suscripción y pagos, y consulta interna para el resto de servicios."""

import asyncio
import hmac
import logging
import uuid
from contextlib import asynccontextmanager
from typing import Literal

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import Engine, create_engine
from sqlalchemy.exc import SQLAlchemyError

from .configuracion import Configuracion, configurar
from .pasarela import ErrorPasarela, MercadoPago
from . import repositorios

registro = logging.getLogger(__name__)
SERVICIO_NO_DISPONIBLE = "El servidor no está disponible."
PASARELA_NO_DISPONIBLE = "La pasarela de pagos no responde. Inténtalo en unos minutos."
PAGOS_APAGADOS = "Los pagos no están habilitados."


class CambioPlan(BaseModel):
    plan: str = Field(min_length=1, max_length=30)


class NuevoPago(BaseModel):
    plan: str = Field(min_length=1, max_length=30)
    periodo: Literal["mensual", "anual"]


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

    async def avisar_auditoria(solicitud: Request, actor: int, accion: str,
                               anteriores: dict, nuevos: dict) -> None:
        """Registra el cambio de plan en Auditoría; si falla, el cambio ya hecho se conserva."""
        if not config.auditoria_url or not config.eventos_token:
            return
        evento = {
            "id_evento": str(uuid.uuid4()), "tipo": "auditoria.registrada", "version": 1,
            "carga": {
                "usuario_id": actor, "incidencia_id": None, "accion": accion,
                "entidad": "suscripcion", "entidad_id": "1",
                "valores_anteriores": anteriores,
                "valores_nuevos": nuevos,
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

    def pasarela(solicitud: Request) -> MercadoPago:
        if not config.pagos_activos:
            raise HTTPException(409, PAGOS_APAGADOS)
        return MercadoPago(solicitud.app.state.cliente, config)

    async def confirmar(solicitud: Request, pago_id: uuid.UUID, datos: dict) -> None:
        activacion = await run_in_threadpool(con_base, lambda: repositorios.confirmar_pago(
            solicitud.app.state.motor, pago_id, datos))
        if activacion:
            await avisar_auditoria(solicitud, activacion["usuario_id"], "pago_aprobado",
                                   activacion["anterior"], activacion["nuevo"])

    async def cerrar_enlaces_anteriores(solicitud: Request, cobro: MercadoPago) -> None:
        """Deja un solo enlace vivo: uno olvidado no debe cobrar dos veces ni bajar el plan."""
        motor = solicitud.app.state.motor
        abiertos = await run_in_threadpool(con_base, lambda: repositorios.enlaces_abiertos(
            motor, config.minutos_enlace))
        cerrados = await asyncio.gather(*(cobro.anular(orden) for _, orden in abiertos))
        for (anterior, _), cerrado in zip(abiertos, cerrados):
            if cerrado:
                await run_in_threadpool(
                    con_base, lambda: repositorios.marcar_anulado(motor, anterior))

    @app.get("/health", tags=["Operación"])
    def salud():
        return {"estado": "ok", "componente": "suscripciones", "base_verificada": False}

    @app.get("/planes", tags=["Planes"])
    def ver_planes(solicitud: Request):
        """Lista pública de planes para la página de precios."""
        return {"planes": con_base(lambda: repositorios.listar_planes(solicitud.app.state.motor))}

    @app.get("/suscripcion", tags=["Suscripción"])
    def ver_suscripcion(solicitud: Request, _admin: dict = Depends(exigir_administrador)):
        actual = con_base(lambda: repositorios.suscripcion_actual(solicitud.app.state.motor))
        return {**actual, "pagos_activos": config.pagos_activos,
                "minutos_enlace": config.minutos_enlace}

    @app.get("/suscripcion/funciones", tags=["Suscripción"])
    def ver_funciones(solicitud: Request, _usuario: dict = Depends(sesion)):
        """Funciones y límites del plan vigente, para ocultar o bloquear opciones en pantalla."""
        actual = con_base(lambda: repositorios.suscripcion_actual(solicitud.app.state.motor))
        return {"plan": actual["plan"]["codigo"], "nombre": actual["plan"]["nombre"],
                "funciones": actual["plan"]["funciones"], "limites": actual["plan"]["limites"]}

    @app.patch("/suscripcion", tags=["Suscripción"])
    async def cambiar(solicitud: Request, datos: CambioPlan,
                      admin: dict = Depends(exigir_administrador)):
        # La escritura es síncrona: va a un hilo para no bloquear el bucle de eventos.
        anterior, nuevo = await run_in_threadpool(con_base, lambda: repositorios.cambiar_plan(
            solicitud.app.state.motor, int(admin["id"]), datos.plan,
            exigir_gratuito=config.pagos_activos))
        await avisar_auditoria(solicitud, int(admin["id"]), "cambiar_plan",
                               {"plan": anterior["plan"]["codigo"]},
                               {"plan": nuevo["plan"]["codigo"]})
        mensaje = ("Plan actualizado." if config.pagos_activos else
                   "Plan actualizado. El pago es simulado: no se realizó ningún cobro.")
        return {"mensaje": mensaje, **nuevo, "pagos_activos": config.pagos_activos}

    @app.post("/suscripcion/pagos", tags=["Pagos"], status_code=201)
    async def iniciar_pago(solicitud: Request, datos: NuevoPago,
                           admin: dict = Depends(exigir_administrador)):
        cobro = pasarela(solicitud)
        motor = solicitud.app.state.motor
        cotizacion = await run_in_threadpool(con_base, lambda: repositorios.cotizar(
            motor, datos.plan, datos.periodo))
        pago_id = uuid.uuid4()
        try:
            preferencia, destino = await cobro.crear_cobro(
                str(pago_id), f"UrbanCloud AI - Plan {cotizacion['nombre']} ({datos.periodo})",
                cotizacion["monto"],
                comprador={"correo": admin.get("correo"), "nombre": admin.get("nombre")},
                detalle={"codigo": f"{datos.plan}-{datos.periodo}",
                         "descripcion": (f"Suscripción {datos.periodo} al plan {cotizacion['nombre']} "
                                         "de UrbanCloud AI")})
        except ErrorPasarela as error:
            registro.warning("No se pudo crear el cobro: %s", error)
            raise HTTPException(503, PASARELA_NO_DISPONIBLE) from None
        await cerrar_enlaces_anteriores(solicitud, cobro)
        # Se guarda antes de entregar la dirección: nadie puede pagar un cobro sin registro.
        await run_in_threadpool(con_base, lambda: repositorios.guardar_pago(
            motor, pago_id, int(admin["id"]), cotizacion, preferencia))
        return {"id": str(pago_id), "url": destino}

    @app.get("/suscripcion/pagos", tags=["Pagos"])
    def ver_pagos(solicitud: Request, _admin: dict = Depends(exigir_administrador)):
        return {"pagos": con_base(lambda: repositorios.listar_pagos(
            solicitud.app.state.motor, config.minutos_enlace))}

    @app.post("/suscripcion/pagos/{pago_id}/verificar", tags=["Pagos"])
    async def verificar_pago(solicitud: Request, pago_id: uuid.UUID,
                             _admin: dict = Depends(exigir_administrador)):
        """Pregunta a la pasarela por la orden: no depende de que llegue su aviso."""
        cobro = pasarela(solicitud)
        motor = solicitud.app.state.motor

        def leer():
            return run_in_threadpool(con_base, lambda: repositorios.buscar_pago(
                motor, pago_id, config.minutos_enlace))

        pago = await leer()
        if pago is None:
            raise HTTPException(404, "No encontramos lo que buscas.")
        orden_id = await run_in_threadpool(
            con_base, lambda: repositorios.orden_de(motor, pago_id))
        try:
            orden = await cobro.consultar(orden_id)
        except ErrorPasarela as error:
            registro.warning("No se pudo verificar el pago: %s", error)
            if pago["estado"] == "APROBADO":
                return pago
            raise HTTPException(503, PASARELA_NO_DISPONIBLE) from None
        if orden and orden["referencia"] == str(pago_id):
            for intento in orden["pagos"]:
                await confirmar(solicitud, pago_id, intento)
        return await leer()

    @app.post("/pagos/aviso", tags=["Pagos"])
    async def aviso_de_pago(solicitud: Request):
        """Aviso (webhook) de la pasarela. Solo dispara la consulta: su contenido no se cree."""
        cobro = pasarela(solicitud)
        data_id = solicitud.query_params.get("data.id", "")
        if not cobro.firma_valida(solicitud.headers.get("x-signature", ""),
                                  solicitud.headers.get("x-request-id", ""), data_id):
            raise HTTPException(401, "Aviso no válido.")
        if solicitud.query_params.get("type", "order") != "order":
            return {"recibido": True}
        try:
            orden = await cobro.consultar(data_id)
        except ErrorPasarela as error:
            registro.warning("No se pudo consultar la orden avisada: %s", error)
            raise HTTPException(503, PASARELA_NO_DISPONIBLE) from None
        try:
            pago_id = uuid.UUID(orden["referencia"] if orden else "")
        except ValueError:
            return {"recibido": True}
        for intento in orden["pagos"]:
            await confirmar(solicitud, pago_id, intento)
        return {"recibido": True}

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
