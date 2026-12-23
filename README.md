# UrbanCloud AI

Plataforma web para reportar y atender incidencias urbanas. Los ciudadanos reportan con una foto y una descripción, un clasificador de IA propone la categoría, la prioridad y el área, y el personal municipal revisa, asigna y da seguimiento. Los planes de suscripción de las instituciones se pagan con Mercado Pago (credencial de prueba).

## Componentes

- `frontend/`: interfaz web en React 19 con Vite.
- `gateway/`: punto de entrada de la API. Recibe las peticiones de la interfaz y las dirige al servicio que corresponde.
- Ocho servicios FastAPI, cada uno en su carpeta: `identidad`, `catalogos`, `incidencias`, `asignaciones_flujo`, `suscripciones`, `notificaciones`, `auditoria` y `evidencias`.
- `base_datos/`: scripts SQL de la base. Son siete esquemas `uc_*`, 29 tablas y un rol SQL por servicio, sobre PostgreSQL en Supabase.
- Servicios externos: Supabase (base de datos y bucket privado de fotos), el clasificador de IA, Resend (correo) y Mercado Pago.

## Requisitos

- Git.
- Docker con Compose.
- Un proyecto nuevo de Supabase (PostgreSQL 17).
- Para ejecutar las pruebas fuera de los contenedores: Python 3.12, Node 22 y pnpm 10.

## Inicio local

1. Clona el repositorio y entra en la carpeta raíz.
2. Crea la base de datos: en el editor SQL de Supabase, ejecuta completos y en orden numérico los ocho scripts de [`base_datos/sql`](base_datos/sql) (del `01` al `08`) y detente ante cualquier error. Los scripts `04` y `05` devuelven una sola vez las claves de los roles de servicio y la contraseña del primer administrador: cópialas de inmediato a un gestor seguro y no las subas al repositorio. La última consulta del `06_verificar.sql` debe devolver `todo_correcto = true`.
3. Copia `.env.example` a `.env` y completa los valores: una URL de base de datos por servicio (`UC_<SERVICIO>_DATABASE_URL`, incluida `UC_SUSCRIPCIONES_DATABASE_URL`) con las claves del paso anterior, los secretos, las claves S3, la clave de Resend y los datos del clasificador. Con el pooler compartido de Supabase, el usuario de cada URL tiene la forma `uc_identidad_app.<project-ref>` (igual para los demás roles), y los caracteres reservados de las claves se codifican en la URL. El archivo `.env` no se sube a Git.
4. Desde la raíz, construye y arranca todo:

```powershell
docker compose up --build
```

5. Abre `http://127.0.0.1:5173`.

Compose arranca el gateway, los ocho servicios y la interfaz, y la interfaz espera a que el gateway responda. Solo la interfaz publica un puerto en el equipo; el gateway queda accesible a través de ella en `http://127.0.0.1:5173/api/health`.

Para ver el estado de los contenedores se usa `docker compose ps`, y para detenerlos, `docker compose down`.

## Pruebas

- Servicios: dentro de la carpeta de cada servicio, con sus dependencias de `requirements.txt` instaladas, `python -m pytest`.
- Interfaz: dentro de `frontend/`, `pnpm install --frozen-lockfile` y `pnpm test`.

## Nube

La versión 2.5.0 está desplegada en dos nubes: Google Cloud Run (interfaz, gateway, identidad, catálogos, incidencias, flujo y suscripciones, en `us-west1`) y AWS ECS Express Mode (notificaciones, auditoría y evidencias). Los manuales y los diagramas se entregan por separado.

## Versiones

La versión actual es la **2.5.0** y se muestra en el pie de la aplicación. Criterio de numeración: sube el número menor cuando se añaden componentes o funcionalidades (1.0 → 1.1) y el mayor cuando cambia la arquitectura (1.0 → 2.0). La lista de cambios por versión está en [`CHANGELOG.md`](CHANGELOG.md) y cada versión es una etiqueta de git (`git tag -n`).
