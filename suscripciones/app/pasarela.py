"""Adaptador de Mercado Pago (Checkout Pro). Es el único punto que conoce a la pasarela."""

import hashlib
import hmac
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import httpx

from .configuracion import Configuracion, es_local

ESPERA = 10
ID_DE_PAGO = re.compile(r"[0-9]{1,30}")
ZONA = timezone(timedelta(hours=-5))  # Lima
# El efectivo se paga días después y se saltaría el vencimiento del enlace.
SIN_EFECTIVO = [{"id": "ticket"}, {"id": "atm"}]


class ErrorPasarela(Exception):
    """La pasarela no respondió o respondió algo que no se puede usar."""


class MercadoPago:
    def __init__(self, cliente: httpx.AsyncClient, config: Configuracion):
        self._cliente = cliente
        self._config = config

    async def _pedir(self, metodo: str, ruta: str, **opciones) -> httpx.Response:
        try:
            return await self._cliente.request(
                metodo, self._config.mp_api + ruta, timeout=ESPERA,
                headers={"Authorization": f"Bearer {self._config.mp_token}"}, **opciones)
        except httpx.RequestError as error:
            raise ErrorPasarela(type(error).__name__) from None

    @staticmethod
    def _cuerpo(respuesta: httpx.Response) -> dict:
        if respuesta.status_code not in (200, 201):
            raise ErrorPasarela(f"respuesta {respuesta.status_code}")
        try:
            cuerpo = respuesta.json()
        except ValueError:
            raise ErrorPasarela("respuesta ilegible") from None
        if not isinstance(cuerpo, dict):
            raise ErrorPasarela("respuesta inesperada")
        return cuerpo

    async def crear_cobro(self, referencia: str, titulo: str, monto: float,
                          moneda: str) -> tuple[str, str]:
        """Crea la preferencia y devuelve su identificador y la página donde se paga."""
        regreso = f"{self._config.url_publica}/administrador/plan?pago={referencia}"
        ahora = datetime.now(ZONA)
        datos = {
            "expires": True,
            "expiration_date_from": (ahora - timedelta(minutes=1)).isoformat(timespec="milliseconds"),
            "expiration_date_to": (ahora + timedelta(minutes=self._config.minutos_enlace)
                                   ).isoformat(timespec="milliseconds"),
            "payment_methods": {"excluded_payment_types": SIN_EFECTIVO},
            "items": [{"id": referencia, "title": titulo, "quantity": 1,
                       "currency_id": moneda, "unit_price": monto}],
            "external_reference": referencia,
            "back_urls": {"success": regreso, "failure": regreso, "pending": regreso},
        }
        # El regreso automático solo se admite con HTTPS.
        if regreso.startswith("https://"):
            datos["auto_return"] = "approved"
        cuerpo = self._cuerpo(await self._pedir("POST", "/checkout/preferences", json=datos))
        identificador, destino = cuerpo.get("id"), cuerpo.get("init_point")
        if not identificador or not isinstance(destino, str):
            raise ErrorPasarela("preferencia incompleta")
        simulador = es_local(self._config.mp_api) and es_local(destino)
        if urlsplit(destino).scheme != "https" and not simulador:
            raise ErrorPasarela("dirección de pago no segura")
        return str(identificador), destino

    async def consultar(self, pago_externo_id: str) -> dict | None:
        """Datos de un pago; None si el identificador no existe."""
        if not ID_DE_PAGO.fullmatch(pago_externo_id):
            return None
        respuesta = await self._pedir("GET", f"/v1/payments/{pago_externo_id}")
        if respuesta.status_code == 404:
            return None
        return self._cuerpo(respuesta)

    async def buscar(self, referencia: str) -> list[dict]:
        """Intentos de pago de una referencia, del más reciente al más antiguo."""
        cuerpo = self._cuerpo(await self._pedir("GET", "/v1/payments/search", params={
            "external_reference": referencia, "sort": "date_created", "criteria": "desc"}))
        return [pago for pago in cuerpo.get("results") or [] if isinstance(pago, dict)]

    def firma_valida(self, firma: str, id_solicitud: str, data_id: str) -> bool:
        """Comprueba la cabecera x-signature (ts=...,v1=...) de un aviso."""
        if not self._config.mp_secreto:
            return False
        partes = dict(parte.strip().split("=", 1)
                      for parte in firma.split(",") if "=" in parte)
        marca, recibida = partes.get("ts", ""), partes.get("v1", "")
        if not marca or not recibida:
            return False
        texto = "".join(f"{nombre}:{valor};" for nombre, valor in (
            ("id", data_id.lower()), ("request-id", id_solicitud), ("ts", marca)) if valor)
        esperada = hmac.new(self._config.mp_secreto.encode(), texto.encode(),
                            hashlib.sha256).hexdigest()
        return hmac.compare_digest(esperada.encode(), recibida.encode())
