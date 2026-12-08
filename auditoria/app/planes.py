"""Consulta al servicio de suscripciones: ¿el plan vigente incluye una función?

Se pregunta por la función, nunca por el nombre del plan; así cambiar qué plan incluye
qué es un cambio de datos en suscripciones y no de código aquí.
"""

import logging
import time

import httpx
from fastapi import HTTPException

registro = logging.getLogger(__name__)
VIGENCIA_CACHE = 30.0   # segundos que se reutiliza una respuesta


class ConsultaPlan:
    def __init__(self, url: str, token: str, transporte: httpx.AsyncBaseTransport | None = None):
        self.url = url.rstrip("/")
        self.token = token
        self._transporte = transporte
        self._momento = 0.0
        self._datos: dict | None = None

    async def plan(self) -> dict | None:
        """Plan vigente; si el servicio falla se reutiliza la última respuesta buena."""
        ahora = time.monotonic()
        if self._datos is not None and ahora - self._momento < VIGENCIA_CACHE:
            return self._datos
        try:
            async with httpx.AsyncClient(timeout=3, trust_env=False, follow_redirects=False,
                                         transport=self._transporte) as cliente:
                respuesta = await cliente.get(self.url + "/interno/plan",
                                              headers={"X-Evento-Token": self.token})
            respuesta.raise_for_status()
            self._datos, self._momento = respuesta.json(), ahora
        except (httpx.HTTPError, ValueError):
            registro.warning("No se pudo consultar el plan; se usa la última respuesta conocida.")
        return self._datos

    async def exigir_funcion(self, nombre: str) -> None:
        """Lanza 403 si el plan no incluye la función; 503 si no se pudo conocer el plan.

        Sin SUSCRIPCIONES_URL el módulo de planes está desactivado y nada se restringe.
        """
        if not self.url:
            return
        plan = await self.plan()
        if plan is None:
            raise HTTPException(503, "No se pudo verificar tu plan en este momento. Inténtalo de nuevo.")
        if not plan["plan"].get("funciones", {}).get(nombre):
            raise HTTPException(403, "Tu plan actual no incluye esta función. Mejora tu plan para usarla.")
