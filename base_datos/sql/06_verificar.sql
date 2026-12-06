-- Verificación de la instalación en el nuevo proyecto.
WITH esperado(esquema,nombre) AS (VALUES
 ('uc_incidencias','actualizaciones_incidencia'),
 ('uc_integracion','alembic_version'),
 ('uc_incidencias','analisis_ia'),
 ('uc_catalogos','areas'),
 ('uc_incidencias','asignaciones_incidencia'),
 ('uc_auditoria','auditorias'),
 ('uc_catalogos','categorias'),
 ('uc_catalogos','configuraciones_sistema'),
 ('uc_catalogos','distritos'),
 ('uc_catalogos','estados_incidencia'),
 ('uc_integracion','eventos_outbox'),
 ('uc_integracion','eventos_procesados'),
 ('uc_incidencias','evidencias_incidencia'),
 ('uc_incidencias','historial_estados_incidencia'),
 ('uc_incidencias','idempotencia_incidencias'),
 ('uc_incidencias','incidencias'),
 ('uc_notificaciones','notificaciones_incidencia'),
 ('uc_catalogos','prioridades'),
 ('uc_catalogos','roles'),
 ('uc_incidencias','seguidores_incidencia'),
 ('uc_identidad','sesiones_renovacion'),
 ('uc_identidad','tokens_correo'),
 ('uc_identidad','usuarios'),
 ('uc_incidencias','validaciones_reporte')
), presentes AS (
 SELECT n.nspname esquema,c.relname nombre,c.relrowsecurity rls
 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE c.relkind='r'
)
SELECT count(*) FILTER (WHERE p.nombre IS NOT NULL) AS tablas_presentes,
 count(*) FILTER (WHERE p.rls) AS tablas_rls,
 count(*) FILTER (WHERE p.nombre IS NULL) AS tablas_faltantes
FROM esperado e LEFT JOIN presentes p USING(esquema,nombre);
SELECT count(*) AS roles FROM pg_roles WHERE rolname IN (
'uc_identidad_app', 'uc_catalogos_app', 'uc_incidencias_app', 'uc_flujo_ro', 'uc_notificaciones_app', 'uc_auditoria_app', 'uc_eventos_worker');
SELECT count(*) AS politicas FROM pg_policies WHERE schemaname LIKE 'uc_%' AND policyname LIKE 'p9_%';
SELECT version_num FROM uc_integracion.alembic_version;
SELECT n.nspname AS esquema,count(*) AS tablas FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE c.relkind='r' AND n.nspname LIKE 'uc_%' GROUP BY 1 ORDER BY 1;
SELECT count(*) AS tablas_urbancloud_en_public FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind='r' AND c.relname IN ('roles', 'areas', 'categorias', 'prioridades', 'estados_incidencia', 'distritos', 'configuraciones_sistema', 'usuarios', 'tokens_correo', 'sesiones_renovacion', 'incidencias', 'validaciones_reporte', 'analisis_ia', 'evidencias_incidencia', 'historial_estados_incidencia', 'asignaciones_incidencia', 'actualizaciones_incidencia', 'seguidores_incidencia', 'idempotencia_incidencias', 'notificaciones_incidencia', 'auditorias', 'eventos_outbox', 'eventos_procesados', 'alembic_version');

WITH resumen AS (
 SELECT
  (SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE c.relkind='r' AND n.nspname LIKE 'uc_%') AS tablas,
  (SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE c.relkind='r' AND n.nspname LIKE 'uc_%' AND c.relrowsecurity) AS tablas_rls,
  (SELECT count(*) FROM pg_constraint co JOIN pg_class c ON c.oid=co.conrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname LIKE 'uc_%' AND co.contype='f') AS claves_foraneas,
  (SELECT count(*) FROM pg_indexes WHERE schemaname LIKE 'uc_%') AS indices,
  (SELECT count(*) FROM pg_sequences WHERE schemaname LIKE 'uc_%') AS secuencias,
  (SELECT count(*) FROM pg_policies WHERE schemaname LIKE 'uc_%' AND policyname LIKE 'p9_%') AS politicas,
  (SELECT count(*) FROM pg_roles WHERE rolname IN ('uc_identidad_app','uc_catalogos_app','uc_incidencias_app','uc_flujo_ro','uc_notificaciones_app','uc_auditoria_app','uc_eventos_worker')) AS roles,
  (SELECT count(*) FROM uc_catalogos.roles) AS roles_aplicacion,
  (SELECT count(*) FROM uc_catalogos.estados_incidencia) AS estados,
  (SELECT count(*) FROM uc_identidad.usuarios WHERE email='urbancloudai@gmail.com') AS admins_iniciales,
  (SELECT version_num FROM uc_integracion.alembic_version) AS alembic,
  (has_schema_privilege('uc_incidencias_app','uc_incidencias','USAGE')
   AND has_table_privilege('uc_identidad_app','uc_identidad.usuarios','SELECT')
   AND NOT has_table_privilege('uc_identidad_app','uc_incidencias.incidencias','INSERT')
   AND has_table_privilege('uc_incidencias_app','uc_incidencias.incidencias','INSERT')
   AND has_table_privilege('uc_flujo_ro','uc_incidencias.incidencias','SELECT')
   AND NOT has_table_privilege('uc_flujo_ro','uc_incidencias.incidencias','UPDATE')
   AND has_table_privilege('uc_notificaciones_app','uc_notificaciones.notificaciones_incidencia','INSERT')
   AND NOT has_table_privilege('uc_notificaciones_app','uc_identidad.usuarios','SELECT')
   AND has_table_privilege('uc_auditoria_app','uc_auditoria.auditorias','INSERT')
   AND NOT has_table_privilege('uc_auditoria_app','uc_auditoria.auditorias','UPDATE')
   AND has_table_privilege('uc_eventos_worker','uc_integracion.eventos_outbox','UPDATE')
   AND NOT has_table_privilege('uc_eventos_worker','uc_identidad.usuarios','SELECT')) AS permisos_minimos
)
SELECT *, (tablas=24 AND tablas_rls=24 AND claves_foraneas=35 AND indices=54
           AND secuencias=13 AND politicas=90 AND roles=7 AND roles_aplicacion=5
           AND estados=8 AND admins_iniciales=1 AND alembic='0005_idempotencia_incidencias' AND permisos_minimos) AS todo_correcto
FROM resumen;
