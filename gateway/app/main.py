"""Gateway HTTP de UrbanCloud AI para los ocho microservicios."""

import logging
import re
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

from .configuracion import Configuracion, configurar
from .version import VERSION

registro = logging.getLogger(__name__)
HOP_BY_HOP = {
    b"connection", b"keep-alive", b"proxy-authenticate",
    b"proxy-authorization", b"te", b"trailer", b"transfer-encoding",
    b"upgrade", b"proxy-connection",
}
REENVIO_CLIENTE = {b"forwarded", b"x-forwarded-for", b"x-forwarded-host",
                   b"x-forwarded-proto", b"x-real-ip"}
METODOS = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]


def filtrar_cabeceras(cabeceras, solicitud: bool):
    """Conserva duplicados como Set-Cookie y elimina cabeceras de salto."""
    conexiones = set()
    for nombre, valor in cabeceras:
        if nombre.lower() == b"connection":
            conexiones.update(parte.strip().lower() for parte in valor.split(b","))
    excluir = HOP_BY_HOP | conexiones
    if solicitud:
        excluir |= REENVIO_CLIENTE | {b"host"}
    return [(nombre, valor) for nombre, valor in cabeceras
            if nombre.lower() not in excluir]


def crear_app(configuracion: Configuracion | None = None,
              transporte: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    config = configuracion or configurar()

    @asynccontextmanager
    async def ciclo_vida(aplicacion: FastAPI):
        timeout = httpx.Timeout(
            connect=config.timeout_conexion,
            read=config.timeout_lectura,
            write=config.timeout_lectura,
            pool=config.timeout_conexion,
        )
        async with httpx.AsyncClient(
            timeout=timeout, transport=transporte, trust_env=False,
            follow_redirects=False,
        ) as cliente:
            aplicacion.state.cliente = cliente
            yield

    app = FastAPI(
        title="UrbanCloud AI Gateway", docs_url=None, redoc_url=None,
        openapi_url=None, lifespan=ciclo_vida,
    )

    @app.get("/health")
    async def salud():
        return {"estado": "ok", "componente": "gateway", "version": VERSION,
                "upstream_verificado": False}

    async def reenviar(solicitud: Request):
        ruta = solicitud.scope.get("raw_path", b"/").decode("ascii")
        consulta = solicitud.scope.get("query_string", b"")
        usar_panel = solicitud.method == "GET" and ruta == "/panel/resumen"
        usar_configuracion = (ruta in {"/administracion/configuracion",
                                       "/administracion/institucion"}
                              and solicitud.method in {"GET", "PATCH"})
        usar_catalogos = (
            solicitud.method == "GET"
            and ruta in {"/catalogos", "/catalogos/", "/institucion"}
        )
        usar_notificaciones = (
            ruta == "/notificaciones"
            or ruta == "/notificaciones/leer-todas"
            or (ruta.startswith("/notificaciones/") and ruta.endswith("/leer"))
        )
        usar_auditoria = (
            ruta in {"/administracion/auditoria", "/administracion/auditoria/exportar"}
            and solicitud.method == "GET"
        )
        usar_suscripciones = (
            (solicitud.method == "GET" and ruta in {
                "/planes", "/suscripcion", "/suscripcion/funciones", "/suscripcion/pagos",
            })
            or (solicitud.method == "PATCH" and ruta == "/suscripcion")
            # Pagos: iniciar, verificar y el aviso que envía la pasarela (lo valida Suscripciones).
            or (solicitud.method == "POST" and ruta in {"/suscripcion/pagos", "/pagos/aviso"})
            or (solicitud.method == "POST" and re.fullmatch(
                r"/suscripcion/pagos/[0-9a-fA-F-]{36}/verificar", ruta
            ) is not None)
        )
        usar_exportacion = (
            solicitud.method == "GET"
            and ruta == "/administracion/incidencias/exportar"
        )
        usar_evidencias = (
            solicitud.method == "GET"
            and re.fullmatch(
                r"/incidencias/[0-9a-fA-F-]{36}/evidencias/[0-9a-fA-F-]{36}(/ver)?",
                ruta,
            ) is not None
        )
        usar_identidad = (
                (solicitud.method == "GET" and ruta in {
                    "/login", "/dashboard", "/sesion/csrf",
                })
                or (solicitud.method == "GET" and re.fullmatch(
                    r"/dashboard/(ciudadano|operador|supervisor|tecnico|administrador)", ruta
                ) is not None)
                or (solicitud.method == "POST" and ruta in {
                    "/registro", "/login", "/logout", "/auth/refresh",
                    "/sesion/validar", "/correo/verificacion/reenviar",
                    "/correo/verificar", "/clave/recuperacion/solicitar",
                    "/clave/recuperacion/confirmar", "/cuenta/cambiar-clave",
                    "/administracion/usuarios",
                })
                or (solicitud.method == "GET" and ruta == "/administracion/usuarios")
                or (solicitud.method == "PATCH" and re.fullmatch(
                    r"/administracion/usuarios/[0-9]+/(estado|clave)", ruta
                ) is not None)
        )
        ruta_evidencia = re.fullmatch(
            r"/incidencias/[0-9a-fA-F-]{36}/evidencias/[0-9a-fA-F-]{36}(/ver)?",
            ruta,
        ) is not None
        grupo_flujo = ruta.startswith(("/operacion/", "/supervision/", "/tecnico/"))
        usar_incidencias = (
            (ruta == "/incidencias" or ruta.startswith("/incidencias/"))
                 and not ruta_evidencia
                 or (solicitud.method == "POST" and grupo_flujo)
        )
        usar_flujo = (
            solicitud.method == "GET" and grupo_flujo
        )
        if usar_panel:
            origen = config.flujo_url
        elif usar_configuracion:
            origen = config.catalogos_url
        elif usar_identidad:
            origen = config.identidad_url
        elif ruta_evidencia:
            origen = config.evidencias_url
        elif usar_incidencias:
            origen = config.incidencias_url
        elif usar_flujo or usar_exportacion:
            origen = config.flujo_url
        elif usar_suscripciones:
            origen = config.suscripciones_url
        elif usar_catalogos:
            origen = config.catalogos_url
        elif usar_notificaciones:
            origen = config.notificaciones_url
        elif usar_auditoria:
            origen = config.auditoria_url
        else:
            return JSONResponse(status_code=404,
                                content={"mensaje": "No encontramos lo que buscas."})
        destino = f"{origen}{ruta}"
        if consulta:
            destino += "?" + consulta.decode("ascii")
        cabeceras = filtrar_cabeceras(solicitud.headers.raw, solicitud=True)
        cliente = solicitud.app.state.cliente

        try:
            # Construir cada petici�n sin el cookie jar compartido del AsyncClient.
            # De otro modo, una cookie recibida de un usuario podr�a enviarse al siguiente.
            peticion = httpx.Request(
                solicitud.method, destino, headers=cabeceras,
                content=solicitud.stream(),
            )
            respuesta = await cliente.send(peticion, stream=True)
        except httpx.TimeoutException:
            registro.warning("Timeout del upstream: %s %s", solicitud.method, ruta)
            return JSONResponse(status_code=504,
                                content={"mensaje": "El servidor tardó demasiado en responder."})
        except httpx.RequestError:
            registro.warning("Upstream no disponible: %s %s", solicitud.method, ruta)
            return JSONResponse(status_code=503,
                                content={"mensaje": "El servidor no está disponible."})

        async def cuerpo():
            try:
                async for segmento in respuesta.aiter_raw():
                    yield segmento
            finally:
                await respuesta.aclose()

        salida = StreamingResponse(cuerpo(), status_code=respuesta.status_code)
        salida.raw_headers = filtrar_cabeceras(respuesta.headers.raw, solicitud=False)
        return salida

    app.add_api_route("/", reenviar, methods=METODOS, include_in_schema=False)
    app.add_api_route("/{ruta:path}", reenviar, methods=METODOS,
                      include_in_schema=False)
    return app


app = crear_app()
