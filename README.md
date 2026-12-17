# UrbanCloud AI — microservicios

Frontend React/Vite, Gateway y ocho servicios FastAPI sobre un Supabase nuevo (siete esquemas `uc_*`, 29 tablas y un rol SQL por servicio). Incluye planes de suscripción y su pago con Mercado Pago (credencial de prueba). Las fotos se almacenan en un bucket privado de Supabase Storage; la clasificación IA utiliza la API externa existente.

## Inicio local

1. Clona el repositorio y entra en la raíz. Instala Python 3.12, Node 22 y pnpm 10.
2. Copia `.env.example` a `.env` y rellena las URL SQL (una por servicio, incluida `UC_SUSCRIPCIONES_DATABASE_URL`), secretos y S3 **sin añadir el archivo a Git**. Inicializa un Supabase nuevo con [`base_datos/LEEME.md`](base_datos/LEEME.md) y los SQL [`01–09`](base_datos/sql) (el `06_verificar.sql` se ejecuta al final).
3. Crea un venv independiente y ejecuta:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r identidad/requirements.txt -r catalogos/requirements.txt -r notificaciones/requirements.txt -r auditoria/requirements.txt -r incidencias/requirements.txt -r asignaciones_flujo/requirements.txt -r evidencias/requirements.txt -r suscripciones/requirements.txt -r gateway/requirements.txt
cd frontend
pnpm install --frozen-lockfile
cd ..
python iniciar_local.py
```

Abre `http://127.0.0.1:5173`. El arranque usa los roles SQL individuales; `backend/` no participa. `compose.yaml` prepara contenedores, pendiente de validación con Docker. Los históricos se preservan fuera del repositorio publicado.

## Nube

La versión 2.4.0 se desplegó en Google Cloud Run (10 servicios, `us-west1`) y, en parte, en AWS ECS Express Mode (Suscripciones, Notificaciones, Auditoría y Evidencias). Los scripts de construcción y despliegue, los diagramas, los manuales y los resultados de pruebas están en la carpeta de entrega de la Unidad III.

## Versiones

La versión actual es la **2.4.0** y se muestra en el pie de la aplicación. Criterio de numeración: sube el número menor cuando se añaden componentes o funcionalidades (1.0 → 1.1) y el mayor cuando cambia la arquitectura (1.0 → 2.0). La lista de cambios por versión está en [`CHANGELOG.md`](CHANGELOG.md) y cada versión es una etiqueta de git (`git tag -n`).

Para la arquitectura, variables por servicio, pruebas, GCP, AWS, Kubernetes, seguridad y evidencias de entrega, lee [`GUIA_DESPLIEGUE_URBANCLOUD_AI.md`](GUIA_DESPLIEGUE_URBANCLOUD_AI.md).
