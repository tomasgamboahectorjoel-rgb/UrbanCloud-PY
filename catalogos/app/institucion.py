"""Datos de la institución que usa la plataforma: identidad, contacto y constancia.

Se guardan como claves INSTITUCION_* en la tabla de configuración del sistema. La lectura
usa valores por defecto si una clave aún no existe; la escritura exige que existan todas.
"""

import re
from datetime import datetime, timezone

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import Engine, select, update

from .configuraciones import ajustes, auditorias

PREFIJO = "INSTITUCION_"

# Lo que se muestra mientras la institución no haya escrito su propio texto.
VALORES_INICIALES = {
    "nombre": "Municipalidad Distrital de Nuevo Chimbote",
    "nombre_corto": "Nuevo Chimbote",
    "correo": "urbancloudai@gmail.com",
    "telefono": "",
    "direccion": "",
}

DESCRIPCIONES = {
    "nombre": "Nombre oficial de la institución",
    "nombre_corto": "Nombre corto que se muestra en pantallas y mensajes",
    "correo": "Correo de contacto y de consultas de privacidad",
    "telefono": "Teléfono de atención",
    "direccion": "Dirección de atención",
}

_CORREO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


class InstitucionNueva(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    nombre: str = Field(min_length=3, max_length=120)
    nombre_corto: str = Field(min_length=2, max_length=60)
    correo: str = Field(min_length=5, max_length=120)
    telefono: str = Field(max_length=40)
    direccion: str = Field(max_length=160)

    @field_validator("*")
    @classmethod
    def _sin_control(cls, valor: str) -> str:
        if _CONTROL.search(valor):
            raise ValueError("No se permiten saltos de línea ni caracteres de control.")
        return valor

    @field_validator("correo")
    @classmethod
    def _correo(cls, valor: str) -> str:
        if not _CORREO.match(valor):
            raise ValueError("Escribe un correo válido.")
        return valor


def _clave(campo: str) -> str:
    return PREFIJO + campo.upper()


def leer(motor: Engine) -> dict:
    with motor.connect() as conexion:
        filas = dict(conexion.execute(select(ajustes.c.clave, ajustes.c.valor).where(
            ajustes.c.clave.startswith(PREFIJO, autoescape=True)
        )).all())
    return {campo: filas.get(_clave(campo), defecto)
            for campo, defecto in VALORES_INICIALES.items()}


def guardar(motor: Engine, actor_id: int, datos: InstitucionNueva) -> dict:
    nuevos = {_clave(campo): valor for campo, valor in datos.model_dump().items()}
    with motor.begin() as conexion:
        consulta = select(ajustes.c.clave, ajustes.c.valor).where(
            ajustes.c.clave.in_(nuevos)
        )
        if motor.dialect.name == "postgresql":
            consulta = consulta.with_for_update()
        anteriores = dict(conexion.execute(consulta).all())
        if set(anteriores) != set(nuevos):
            raise HTTPException(503, "La configuración de la institución está incompleta.")

        cambios = {clave: valor for clave, valor in nuevos.items()
                   if anteriores[clave] != valor}
        for clave, valor in cambios.items():
            conexion.execute(update(ajustes).where(
                ajustes.c.clave == clave
            ).values(valor=valor))
        if cambios:
            conexion.execute(auditorias.insert().values(
                usuario_id=actor_id,
                accion="institucion_actualizada",
                entidad="institucion",
                valores_anteriores={c[len(PREFIJO):].lower(): anteriores[c] for c in cambios},
                valores_nuevos={c[len(PREFIJO):].lower(): v for c, v in cambios.items()},
                created_at=datetime.now(timezone.utc),
            ))
    return leer(motor)
