"""Adaptador de Mercado Pago (Checkout Pro con la API de Orders). Es el único punto que conoce a la pasarela."""

import hashlib
import hmac
import logging
import re
from urllib.parse import urlsplit

import httpx

from .configuracion import Configuracion, es_local

registro = logging.getLogger(__name__)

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
# Nombre que ve el pagador en el resumen de su tarjeta (la pasarela admite pocos caracteres).
NOMBRE_EN_TARJETA = "URBANCLOUD AI"
# Rubro del ítem: se cobra un servicio de software por suscripción.
CATEGORIA = "services"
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

    def _pagador(self, comprador: dict | None) -> dict | None:
        """Datos de quien paga, para que la pasarela valide el cobro. Sin correo no se envía nada."""
        comprador = comprador or {}
        correo = self._config.mp_correo_comprador or str(comprador.get("correo") or "").strip()
        if not correo:
            return None
        pagador = {"email": correo}
        partes = str(comprador.get("nombre") or "").split()
        if partes:
            pagador["first_name"] = partes[0]
            if len(partes) > 1:
                pagador["last_name"] = " ".join(partes[1:])
        return pagador

    async def crear_cobro(self, referencia: str, titulo: str, monto: float,
                          comprador: dict | None = None,
                          detalle: dict | None = None) -> tuple[str, str]:
        """Crea la orden y devuelve su identificador y la página donde se paga.

        La moneda la fija el país de la cuenta vendedora; se comprueba al confirmar el pago.
        La orden lleva los datos del comprador y del ítem que la pasarela usa contra el fraude;
        si los rechazara, se repite con el cuerpo mínimo para no dejar a nadie sin poder pagar.
        """
        regreso = f"{self._config.url_publica}/administrador/plan?pago={referencia}"
        enlaces = {"success_url": regreso, "failure_url": regreso, "pending_url": regreso}
        # El regreso automático solo se admite con HTTPS.
        if regreso.startswith("https://"):
            enlaces["auto_return"] = "approved"
        importe = f"{monto:.2f}"
        minimo = {
            "type": "online",
            "processing_mode": "manual",
            "total_amount": importe,
            "external_reference": referencia,
            "expiration_time": f"PT{self._config.minutos_enlace}M",
            "items": [{"title": titulo, "quantity": 1, "unit_price": importe}],
            "config": {"online": enlaces,
                       "payment_method": MEDIOS_DE_PAGO},
        }
        detalle = detalle or {}
        articulo = {**minimo["items"][0], "category_id": CATEGORIA}
        if detalle.get("descripcion"):
            articulo["description"] = detalle["descripcion"]
        if detalle.get("codigo"):
            articulo["external_code"] = detalle["codigo"]
        completo = {**minimo, "items": [articulo],
                    "config": {**minimo["config"], "statement_descriptor": NOMBRE_EN_TARJETA}}
        pagador = self._pagador(comprador)
        if pagador:
            completo["payer"] = pagador
        try:
            cuerpo = self._cuerpo(await self._pedir(
                "POST", "/v1/orders", {"X-Idempotency-Key": referencia}, json=completo))
        except ErrorPasarela as error:
            if str(error) not in {"respuesta 400", "respuesta 422"}:
                raise
            registro.warning("La pasarela rechazó los datos adicionales de la orden (%s); "
                             "se repite con el cuerpo mínimo.", error)
            cuerpo = self._cuerpo(await self._pedir(
                "POST", "/v1/orders", {"X-Idempotency-Key": f"{referencia}-minimo"}, json=minimo))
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
