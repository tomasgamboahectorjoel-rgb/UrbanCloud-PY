# Configuración por entorno

UrbanCloud AI se configura **solo con variables de entorno** (principio de la aplicación de 12 factores): el mismo contenedor corre en local, en GCP y en AWS y lo único que cambia es la configuración que recibe. No hay valores de un entorno escritos en el código.

| Archivo | Entorno | Dónde viven los valores reales |
|---|---|---|
| `local.env.example` | Equipo de desarrollo | `.env` en la raíz (ignorado por Git) |
| `gcp.env.example` | Cloud Run (GCP) | Variables del servicio + Secret Manager de GCP |
| `aws.env.example` | ECS Express Mode (AWS) | Variables del contenedor + AWS Secrets Manager |

Los `.example` solo contienen nombres y valores de ejemplo; **nunca** claves reales.

## Qué es distinto en cada entorno

| Aspecto | Local | GCP | AWS (multicloud) |
|---|---|---|---|
| `APP_ENV` | development | production | production |
| `/docs` (`DOCS_ENABLED`) | activo | apagado | apagado |
| Base de datos | PostgreSQL local (scripts `base_datos/sql`) o Supabase de pruebas | Supabase (roles `uc_*_app`) | Supabase (mismos roles de los 3 servicios que corren allí) |
| Fotos (`STORAGE_BACKEND`) | carpeta `./storage` | Supabase Storage (S3) | Supabase Storage (S3) |
| Correo (`RESEND_API_KEY`) | vacío (no envía) | secreto `uc-resend-api-key` | no aplica (Identidad sigue en GCP) |
| Pool de conexiones | 5 | 5 (2 en servicios pequeños) | 2 |
| Dónde se guardan los secretos | `.env` local | Secret Manager | Secrets Manager |
| Cómo se inyectan | `iniciar_local.py` / `compose.yaml` | `--set-env-vars` y `--set-secrets` | `environment` y `secrets` del contenedor |

## Secretos: qué es independiente y qué se comparte (y por qué)

| Secreto | Local | GCP / AWS | Comentario |
|---|---|---|---|
| `SECRET_KEY`, `EVENTOS_TOKEN`, `EVIDENCIAS_TOKEN` | Valores propios generados para el equipo | Valores de producción distintos de los locales | Un token de local no sirve en la nube. |
| `DATABASE_URL` por servicio | Usuario local `uc_*` | Usuario `uc_*.<project-ref>` de Supabase, una clave por servicio | Cada servicio tiene su propio rol con permisos mínimos y RLS. |
| `RESEND_API_KEY` | vacío | clave de producción | Local no manda correos reales. |
| Clave S3 de Supabase Storage | no se usa (carpeta local) | secreto propio | No es una clave de AWS. |
| `EVENTOS_TOKEN` entre GCP y AWS | — | **mismo valor** en ambas nubes mientras convivan | En el escenario multicloud los servicios de una nube llaman a los de la otra con este token; si fueran distintos se rechazarían (403). Si se despliega todo en una sola nube se puede rotar de forma independiente. |

Reglas aplicadas:

1. Un entorno nunca lee secretos de otro: GCP usa Secret Manager, AWS usa Secrets Manager (se copian solo los 7 que necesitan los 4 servicios que se mudan) y local usa `.env`.
2. `.env` está en `.gitignore`; el repositorio solo contiene los `.example`.
3. Cambiar de entorno no requiere reconstruir imágenes: solo se cambia la configuración y se redespliega.
4. Antes de la entrega se cambian las claves usadas durante el desarrollo (administrador, rol de Suscripciones, tokens) y se vuelven a copiar a AWS con `00_NOTAS/aws/crear_secretos_aws.py`.

## Decisión sobre eventos asíncronos (`EVENTOS_ASINCRONOS`)

**Decisión: se entrega con `EVENTOS_ASINCRONOS=false` (apagado) en los tres entornos.**

- Apagado: Incidencias guarda la notificación y el registro de auditoría en la misma transacción que la incidencia (con los permisos de su propio rol de base de datos). Es simple y consistente, y es el modo probado en las pruebas automáticas, en la prueba de flujo completa y en la prueba multicloud (11/11).
- Encendido: los eventos se guardan primero en una tabla *outbox* y los entrega, por HTTP interno con `EVENTOS_TOKEN`, un **despachador** (`incidencias/app/eventos/despachador.py`): un proceso sin HTTP propio que debe estar siempre en ejecución y reintenta hasta 5 veces. Así Notificaciones y Auditoría quedan realmente desacopladas de Incidencias.
- Por qué no se enciende: un despachador siempre activo tendría costo continuo; además exige el rol `uc_eventos_worker` y una prueba aislada de reintentos que aún no se hizo en la nube.
- Qué falta para encenderlo: desplegar el despachador como servicio siempre activo, probar reintentos y duplicados en un entorno aislado y registrar la evidencia. Queda como mejora futura, indicada en el informe como limitación.
