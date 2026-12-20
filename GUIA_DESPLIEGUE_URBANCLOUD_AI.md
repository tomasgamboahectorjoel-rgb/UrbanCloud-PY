# Guía de despliegue de UrbanCloud AI

Esta guía entrega la versión de microservicios al responsable de infraestructura. Corresponde a la versión **2.5.0**. El sistema se desplegó en Google Cloud Run (7 servicios) y en AWS ECS Express Mode (3 servicios); los scripts, resultados de pruebas y mediciones están en la carpeta de entrega de la Unidad III (`despliegue/`, `pruebas/` y `manuales/`). El monolito histórico no forma parte de esta entrega.

## Arquitectura

```mermaid
flowchart LR
  N[Navegador] --> F[Frontend React/Vite; Nginx en contenedor]
  F -->|/api HTTPS| G[Gateway FastAPI :8001]
  G --> I[Identidad :8006]
  G --> C[Catálogos :8002]
  G --> Nf[Notificaciones :8003]
  G --> A[Auditoría :8004]
  G --> E[Evidencias :8005]
  G --> R[Incidencias :8007]
  G --> T[Asignaciones/flujo :8008]
  G --> Su[Suscripciones :8009]
  R -->|HTTPS| IA[Clasificador externo del compañero]
  Su -->|HTTPS Orders API y webhook| MP[Mercado Pago, credencial de prueba]
  R -->|S3 privado| S[Supabase Storage: evidencias]
  E -->|S3 privado| S
  E -->|HTTP autorización| R
  C -->|HTTP sesión| I
  Nf -->|HTTP sesión| I
  A -->|HTTP sesión| I
  I & C & Nf & A & R & T & Su --> DB[(Supabase PostgreSQL: 7 esquemas, 8 roles SQL)]
  W[Despachador opcional] -->|outbox y HTTP interno| Nf & A
  W --> DB
```

## Inventario operativo

| Componente | Carpeta e imagen | Puerto interno | Responsabilidad |
|---|---|---:|---|
| Frontend | `frontend/Dockerfile` | 80; Vite local 5173 | SPA, sesión y formularios; `/api` hacia Gateway |
| Gateway | `gateway/Dockerfile` | 8001 | Enrutamiento, cookies y respuestas HTTP |
| Identidad | `identidad/Dockerfile` | 8006 | Cuentas, sesiones, roles y correos de cuenta |
| Catálogos | `catalogos/Dockerfile` | 8002 | Catálogos y configuración administrativa |
| Notificaciones | `notificaciones/Dockerfile` | 8003 | Avisos y lectura por usuario |
| Auditoría | `auditoria/Dockerfile` | 8004 | Consulta y recepción de eventos auditables |
| Evidencias | `evidencias/Dockerfile` | 8005 | Lectura protegida desde bucket privado |
| Incidencias | `incidencias/Dockerfile` | 8007 | Reportes, foto, IA y acciones de operación |
| Asignaciones/flujo | `asignaciones_flujo/Dockerfile` | 8008 | Consultas de asignación y seguimiento; exportación CSV de incidencias |
| Suscripciones | `suscripciones/Dockerfile` | 8009 | Planes, plan vigente, uso mensual y pagos con Mercado Pago |
| Despachador, opcional | `incidencias/Dockerfile` | sin HTTP propio | Consumir outbox si se activa `EVENTOS_ASINCRONOS=true` |

Cada servicio HTTP ofrece `GET /health` en su propio puerto. Un 200 de salud indica proceso activo, no garantiza conexión al proveedor externo: verificar dependencias aparte. El puerto 8000 del monolito no participa. La IA es la API externa existente; el Operador conserva la revisión humana de su propuesta.

## Base definitiva y Storage

En un **Supabase nuevo**, ejecutar en SQL Editor los archivos de [`base_datos/sql`](base_datos/sql) en orden `01_esquemas.sql` a `08_pagos.sql` (el `06_verificar.sql` va al final, después del `09`). Leer [`base_datos/LEEME.md`](base_datos/LEEME.md) antes de ejecutarlos. El resultado final de `06` debe indicar `todo_correcto=true`: 29 tablas (28 de negocio y `alembic_version`) en `uc_identidad`, `uc_catalogos`, `uc_incidencias`, `uc_notificaciones`, `uc_auditoria`, `uc_suscripciones` y `uc_integracion`, 39 claves foráneas; ocho roles SQL, claves foráneas, índices y RLS. `04` devuelve contraseñas aleatorias de los roles de servicio; `05` crea el Administrador inicial y muestra su clave una sola vez. Guardar ambas salidas en un gestor de secretos, nunca en Git ni en capturas. Cambiar la clave inicial después de ingresar.

Usar `DATABASE_URL` administrativa solo al inicializar/migrar, nunca en contenedores de aplicación. Cada rol de servicio utiliza su propia `UC_*_DATABASE_URL` (véase `.env.example`). En el pooler Supabase, el nombre de usuario incluye el sufijo del proyecto; codificar caracteres reservados de contraseñas en las URL. No ejecutar SQL de creación sobre la base antigua. El script `python base_datos/verificar_conexiones.py` hace lectura de verificación; `python base_datos/validar_sin_bd.py` revisa la estructura de los SQL sin conectar.

Crear bucket **privado** `evidencias` en el mismo Supabase, límite de 6 MB y MIME `image/jpeg`, `image/png`, `image/webp`. La aplicación usa el endpoint S3 de Supabase, `S3_BUCKET`, `S3_ENDPOINT_URL`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` y `AWS_DEFAULT_REGION`. Son credenciales S3 generadas por Supabase, exclusivamente del servidor; no requieren cuenta AWS. El servicio Incidencias sube el objeto, su clave se guarda en `uc_incidencias.evidencias_incidencia`, y Evidencias solicita autorización HTTP a Incidencias antes de leer. No exponer bucket público ni usar disco efímero como fuente en producción. GCP/AWS necesitan salida HTTPS hacia Storage, Supabase, Resend y la IA.

## Instalación y comprobación local

Requisitos: Git, Python 3.12, Node 22, pnpm 10, acceso al Supabase nuevo y a los servicios externos. Desde la raíz del checkout:

```powershell
Copy-Item .env.example .env
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r identidad/requirements.txt -r catalogos/requirements.txt -r notificaciones/requirements.txt -r auditoria/requirements.txt -r incidencias/requirements.txt -r asignaciones_flujo/requirements.txt -r evidencias/requirements.txt -r suscripciones/requirements.txt -r gateway/requirements.txt
cd frontend
pnpm install --frozen-lockfile
pnpm test
pnpm build
cd ..
python base_datos/validar_sin_bd.py
python base_datos/verificar_conexiones.py
python iniciar_local.py
```

Editar el `.env` privado antes de las dos últimas órdenes: URL administrativas y siete URL por rol hacia el proyecto nuevo, secreto de sesión, Resend, IA y S3. No ejecutar `python iniciar_local.py` antes de configurar la base. React queda en `http://127.0.0.1:5173`; Gateway en `:8001`. Para pruebas: `python -m pytest` desde cada carpeta de servicio, con dependencias del venv de la raíz. Los tests unitarios usan bases temporales y dobles. `compose.yaml` prepara contenedores con S3, pero **Docker/Compose no se ejecutaron aquí**; validar `docker compose config` y luego build/up en la máquina del encargado.

## Variables y secretos

| Destino | Variables clave | Origen seguro |
|---|---|---|
| Identidad | `UC_IDENTIDAD_DATABASE_URL`→`DATABASE_URL`, `SECRET_KEY`, `APP_ENV`, `FRONTEND_ORIGIN`, `COOKIE_SAMESITE`, `RESEND_API_KEY`, `EMAIL_FROM`, `PUBLIC_FRONTEND_URL` | Secret Manager/Secrets Manager |
| Catálogos | `UC_CATALOGOS_DATABASE_URL`→`DATABASE_URL`, `IDENTIDAD_URL` | gestor de secretos y DNS privado |
| Incidencias | `UC_INCIDENCIAS_DATABASE_URL`→`DATABASE_URL`, `SECRET_KEY`, IA, `STORAGE_BACKEND=s3`, bucket/S3, `EVIDENCIAS_TOKEN`, `EVENTOS_TOKEN` | gestor de secretos |
| Asignaciones/flujo | `UC_FLUJO_DATABASE_URL`→`DATABASE_URL`, `SECRET_KEY` compartido | gestor de secretos |
| Suscripciones | `UC_SUSCRIPCIONES_DATABASE_URL`→`DATABASE_URL`, `IDENTIDAD_URL`, `AUDITORIA_URL`, `EVENTOS_TOKEN`; pagos: `PAGOS_ACTIVOS`, `PAGOS_MINUTOS_ENLACE`, `MP_ACCESS_TOKEN` y `MP_WEBHOOK_SECRET` (los dos últimos, secretos), `PUBLIC_FRONTEND_URL` | gestor de secretos |
| Consumidores del plan (Identidad, Catálogos, Auditoría, Incidencias, Flujo) | `SUSCRIPCIONES_URL`, `EVENTOS_TOKEN`; Incidencias además `ANALISIS_IA_CLAVE` (opcional) | gestor de secretos |
| Evidencias | `AUTORIZACION_URL`, `EVIDENCIAS_TOKEN`, S3/bucket; sin URL SQL | gestor de secretos |
| Notificaciones y Auditoría | `UC_NOTIFICACIONES_DATABASE_URL` o `UC_AUDITORIA_DATABASE_URL`→`DATABASE_URL`, `IDENTIDAD_URL`, `EVENTOS_TOKEN` | gestor de secretos |
| Despachador opcional | `UC_EVENTOS_DATABASE_URL`→`DATABASE_URL`, `EVENTOS_TOKEN`, URL internas | gestor de secretos |
| Gateway/Frontend | siete URL internas; frontend `/api` | configuración no secreta |
| Migración SQL | `DATABASE_URL` administrativa | equipo de operación, fuera de servicios |

En despliegue, usar HTTPS público al frente, `APP_ENV=production`, `PUBLIC_FRONTEND_URL=https://...`, `FRONTEND_ORIGIN` exacto, cookies Secure/SameSite compatibles con el dominio, CSRF y `SECRET_KEY` idéntico en los servicios que verifican la sesión. No publicar puertos internos ni claves S3 en el navegador. Evitar que el `.env` completo llegue a todos los servicios; Compose asigna variables de forma explícita. Un `GET /health` es liveness; readiness debe comprobar dependencias críticas sin exponer detalles.

## GCP y AWS: trabajo del encargado

**GCP:** construir cada imagen con su Dockerfile; etiquetar con commit SHA, publicar en Artifact Registry y confirmar digest. Elegir Cloud Run por servicio o GKE si Kubernetes es requisito del curso. Configurar acceso privado entre Gateway y servicios, salida a Supabase/IA/Resend, Secret Manager, TLS y dominios. En GKE, preparar Deployment por servicio (réplicas y recursos), Service interno por puerto, ConfigMap para URL no secretas, Secret montado/inyección para credenciales, probes `/health`, rolling update y rollback por imagen. El frontend sirve estáticos con Nginx y proxifica `/api` al Gateway. Probar imágenes antes de abrir tráfico.

**AWS:** publicar imágenes etiquetadas en ECR y confirmar digest; elegir ECS/Fargate o EKS según presupuesto y demostración requerida. Usar IAM de mínimo privilegio para recuperar secretos de AWS Secrets Manager, red privada para servicios internos, entrada HTTPS mediante balanceador y salida controlada a Supabase, IA y Resend. La aplicación sigue usando **Supabase Storage S3**, no un bucket AWS adicional. No asumir que una plataforma respalda automáticamente a la otra: configurar URL y secretos de cada una.

Para demostrar dos plataformas, registrar URL HTTPS de cada frontend/Gateway, imagen/digest, región, resultado de login y un flujo breve con evidencia privada, más logs/alertas propios de cada entorno. No se ha ejecutado ni publicado ninguna imagen desde esta fase.

## Observabilidad, rendimiento y evidencias de Unidad III

Centralizar logs de Gateway y servicios con ID de solicitud, ruta, estado y duración, sin tokens ni datos personales. Medir CPU, RAM, latencia p50/p95 y tasa de errores 5xx; dashboard y alerta por tasa de fallos o disponibilidad. En GCP usar Cloud Logging/Monitoring y en AWS CloudWatch/alarms o equivalente. Guardar capturas con fecha, configuración de umbral y resultado; no atribuir métricas hasta medirlas.

Repetir una prueba de carga controlada con conjunto sintético, tasa y duración fijadas, sin usar datos reales ni saturar el plan gratuito de Supabase/Resend/IA. Registrar herramienta, escenario, concurrencia, p95, errores, CPU/RAM y costo estimado. Entregar URLs GCP/AWS, logs, dashboard, alerta, prueba técnica, configuración y costo por plataforma. Todos esos datos quedan **pendientes del encargado**.

## Aceptación funcional y reversión

Comprobar cinco roles: registro, verificación y login; reporte con foto y clasificación IA real; revisión humana del Operador; asignación y reasignación del Supervisor; atención/impedimento del Técnico; cierre, notificaciones, auditoría y acceso autorizado a foto privada. Probar 401, 403, 404, 409 y 419, CSRF, expiración de sesión, secreto fuera de imágenes y variables correctas por servicio. Probar que un usuario ajeno no lea la foto. Verificar objeto en Supabase Storage y registro en `uc_incidencias.evidencias_incidencia`.

Ante fallo, detener despliegue/rolling update y volver al digest de imagen y configuración anterior; validar esquema antes de revertir una migración. Mantener respaldo y prueba de restauración de Supabase antes de cualquier SQL destructivo; los scripts 01–09 son para base nueva, no rollback de una base existente. Con `EVENTOS_ASINCRONOS=false` no afirmar que el despachador está activo; al activarlo, probar outbox, consumidores, reintentos e idempotencia. La copia histórica se conserva fuera de Git; un clon de `main` no la contiene.

## Pagos con Mercado Pago

El administrador paga los planes desde **Mi plan**. Suscripciones crea una orden en la API de Orders de Mercado Pago con el precio leído de la tabla `planes`, la persona paga en Mercado Pago y el plan se activa cuando Suscripciones consulta la orden y está aprobada; además, Mercado Pago avisa a `/api/pagos/aviso` (webhook con firma `x-signature`, validada con `MP_WEBHOOK_SECRET`). Para que el aviso llegue hace falta una URL pública con HTTPS (`PUBLIC_FRONTEND_URL`). Antes de activar el cobro hay que ejecutar `08_pagos.sql` y crear los secretos `MP_ACCESS_TOKEN` y `MP_WEBHOOK_SECRET`; con `PAGOS_ACTIVOS=false` el cobro queda apagado. La orden lleva el correo y el nombre de quien paga, el nombre del comercio para el resumen de la tarjeta y los datos del ítem; en el entorno de pruebas de Mercado Pago solo se acepta un comprador de prueba, y `MP_CORREO_COMPRADOR` (opcional) fija su correo en lugar del de la persona que paga. Con credenciales reales se deja vacío. El sistema se probó con la credencial de prueba: no se cobra dinero real.

## Estado de esta entrega (20 de diciembre de 2026, versión 2.5.0)

- **Pruebas automáticas:** 156 pruebas de servicios aprobadas y 3 omitidas (piden PostgreSQL real); 178 de 178 en la interfaz.
- **Base de datos:** los scripts 01 a 08 se ejecutaron en un PostgreSQL 18 vacío: 29 tablas, 39 claves foráneas y 8 roles. El script 03 crea también las cinco claves `INSTITUCION_*` del panel «Mi institución».
- **GCP:** 7 servicios en Cloud Run (`us-west1`: interfaz, gateway, identidad, catálogos, incidencias, flujo y suscripciones) con imágenes en Artifact Registry; `https://urbancloudai.online/api/health` responde 200 con la versión 2.5.0. Permanece encendido hasta la calificación.
- **AWS:** Notificaciones, Auditoría y Evidencias en ECS Express Mode (`us-east-2`), con imágenes construidas con CodeBuild y secretos cargados en AWS Secrets Manager. Permanecen encendidos hasta la calificación.
- **Pruebas contra la nube:** 27 de 27 casos de error de la API y un recorrido por los cinco roles de 39 comprobaciones, correctos el 16 de diciembre; el recorrido entre las dos nubes (registro de una incidencia con foto y lectura de su evidencia) pasó 10 de 10 el 19 de diciembre.
- **Pendiente o no probado:** `compose.yaml` no se validó con Docker en el equipo de desarrollo; los eventos asíncronos (`EVENTOS_ASINCRONOS=true`) no están activados; el correo real con Resend desde el despliegue final no se probó con una dirección real; el pago usa credencial de prueba.
- La integración a `main` requiere revisión de Pull Request; no hacer merge automático.
