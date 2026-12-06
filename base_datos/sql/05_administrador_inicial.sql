-- Cuenta inicial de mantenimiento. Ejecutar solo en el proyecto NUEVO.
-- El resultado final muestra la clave una sola vez; guardarla y cambiarla al iniciar sesión.
BEGIN;
CREATE SCHEMA IF NOT EXISTS extensions;
CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA extensions;
SET LOCAL search_path TO extensions, public, pg_catalog;
CREATE TEMP TABLE credencial_admin_inicial (correo text, clave text);
DO $$ DECLARE p text; h text; r bigint; BEGIN
  IF EXISTS (SELECT 1 FROM uc_identidad.usuarios u JOIN uc_catalogos.roles c ON c.id=u.rol_id
             WHERE c.nombre='Administrador') THEN
    RAISE EXCEPTION 'Ya existe un Administrador; no crear otro inicial';
  END IF;
  SELECT id INTO r FROM uc_catalogos.roles WHERE nombre='Administrador';
  IF r IS NULL THEN RAISE EXCEPTION 'Falta el rol Administrador: ejecutar 03 primero'; END IF;
  p := replace(gen_random_uuid()::text,'-','') || replace(gen_random_uuid()::text,'-','');
  EXECUTE 'SELECT crypt($1, gen_salt(''bf'', 12))' INTO h USING p;
  INSERT INTO uc_identidad.usuarios
    (nombre,email,email_verified_at,password,rol_id,activo,created_at,updated_at)
  VALUES ('Administrador inicial','urbancloudai@gmail.com',now(),h,r,true,now(),now());
  INSERT INTO credencial_admin_inicial VALUES ('urbancloudai@gmail.com',p);
END $$;
COMMIT;
SELECT correo, clave FROM credencial_admin_inicial;
