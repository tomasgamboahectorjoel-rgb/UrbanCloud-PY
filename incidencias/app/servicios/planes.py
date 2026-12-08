"""Consulta al servicio de suscripciones: modelo de IA, distritos habilitados y uso del mes.

Nunca bloquea a un ciudadano por un fallo de planes: sin servicio configurado o sin
respuesta conocida se aplica el comportamiento de siempre (sin límites y modelo básico).
"""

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


def _cliente() -> httpx.Client:
    return httpx.Client(timeout=3, trust_env=False, follow_redirects=False,
                        transport=_TRANSPORTE)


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
        with _cliente() as cliente:
            respuesta = cliente.get(config.suscripciones_url.rstrip("/") + "/interno/plan",
                                    headers={"X-Evento-Token": config.eventos_token})
        respuesta.raise_for_status()
        _cache.update(momento=ahora, datos=respuesta.json())
    except (httpx.HTTPError, ValueError):
        registro.warning("No se pudo consultar el plan; se usa la última respuesta conocida.")
    return _cache["datos"]


def nivel_ia() -> str | None:
    """Nivel del modelo de IA del plan (basico, intermedio, avanzado); None si no se conoce."""
    plan = plan_actual()
    return plan["plan"].get("nivel_ia") if plan else None


def distrito_habilitado(distrito_id: int) -> bool:
    """True si el plan permite recibir reportes del distrito (o si no se conoce el plan)."""
    plan = plan_actual()
    if plan is None:
        return True
    return distrito_id in plan.get("distritos_habilitados", [])


def registrar_uso() -> None:
    """Suma un reporte analizado al contador del mes; si falla solo se deja constancia."""
    config = ajustes()
    if not config.suscripciones_url:
        return
    try:
        with _cliente() as cliente:
            cliente.post(config.suscripciones_url.rstrip("/") + "/interno/uso",
                         json={"cantidad": 1},
                         headers={"X-Evento-Token": config.eventos_token})
    except httpx.HTTPError:
        registro.warning("No se pudo registrar el uso mensual en suscripciones.")
