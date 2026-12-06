"""Los cinco perfiles obtienen el contrato del panel desde Flujo."""

import pytest

from test_servicio import actor, entorno


@pytest.mark.parametrize(("nombre", "campos"), [
    ("ana", {"total", "seguidas", "resueltas", "recientes", "no_leidas"}),
    ("operador", {"abiertas", "pendientes", "prioridad_alta", "cerradas",
                  "umbral_ia", "confianza_baja", "por_categoria", "no_leidas"}),
    ("supervisor", {"abiertas", "proximas_vencer", "sin_responsable",
                    "cerradas", "carga_por_area", "no_leidas"}),
    ("tecnico", {"activas", "anteriores", "impedidas", "no_leidas"}),
    ("admin", {"perfiles", "categorias", "categorias_activas", "umbral_ia",
               "auditorias", "no_leidas"}),
])
def test_resumen_compatible_por_rol(entorno, nombre, campos):
    cliente, _, usuarios, sesiones, _ = entorno
    assert cliente.get("/panel/resumen").status_code == 401
    actor(cliente, nombre, usuarios, sesiones)
    respuesta = cliente.get("/panel/resumen")
    assert respuesta.status_code == 200
    assert set(respuesta.json()) == campos
