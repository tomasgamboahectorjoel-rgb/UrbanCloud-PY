"""API de Identidad y Usuarios compatible con el monolito actual."""

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader

from app.api import autenticacion, usuarios
from app.configuracion.ajustes import ajustes
from app.configuracion.base import sesion_bd
from app.seguridad.sesiones import (
    csrf_valido, resumen_usuario, token_csrf, usuario_actual,
)


def crear_app() -> FastAPI:
    config = ajustes()
    app = FastAPI(
        title="UrbanCloud AI - Identidad y Usuarios", version="0.1.0",
        dependencies=[Depends(APIKeyHeader(name="X-CSRF-TOKEN", auto_error=False))],
        docs_url="/docs" if config.docs_visibles else None,
        redoc_url="/redoc" if config.docs_visibles else None,
        openapi_url="/openapi.json" if config.docs_visibles else None,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[origen.strip() for origen in config.frontend_origin.split(",")
                       if origen.strip()],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["Content-Type", "Accept", "X-CSRF-TOKEN"],
    )

    @app.middleware("http")
    async def proteger_mutaciones(request: Request, siguiente):
        if request.method in {"POST", "PATCH", "PUT", "DELETE"} and not csrf_valido(
            request.cookies.get("uc_csrf"), request.headers.get("X-CSRF-TOKEN")
        ):
            return JSONResponse(status_code=419,
                                content={"mensaje": "Solicitud no válida. Actualiza la página."})
        return await siguiente(request)

    @app.exception_handler(HTTPException)
    async def error_http(_request: Request, error: HTTPException):
        return JSONResponse(status_code=error.status_code,
                            content={"mensaje": str(error.detail)})

    @app.exception_handler(RequestValidationError)
    async def error_validacion(_request: Request, error: RequestValidationError):
        errores = {}
        for item in error.errors():
            campo = ".".join(str(parte) for parte in item["loc"]
                             if parte not in {"body", "query"})
            mensaje = (
                "La contraseña debe tener al menos 8 caracteres."
                if campo == "password" and item["type"] == "string_too_short"
                else "Revisa el valor de este campo."
            )
            errores.setdefault(campo or "datos", []).append(mensaje)
        return JSONResponse(status_code=422, content={
            "mensaje": "Revisa los datos ingresados.", "errors": errores,
        })

    @app.get("/health", tags=["Operación"])
    def salud():
        return {"estado": "ok", "componente": "identidad",
                "base_verificada": False}

    @app.get("/sesion/csrf", tags=["Sesión"])
    def csrf(respuesta: Response):
        token = token_csrf()
        respuesta.set_cookie(
            "uc_csrf", token, max_age=7 * 24 * 3600, httponly=True,
            secure=config.secure_cookies, samesite=config.cookie_samesite, path="/",
        )
        return {"token": token}

    @app.post("/sesion/validar", tags=["Sesión"])
    def validar_sesion(usuario=Depends(usuario_actual), db=Depends(sesion_bd)):
        return {"usuario": resumen_usuario(db, usuario)}

    app.include_router(autenticacion.router, tags=["Autenticación"])
    app.include_router(usuarios.router, tags=["Usuarios"])
    return app


app = crear_app()
