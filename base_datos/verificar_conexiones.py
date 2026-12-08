"""Verificación de solo lectura de las siete conexiones de la base nueva.

No imprime contraseñas ni modifica datos. Ejecutar desde la raíz del repositorio.
"""
from pathlib import Path
from urllib.parse import unquote, urlsplit

import psycopg
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
ROLES = {
    "UC_IDENTIDAD_DATABASE_URL": ("uc_identidad_app", "uc_identidad.usuarios"),
    "UC_CATALOGOS_DATABASE_URL": ("uc_catalogos_app", "uc_catalogos.roles"),
    "UC_INCIDENCIAS_DATABASE_URL": ("uc_incidencias_app", "uc_incidencias.incidencias"),
    "UC_FLUJO_DATABASE_URL": ("uc_flujo_ro", "uc_incidencias.incidencias"),
    "UC_NOTIFICACIONES_DATABASE_URL": ("uc_notificaciones_app", "uc_notificaciones.notificaciones_incidencia"),
    "UC_AUDITORIA_DATABASE_URL": ("uc_auditoria_app", "uc_auditoria.auditorias"),
    "UC_EVENTOS_DATABASE_URL": ("uc_eventos_worker", "uc_integracion.eventos_outbox"),
    "UC_SUSCRIPCIONES_DATABASE_URL": ("uc_suscripciones_app", "uc_suscripciones.planes"),
}
ESQUEMAS = (
    "uc_identidad", "uc_catalogos", "uc_incidencias",
    "uc_notificaciones", "uc_auditoria", "uc_integracion", "uc_suscripciones",
)


def conectar(url: str):
    partes = urlsplit(url)
    return psycopg.connect(
        host=partes.hostname, port=partes.port or 5432,
        dbname=unquote(partes.path.lstrip("/")),
        user=unquote(partes.username or ""),
        password=unquote(partes.password or ""),
        sslmode="require", connect_timeout=10, prepare_threshold=None,
    )


def main() -> None:
    entorno = dotenv_values(ROOT / ".env")
    admin = urlsplit(entorno.get("DATABASE_URL") or "")
    referencia = unquote(admin.username or "").split(".", 1)[-1]
    if not admin.hostname or not referencia:
        raise SystemExit("Falta DATABASE_URL administrativa del proyecto nuevo")
    for variable, (rol, tabla) in ROLES.items():
        url = entorno.get(variable) or ""
        partes = urlsplit(url)
        usuario = unquote(partes.username or "")
        if (not partes.hostname or not partes.password
                or partes.hostname != admin.hostname or partes.port != admin.port
                or partes.path != admin.path or usuario != f"{rol}.{referencia}"):
            raise SystemExit(f"{variable}: endpoint o rol distinto del proyecto nuevo")
        try:
            with conectar(url) as conexion:
                with conexion.cursor() as cursor:
                    cursor.execute("SET TRANSACTION READ ONLY")
                    actual = cursor.execute("SELECT current_user").fetchone()[0]
                    if actual != rol:
                        raise RuntimeError("rol SQL devuelto distinto")
                    cursor.execute(f"SELECT 1 FROM {tabla} LIMIT 0")
                    print(f"{rol}: conexión y lectura permitida OK", flush=True)
        except Exception as error:
            raise SystemExit(f"{rol}: {type(error).__name__}: {str(error).splitlines()[0]}") from None
    with conectar(entorno["UC_IDENTIDAD_DATABASE_URL"]) as conexion:
        with conexion.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            filas = cursor.execute("""
                SELECT n.nspname, count(*) FROM pg_class c
                JOIN pg_namespace n ON n.oid=c.relnamespace
                WHERE c.relkind='r' AND n.nspname = ANY(%s)
                GROUP BY n.nspname ORDER BY n.nspname
            """, (list(ESQUEMAS),)).fetchall()
            publicas = cursor.execute("""
                SELECT count(*) FROM pg_class c
                JOIN pg_namespace n ON n.oid=c.relnamespace
                WHERE c.relkind='r' AND n.nspname='public'
                  AND c.relname IN ('usuarios','incidencias','roles','alembic_version')
            """).fetchone()[0]
            total = sum(cantidad for _, cantidad in filas)
            print("tablas_por_esquema:", filas, "tablas_aplicacion_public:", publicas)
            if len(filas) != 6 or total != 24 or publicas:
                raise SystemExit("Inventario incompatible con la base nueva: se requieren 24 tablas uc_* y ninguna tabla UrbanCloudAI en public")
    print("Siete roles y 24 tablas en seis esquemas: OK")


if __name__ == "__main__":
    main()
