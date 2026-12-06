"""Despachador por polling. Ejecutar como proceso persistente separado."""

import argparse
import logging
import time
from datetime import timedelta
from urllib.parse import urlsplit

import httpx
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.configuracion.ajustes import ajustes
from app.configuracion.base import motor
from app.modelos.dominio import EventoOutbox, ahora

registro = logging.getLogger(__name__)
MAX_INTENTOS = 5


def _url_destino(destino: str) -> str:
    config = ajustes()
    origenes = {
        "notificaciones": config.notificaciones_interna_url,
        "auditoria": config.auditoria_interna_url,
    }
    origen = origenes.get(destino, "")
    partes = urlsplit(origen)
    if partes.scheme not in {"http", "https"} or not partes.hostname or any(
        (partes.username, partes.password, partes.path, partes.query, partes.fragment)
    ):
        raise ValueError("El destino interno debe ser un origen HTTP(S) fijo.")
    return origen.rstrip("/") + "/interno/eventos"


def reclamar_evento(fabrica) -> dict | None:
    with fabrica() as db:
        consulta = (
            select(EventoOutbox)
            .where(
                EventoOutbox.proximo_intento <= ahora(),
                EventoOutbox.intentos < MAX_INTENTOS,
                EventoOutbox.estado.in_(("pendiente", "procesando")),
            )
            .order_by(EventoOutbox.created_at, EventoOutbox.id)
            .limit(1)
        )
        if db.bind.dialect.name == "postgresql":
            consulta = consulta.with_for_update(skip_locked=True)
        evento = db.scalar(consulta)
        if evento is None:
            return None
        evento.estado = "procesando"
        evento.proximo_intento = ahora() + timedelta(seconds=60)
        db.commit()
        return {
            "id": evento.id,
            "destino": evento.destino,
            "tipo": evento.tipo,
            "version": evento.version,
            "carga": evento.carga,
        }


def despachar_una(fabrica, cliente: httpx.Client) -> bool:
    evento = reclamar_evento(fabrica)
    if evento is None:
        return False
    exito = False
    error = "respuesta_no_exitosa"
    try:
        if not ajustes().eventos_token:
            raise ValueError("EVENTOS_TOKEN ausente")
        respuesta = cliente.post(
            _url_destino(evento["destino"]),
            json={
                "id_evento": str(evento["id"]),
                "tipo": evento["tipo"],
                "version": evento["version"],
                "carga": evento["carga"],
            },
            headers={"X-Evento-Token": ajustes().eventos_token},
        )
        exito = respuesta.status_code == 200
        error = f"http_{respuesta.status_code}"
    except (httpx.RequestError, ValueError) as fallo:
        error = type(fallo).__name__
    with fabrica() as db:
        fila = db.get(EventoOutbox, evento["id"])
        if exito:
            fila.estado = "entregado"
            fila.ultimo_error = None
        else:
            fila.intentos += 1
            fila.estado = "error" if fila.intentos >= MAX_INTENTOS else "pendiente"
            fila.proximo_intento = ahora() + timedelta(
                seconds=min(300, 2 ** fila.intentos),
            )
            fila.ultimo_error = error
            registro.warning("Evento %s: entrega pendiente (%s).", fila.id, error)
        db.commit()
    return True


def estado_cola(fabrica) -> dict[str, int]:
    with fabrica() as db:
        return {
            estado: db.scalar(
                select(func.count()).select_from(EventoOutbox)
                .where(EventoOutbox.estado == estado)
            ) or 0
            for estado in ("pendiente", "procesando", "entregado", "error")
        }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--una-vez", action="store_true")
    args = parser.parse_args()
    if not ajustes().eventos_asincronos or not ajustes().eventos_token:
        raise SystemExit("Configura EVENTOS_ASINCRONOS=true y EVENTOS_TOKEN.")
    from sqlalchemy.orm import sessionmaker

    fabrica = sessionmaker(bind=motor(), expire_on_commit=False)
    with httpx.Client(timeout=10, trust_env=False, follow_redirects=False) as cliente:
        while True:
            hubo_evento = despachar_una(fabrica, cliente)
            if args.una_vez:
                print(estado_cola(fabrica))
                return
            if not hubo_evento:
                time.sleep(2)


if __name__ == "__main__":
    main()
