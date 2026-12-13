"""Adaptador de Mercado Pago (Checkout Pro con la API de Orders). Es el único punto que conoce a la pasarela."""

import hashlib
import hmac
import re
from urllib.parse import urlsplit

import httpx

from .configuracion import Configuracion, es_local

ESPERA = 10
# Anular un enlace anterior no debe retrasar la compra nueva.
ESPERA_ANULAR = 4
ID_DE_ORDEN = re.compile(r"ORD[A-Z0-9]{1,37}")
# El efectivo se paga días después y se saltaría el vencimiento del enlace. Excluirlo solo por
# tipo no basta: en Perú «Banca y agentes» sigue apareciendo si no se excluyen los medios.
# Sin cuotas: cada periodo se paga de una vez.
MEDIOS_DE_PAGO = {"not_allowed_types": ["ticket", "atm"],
                  "not_allowed_ids": ["pagoefectivo_atm", "paycash"],
                  "max_installments": 1}
# Estados de un pago de la orden que ya no terminarán en cobro.
SIN_COBRO = {"failed", "rejected", "canceled", "cancelled", "expired", "refunded", "charged_back"}


class ErrorPasarela(Exception):
    """La pasarela no respondió o respondió algo que no se puede usar."""


class MercadoPago:
    def __init__(self, cliente: httpx.AsyncClient, config: Configuracion):
        self._cliente = cliente
        self._config = config

    async def _pedir(self, metodo: str, ruta: str, cabeceras: dict | None = None,
                     espera: float = ESPERA, **opciones) -> httpx.Response:
        try:
            return await self._cliente.request(
                metodo, self._config.mp_api + ruta, timeout=espera,
                headers={"Authorization": f"Bearer {self._config.mp_token}", **(cabeceras or {})},
                **opciones)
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

    async def crear_cobro(self, referencia: str, titulo: str, monto: float) -> tuple[str, str]:
        """Crea la orden y devuelve su identificador y la página donde se paga.

        La moneda la fija el país de la cuenta vendedora; se comprueba al confirmar el pago.
        """
        regreso = f"{self._config.url_publica}/administrador/plan?pago={referencia}"
        enlaces = {"success_url": regreso, "failure_url": regreso, "pending_url": regreso}
        # El regreso automático solo se admite con HTTPS.
        if regreso.startswith("https://"):
            enlaces["auto_return"] = "approved"
        importe = f"{monto:.2f}"
        datos = {
            "type": "online",
            "processing_mode": "manual",
            "total_amount": importe,
            "external_reference": referencia,
            "expiration_time": f"PT{self._config.minutos_enlace}M",
            "items": [{"title": titulo, "quantity": 1, "unit_price": importe}],
            "config": {"online": enlaces,
                       "payment_method": MEDIOS_DE_PAGO},
        }
        cuerpo = self._cuerpo(await self._pedir(
            "POST", "/v1/orders", {"X-Idempotency-Key": referencia}, json=datos))
        identificador, destino = cuerpo.get("id"), cuerpo.get("checkout_url")
        if not (isinstance(identificador, str) and ID_DE_ORDEN.fullmatch(identificador)
                and isinstance(destino, str)):
            raise ErrorPasarela("orden incompleta")
        simulador = es_local(self._config.mp_api) and es_local(destino)
        if urlsplit(destino).scheme != "https" and not simulador:
            raise ErrorPasarela("dirección de pago no segura")
        return identificador, destino

    async def anular(self, orden_id: str) -> bool:
        """Cierra un enlace sin pagar. False si no se pudo (por ejemplo, ya está pagado)."""
        if not ID_DE_ORDEN.fullmatch(orden_id):
            return False
        try:
            respuesta = await self._pedir("POST", f"/v1/orders/{orden_id}/cancel",
                                          {"X-Idempotency-Key": f"anular-{orden_id}"}, ESPERA_ANULAR)
        except ErrorPasarela:
            return False
        return respuesta.status_code == 200

    async def consultar(self, orden_id: str) -> dict | None:
        """La orden: su referencia y sus pagos. None si el identificador no existe."""
        if not ID_DE_ORDEN.fullmatch(orden_id):
            return None
        respuesta = await self._pedir("GET", f"/v1/orders/{orden_id}")
        if respuesta.status_code == 404:
            return None
        orden = self._cuerpo(respuesta)
        transacciones = orden.get("transactions")
        pagos = transacciones.get("payments") if isinstance(transacciones, dict) else None
        return {"referencia": str(orden.get("external_reference")),
                "pagos": [self._pago(orden, pago) for pago in pagos
                          if isinstance(pago, dict)] if isinstance(pagos, list) else []}

    @staticmethod
    def _pago(orden: dict, pago: dict) -> dict:
        """Un pago de la orden, con los nombres que entiende el resto del servicio."""
        estado = str(pago.get("status"))
        aprobado = estado == "processed"
        medio = pago.get("payment_method")
        return {
            "id": pago.get("id"),
            "status": "approved" if aprobado else "rejected" if estado in SIN_COBRO else "pending",
            "status_detail": pago.get("status_detail"),
            # Con qué se pagó, para la constancia: «credit_card:master», «debit_card:yape»…
            "medio": f"{medio.get('type')}:{medio.get('id')}" if isinstance(medio, dict) else None,
            "external_reference": orden.get("external_reference"),
            "currency_id": orden.get("currency"),
            # En un pago no cobrado «paid_amount» vale cero: se compara lo pedido.
            "transaction_amount": (aprobado and pago.get("paid_amount")) or pago.get("amount"),
        }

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
