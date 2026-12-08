"""Consulta al servicio de suscripciones: límites y funciones del plan vigente."""

import logging
import time

import httpx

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


def limite_cuentas_internas() -> int | None:
    """Tope de cuentas internas activas; None significa que no hay un límite que aplicar."""
    plan = plan_actual()
    if plan is None:
        return None
    return plan["plan"]["limites"].get("cuentas_internas")
