"""Consulta al servicio de suscripciones: ¿el plan vigente incluye una función?

Se pregunta por la función, nunca por el nombre del plan; así cambiar qué plan incluye
qué es un cambio de datos en suscripciones y no de código aquí.
"""

import logging
import time

import httpx
from fastapi import HTTPException

from app.configuracion.ajustes import ajustes

registro = logging.getLogger(__name__)
VIGENCIA_CACHE = 30.0   # segundos que se reutiliza una respuesta
_TRANSPORTE: httpx.BaseTransport | None = None   # solo lo cambian las pruebas
_cache: dict = {"momento": 0.0, "datos": None}


def olvidar() -> None:
    _cache.update(momento=0.0, datos=None)


def plan_actual() -> dict | None:
    """Plan vigente, o None si no hay servicio configurado o nunca respondió.

    Si el servicio falla se reutiliza la última respuesta buena, sea cual sea su edad.
    """
    config = ajustes()
    if not config.suscripciones_url:
        return None
    ahora = time.monotonic()
    if _cache["datos"] is not None and ahora - _cache["momento"] < VIGENCIA_CACHE:
        return _cache["datos"]
    try:
        with httpx.Client(timeout=3, trust_env=False, follow_redirects=False,
                          transport=_TRANSPORTE) as cliente:
            respuesta = cliente.get(config.suscripciones_url.rstrip("/") + "/interno/plan",
                                    headers={"X-Evento-Token": config.eventos_token})
        respuesta.raise_for_status()
        _cache.update(momento=ahora, datos=respuesta.json())
    except (httpx.HTTPError, ValueError):
        registro.warning("No se pudo consultar el plan; se usa la última respuesta conocida.")
    return _cache["datos"]


def exigir_funcion(nombre: str) -> None:
    """Lanza 403 si el plan no incluye la función; 503 si no se pudo conocer el plan.

    Sin SUSCRIPCIONES_URL el módulo de planes está desactivado y nada se restringe.
    """
    if not ajustes().suscripciones_url:
        return
    plan = plan_actual()
    if plan is None:
        raise HTTPException(503, "No se pudo verificar tu plan en este momento. Inténtalo de nuevo.")
    if not plan["plan"].get("funciones", {}).get(nombre):
        raise HTTPException(403, "Tu plan actual no incluye esta función. Mejora tu plan para usarla.")
