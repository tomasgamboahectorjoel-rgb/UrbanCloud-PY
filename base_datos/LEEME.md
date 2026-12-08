# Inicializar UrbanCloudAI en un proyecto Supabase nuevo

Estos seis SQL son para un **proyecto nuevo y vacío**. No contienen datos del Supabase anterior y no deben ejecutarse allí. Fueron ejecutados y verificados en el Supabase nuevo durante la Fase 9; en un proyecto adicional deben ejecutarse y verificarse de nuevo.

## Orden en Supabase SQL Editor

Ejecuta cada archivo completo, en este orden, y detente ante cualquier error:

1. [`01_esquemas.sql`](sql/01_esquemas.sql): guardia contra la base anterior y creación de seis esquemas.
2. [`02_tablas_indices_rls.sql`](sql/02_tablas_indices_rls.sql): 24 tablas, 35 claves foráneas, 13 secuencias identity, índices, restricciones y RLS. Inserta `0005_idempotencia_incidencias` en `uc_integracion.alembic_version`; los scripts constituyen la línea base, así que no vuelvas a aplicar las revisiones Alembic 0001–0005.
3. [`03_datos_iniciales.sql`](sql/03_datos_iniciales.sql): cinco roles de aplicación, áreas, categorías, prioridades, ocho estados, un distrito (Nuevo Chimbote) y configuración inicial. No crea usuarios ni contraseñas administrativas.
4. [`04_roles_permisos_politicas.sql`](sql/04_roles_permisos_politicas.sql): siete roles SQL de servicio con contraseñas aleatorias distintas, permisos mínimos y 90 políticas RLS. **Copia inmediatamente el resultado final `rol, clave` a un gestor seguro; la tabla de claves es temporal y puede desaparecer al cerrar SQL Editor.** No copies esas claves al repositorio ni a capturas compartidas.
5. [`05_administrador_inicial.sql`](sql/05_administrador_inicial.sql): crea `urbancloudai@gmail.com` como primer Administrador, con una contraseña aleatoria y hash bcrypt mediante `pgcrypto`. Copia la clave devuelta en el resultado final a un gestor seguro y cámbiala después del primer acceso. No hay contraseña fija en Git.
6. [`06_verificar.sql`](sql/06_verificar.sql): la última consulta debe devolver `todo_correcto = true`, además de 24 tablas, 35 FK, 54 índices, 13 secuencias, 90 políticas, siete roles y permisos permitidos/denegados. Comprueba los resultados antes de configurar la aplicación.

En **Project Settings → Database → Connect** obtén la conexión del nuevo proyecto. Configura en el `.env` privado de la raíz `DATABASE_URL` con el usuario administrador solo para Alembic y `UC_IDENTIDAD_DATABASE_URL`, `UC_CATALOGOS_DATABASE_URL`, `UC_INCIDENCIAS_DATABASE_URL`, `UC_FLUJO_DATABASE_URL`, `UC_NOTIFICACIONES_DATABASE_URL`, `UC_AUDITORIA_DATABASE_URL` y `UC_EVENTOS_DATABASE_URL` con las claves del paso 4. Para el pooler compartido, el usuario de cada URL tiene la forma `uc_identidad_app.<project-ref>` (y análogamente para los demás roles). Codifica los caracteres reservados de las contraseñas al formar las URL. Todas las URL deben apuntar al **mismo proyecto nuevo**. No reutilices el `.env` del Supabase anterior.

Los seis servicios SQL usan modelos con esquemas explícitos. Evidencias y Gateway no abren conexiones SQL. El arranque local usa `python iniciar_local.py` desde un entorno Python propio de la raíz y Compose usa `compose.yaml`; ambos requieren las URL independientes. El monolito no se inicia. Después de instalar los SQL, verifica login y los cinco roles de la aplicación antes de un despliegue.

No hay restauración de cuentas ni incidencias anteriores: esta es una base desde cero. El paso 5 crea únicamente el Administrador inicial con el correo del proyecto ya proporcionado. Su hash bcrypt es compatible con la verificación de Identidad; su contraseña aleatoria no aparece en el código. No crea cuentas de prueba.
