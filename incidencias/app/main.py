"""Servicio de Fase 6 con contratos públicos compatibles."""

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader

from app.api import ciudadano, evidencias_internas, operacion, supervision, tecnico
from app.configuracion.ajustes import ajustes
from app.seguridad.sesiones import csrf_valido
from app.eventos import outbox as _outbox  # captura transaccional opcional


def crear_app() -> FastAPI:
    config = ajustes()
    api = FastAPI(
        title="UrbanCloud AI - Incidencias", version="0.1.0",
        dependencies=[Depends(APIKeyHeader(name="X-CSRF-TOKEN", auto_error=False))],
        docs_url="/docs" if config.docs_visibles else None,
        redoc_url="/redoc" if config.docs_visibles else None,
        openapi_url="/openapi.json" if config.docs_visibles else None,
    )
    api.add_middleware(
        CORSMiddleware,
        allow_origins=[v.strip() for v in config.frontend_origin.split(",") if v.strip()],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["Content-Type", "Accept", "X-CSRF-TOKEN"],
    )

    @api.middleware("http")
    async def proteger_mutaciones(request: Request, siguiente):
        if request.method in {"POST", "PATCH", "PUT", "DELETE"} and not csrf_valido(
            request.cookies.get("uc_csrf"), request.headers.get("X-CSRF-TOKEN")
        ):
            return JSONResponse(status_code=419, content={
                "mensaje": "Solicitud no válida. Actualiza la página.",
            })
        return await siguiente(request)

    @api.exception_handler(HTTPException)
    async def error_http(_request: Request, error: HTTPException):
        return JSONResponse(status_code=error.status_code,
                            content=error.detail if isinstance(error.detail, dict) else {"mensaje": str(error.detail)})

    @api.exception_handler(RequestValidationError)
    async def error_validacion(_request: Request, error: RequestValidationError):
        errores = {}
        for item in error.errors():
            campo = ".".join(str(parte) for parte in item["loc"]
                             if parte not in {"body", "query"})
            errores.setdefault(campo or "datos", []).append(item["msg"])
        return JSONResponse(status_code=422, content={
            "mensaje": "Revisa los datos ingresados.", "errors": errores,
        })

    @api.get("/health", tags=["Operación"])
    def salud():
        return {"estado": "ok", "componente": "incidencias",
                "base_verificada": False}

    # Ciudadano completo; las rutas de flujo mutantes comparten este escritor.
    api.include_router(ciudadano.router, tags=["Incidencias"])
    seleccionadas = APIRouter()
    for router in (operacion.router, supervision.router, tecnico.router):
        for route in router.routes:
            if "POST" in route.methods:
                seleccionadas.routes.append(route)
    api.include_router(seleccionadas)
    api.include_router(evidencias_internas.router)

    return api


app = crear_app()
