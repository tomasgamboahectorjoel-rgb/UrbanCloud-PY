"""Esquemas OpenAPI compatibles con GET /catalogos del monolito."""

from pydantic import BaseModel


class Elemento(BaseModel):
    id: int
    nombre: str


class Prioridad(Elemento):
    nivel: int


class Catalogos(BaseModel):
    distritos: list[Elemento]
    categorias: list[Elemento]
    prioridades: list[Prioridad]
    areas: list[Elemento]
    estados: list[Elemento]
    roles: list[Elemento]
