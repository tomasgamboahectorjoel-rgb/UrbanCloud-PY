# Historial de versiones

UrbanCloud AI sigue la numeración `vMAYOR.MENOR.PARCHE` con el criterio indicado por el docente:

- **Cambia el número menor** (v1.0 → v1.1) cuando se añaden componentes o funcionalidades.
- **Cambia el número mayor** (v1.0 → v2.0) cuando cambia la arquitectura.
- **El tercer número** (v2.0 → v2.0.1) es para correcciones pequeñas.

Cada versión es una etiqueta anotada de git (`git tag -n`). El formato sigue «Keep a Changelog», en español.

## [Sin publicar]
### Cambiado
- Pagos: la orden que Suscripciones envía a Mercado Pago incluye ahora el correo, el nombre y el apellido de quien paga, el nombre del comercio en el resumen de la tarjeta («URBANCLOUD AI») y, en cada ítem, su código, su descripción y su categoría. Si Mercado Pago rechaza esos campos (error 400 o 422), la orden se repite con el cuerpo mínimo.
- La portada pública (`/`) presenta UrbanCloud AI a la institución que lo contrata: beneficios, cómo funciona, la IA con revisión humana, planes y contacto. El ciudadano se registra desde «Probar como ciudadano» o «Crear una cuenta ciudadana», y los diálogos de ingreso y registro se abren encima de la portada.
- Los planes anuales no llevan descuento: el precio anual equivale a doce mensualidades (Municipal S/ 2 388 e Integral S/ 4 188). Se actualizó `base_datos/sql/08_pagos.sql`.
- El README describe los componentes, los requisitos y el arranque con Docker Compose.

### Eliminado
- `base_datos/LEEME.md`: el orden de los scripts SQL queda descrito en el README.

### Agregado
- Variable opcional `MP_CORREO_COMPRADOR` en Suscripciones: con credenciales de prueba, envía a Mercado Pago el correo de un comprador de prueba en lugar del de quien paga. Con credenciales de producción se deja vacía.

## [2.5.0] - 2026-12-20
### Agregado
- Panel «Mi institución» para el administrador: nombre oficial, nombre corto, correo, teléfono y dirección de la institución, con vista previa, validación y registro en auditoría. Está disponible en todos los planes.
- Botón «?» en la barra superior que abre la vista «Información de la institución» con los datos de contacto, con botón «Volver».
- Ruta pública `GET /institucion` y rutas del administrador `GET` y `PATCH /administracion/institucion`, publicadas por el gateway.
- El menú lateral, el texto del mapa y la constancia de pago usan los datos configurados de la institución.
- Claves `INSTITUCION_*` en la tabla de configuración, creadas por el script de datos iniciales.
### Cambiado
- El pie del sistema queda pegado al borde inferior de la pantalla.

## [2.4.0] - 2026-12-15
### Agregado
- La versión del sistema se muestra en el pie de la portada y del panel interno: «© 2026 UrbanCloud AI · Proyecto académico · v2.4.0».
- El gateway informa la versión en `/health`.
- Este historial de versiones y la sección «Versiones» del README.
### Cambiado
- La versión del frontend sale de un solo lugar (`frontend/package.json`); la del gateway está en `gateway/app/version.py` y una prueba comprueba que coincidan.

## [2.3.1] - 2026-12-12
### Cambiado
- Frontend: avisa y reintenta mientras se habilitan las mejoras del plan después de un pago.

## [2.3.0] - 2026-12-12
### Agregado
- Pagos de planes con Mercado Pago (modo de prueba): tabla de pagos, precio anual y vencimiento del plan.
- Rutas de pagos en el gateway y pantalla de pago en «Mi plan».
- Constancia de cada pago aprobado, en su propia vista y con diseño de impresión.
- Enlaces de pago con vencimiento de 10 minutos; un solo enlace vigente a la vez.
- Verificación del pago al volver y por aviso automático (webhook con firma).
### Cambiado
- Cobro con la API de Orders de Mercado Pago, en una sola cuota por periodo.
- Se quita el aviso de «modo de prueba» al confirmar el pago.
### Corregido
- Un segundo pago de un mismo cobro se acredita.
- Se excluye el pago en efectivo por tipo y por medio de pago.
- Los pagos que no volvieron al sitio se confirman y se avisa cuando no se llegó a pagar.

## [2.2.0] - 2026-12-08
### Cambiado
- Ajustes en los planes, la portada y los contactos de la plataforma: los planes ya no limitan distritos.

## [2.1.0] - 2026-12-08
### Agregado
- Servicio de **Suscripciones** con los planes Básico, Municipal e Integral; los límites y funciones de cada plan son datos de la base.
- Identidad limita las cuentas internas activas según el plan; Incidencias aplica el plan a los reportes; Catálogos, Auditoría y Flujo exigen la función correspondiente.
- Exportación de incidencias en CSV según el plan.
- Pantallas de planes, «Mi plan» y funciones bloqueadas por plan.
- Esquema, tablas y rol de base de datos del servicio (`07_suscripciones.sql`).

## [2.0.1] - 2026-12-07
### Agregado
- Variante del frontend para Cloud Run (`Dockerfile.cloudrun`, plantilla de Nginx y `cloudbuild.cloudrun.yaml`).
### Corregido
- Catálogos ejecuta la consulta en un hilo para no bloquear el bucle de eventos.

## [2.0.0] - 2026-12-05
### Cambiado
- **Cambio de arquitectura:** el monolito pasa a microservicios FastAPI (identidad, catálogos, incidencias, flujo, notificaciones, auditoría, evidencias) detrás de un gateway, con un rol de base de datos por servicio.
- Preparación de la entrega en la nube.

## [1.2.1] - 2026-10-25
### Agregado
- Código desplegado reunido en una sola rama, con scripts SQL con RLS y `docker-compose`.
- Documentación de la API activable con `DOCS_ENABLED`.
### Cambiado
- Portada: el logo del collage conserva su proporción y se acomoda en celular; el diálogo de acceso se cierra con Esc.
- Cuentas de prueba y scripts de base de datos ajustados; README ampliado.
- Versión final de la Unidad I (www.urbancloudai.site).

## [1.2.0] - 2026-10-24
### Agregado
- Portada oficial, diálogos de acceso y logo nuevo.

## [1.1.0] - 2026-10-10
### Agregado
- Recuperar contraseña y verificar correo, pantalla «Mi cuenta» y búsqueda cercana mejorada.
### Cambiado
- Tamaño del grupo de conexiones a PostgreSQL configurable.

## [1.0.0] - 2026-10-09
### Agregado
- Primera versión desplegada: FastAPI y React, Railway y Vercel, Supabase.
- Resiliencia y diagnóstico de red en el cliente HTTP; sentencias preparadas desactivadas por el pooler de Supabase.

[2.5.0]: https://github.com/tomasgamboahectorjoel-rgb/UrbanCloud-PY/compare/v2.4.0...v2.5.0
[2.4.0]: https://github.com/tomasgamboahectorjoel-rgb/UrbanCloud-PY/compare/v2.3.1...v2.4.0
[2.3.1]: https://github.com/tomasgamboahectorjoel-rgb/UrbanCloud-PY/compare/v2.3.0...v2.3.1
[2.3.0]: https://github.com/tomasgamboahectorjoel-rgb/UrbanCloud-PY/compare/v2.2.0...v2.3.0
[2.2.0]: https://github.com/tomasgamboahectorjoel-rgb/UrbanCloud-PY/compare/v2.1.0...v2.2.0
[2.1.0]: https://github.com/tomasgamboahectorjoel-rgb/UrbanCloud-PY/compare/v2.0.1...v2.1.0
[2.0.1]: https://github.com/tomasgamboahectorjoel-rgb/UrbanCloud-PY/compare/v2.0.0...v2.0.1
[2.0.0]: https://github.com/tomasgamboahectorjoel-rgb/UrbanCloud-PY/compare/v1.2.1...v2.0.0
[1.2.1]: https://github.com/tomasgamboahectorjoel-rgb/UrbanCloud-PY/compare/v1.2.0...v1.2.1
[1.2.0]: https://github.com/tomasgamboahectorjoel-rgb/UrbanCloud-PY/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/tomasgamboahectorjoel-rgb/UrbanCloud-PY/compare/v1.0.0...v1.1.0
