-- Proyecto Supabase NUEVO. Ejecutar solo en una base sin tablas UrbanCloudAI.
BEGIN;
DO $$ BEGIN
 IF EXISTS (SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname='public' AND c.relkind='r' AND c.relname IN
            ('usuarios','incidencias','roles','alembic_version')) THEN
   RAISE EXCEPTION 'Hay tablas UrbanCloudAI en public: no usar sobre el proyecto anterior';
 END IF;
 IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname LIKE 'uc_%') THEN
   RAISE EXCEPTION 'Ya hay esquemas uc_: se requiere un proyecto nuevo vacío';
 END IF;
END $$;
CREATE SCHEMA uc_identidad;
CREATE SCHEMA uc_catalogos;
CREATE SCHEMA uc_incidencias;
CREATE SCHEMA uc_notificaciones;
CREATE SCHEMA uc_auditoria;
CREATE SCHEMA uc_integracion;
COMMIT;
