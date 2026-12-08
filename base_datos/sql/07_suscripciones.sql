-- Servicio de suscripciones (planes). Ejecutar en SQL Editor DESPUÉS de los scripts 01 a 06.
-- No modifica ninguna tabla existente. La última consulta devuelve la clave del nuevo rol
-- una sola vez: copiarla a un gestor seguro y construir UC_SUSCRIPCIONES_DATABASE_URL.
-- No guardar el resultado en Git. El rol no hereda privilegios.
BEGIN;
DO $$ BEGIN
 IF NOT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'uc_identidad') THEN
   RAISE EXCEPTION 'Ejecuta primero los scripts 01 a 06';
 END IF;
 IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'uc_suscripciones') THEN
   RAISE EXCEPTION 'El esquema uc_suscripciones ya existe: este script se ejecuta una sola vez';
 END IF;
 IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'uc_suscripciones_app') THEN
   RAISE EXCEPTION 'El rol uc_suscripciones_app ya existe';
 END IF;
END $$;

CREATE SCHEMA uc_suscripciones;

-- Los límites y las funciones de cada plan son DATOS: cambiar lo que incluye un plan es
-- actualizar estas columnas, sin tocar código ni volver a desplegar.
CREATE TABLE uc_suscripciones.planes (
    id SMALLINT PRIMARY KEY,
    codigo VARCHAR(30) NOT NULL UNIQUE,
    nombre VARCHAR(60) NOT NULL,
    descripcion TEXT NOT NULL DEFAULT '',
    precio_mensual NUMERIC(10, 2) NOT NULL CHECK (precio_mensual >= 0),
    moneda CHAR(3) NOT NULL DEFAULT 'PEN',
    nivel_ia VARCHAR(20) NOT NULL,
    limites JSONB NOT NULL CHECK (jsonb_typeof(limites) = 'object'),
    funciones JSONB NOT NULL CHECK (jsonb_typeof(funciones) = 'object'),
    orden SMALLINT NOT NULL,
    activo BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Un solo plan por instalación: la tabla admite una única fila (id = 1).
CREATE TABLE uc_suscripciones.suscripcion (
    id SMALLINT PRIMARY KEY CONSTRAINT suscripcion_unica CHECK (id = 1),
    plan_id SMALLINT NOT NULL REFERENCES uc_suscripciones.planes(id) ON DELETE RESTRICT,
    distritos_habilitados JSONB NOT NULL CHECK (jsonb_typeof(distritos_habilitados) = 'array'),
    actualizado_por BIGINT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Sin claves foráneas a otros esquemas: el servicio guarda solo el identificador del usuario.
CREATE TABLE uc_suscripciones.historial_planes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    plan_anterior_id SMALLINT REFERENCES uc_suscripciones.planes(id) ON DELETE RESTRICT,
    plan_nuevo_id SMALLINT NOT NULL REFERENCES uc_suscripciones.planes(id) ON DELETE RESTRICT,
    distritos_anteriores JSONB,
    distritos_nuevos JSONB NOT NULL,
    usuario_id BIGINT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX historial_planes_fecha_idx ON uc_suscripciones.historial_planes (created_at);

CREATE TABLE uc_suscripciones.uso_mensual (
    periodo CHAR(7) PRIMARY KEY CHECK (periodo ~ '^[0-9]{4}-(0[1-9]|1[0-2])$'),
    reportes INTEGER NOT NULL DEFAULT 0 CHECK (reportes >= 0),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE uc_suscripciones.planes ENABLE ROW LEVEL SECURITY;
ALTER TABLE uc_suscripciones.suscripcion ENABLE ROW LEVEL SECURITY;
ALTER TABLE uc_suscripciones.historial_planes ENABLE ROW LEVEL SECURITY;
ALTER TABLE uc_suscripciones.uso_mensual ENABLE ROW LEVEL SECURITY;

-- Planes iniciales (precios ficticios; el pago es simulado).
-- Los precios, límites y funciones se pueden ajustar luego con un UPDATE.
INSERT INTO uc_suscripciones.planes
    (id, codigo, nombre, descripcion, precio_mensual, moneda, nivel_ia, limites, funciones, orden)
VALUES
    (1, 'basico', 'Básico', 'Para juntas vecinales y pilotos: un distrito y un equipo pequeño.',
     0, 'PEN', 'basico',
     '{"cuentas_internas": 8, "distritos": 1}',
     '{"configuracion": false, "auditoria": false, "exportar_incidencias": false, "exportar_auditoria": false}',
     1),
    (2, 'municipal', 'Municipal', 'Para una municipalidad distrital: un distrito, más personal y herramientas de gestión.',
     199, 'PEN', 'intermedio',
     '{"cuentas_internas": 25, "distritos": 1}',
     '{"configuracion": true, "auditoria": true, "exportar_incidencias": true, "exportar_auditoria": false}',
     2),
    (3, 'integral', 'Integral', 'Para quien atiende Chimbote y Nuevo Chimbote: ambos distritos y todas las herramientas.',
     349, 'PEN', 'avanzado',
     '{"cuentas_internas": 80, "distritos": 2}',
     '{"configuracion": true, "auditoria": true, "exportar_incidencias": true, "exportar_auditoria": true}',
     3);

-- La instalación actual atiende ambos distritos (ids 1 y 2 de uc_catalogos.distritos,
-- creados por 03_datos_iniciales.sql), así que arranca en Integral y nada cambia al instalar.
INSERT INTO uc_suscripciones.suscripcion (id, plan_id, distritos_habilitados)
VALUES (1, 3, '[1, 2]');

CREATE TEMP TABLE claves_uc_suscripciones (rol text PRIMARY KEY, clave text NOT NULL);
DO $$ DECLARE r text; p text; BEGIN
 r := 'uc_suscripciones_app'; p := replace(gen_random_uuid()::text, '-', '') || replace(gen_random_uuid()::text, '-', '');
 EXECUTE format('CREATE ROLE %I LOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE PASSWORD %L', r, p);
 INSERT INTO claves_uc_suscripciones VALUES (r, p);
END $$;

GRANT USAGE ON SCHEMA uc_suscripciones TO uc_suscripciones_app;
GRANT SELECT ON TABLE uc_suscripciones.planes, uc_suscripciones.suscripcion,
    uc_suscripciones.historial_planes, uc_suscripciones.uso_mensual TO uc_suscripciones_app;
GRANT INSERT ON TABLE uc_suscripciones.historial_planes, uc_suscripciones.uso_mensual TO uc_suscripciones_app;
GRANT UPDATE ON TABLE uc_suscripciones.suscripcion, uc_suscripciones.uso_mensual TO uc_suscripciones_app;

CREATE POLICY p10_susc_s ON uc_suscripciones.planes FOR SELECT TO uc_suscripciones_app USING (true);
CREATE POLICY p10_susc_s ON uc_suscripciones.suscripcion FOR SELECT TO uc_suscripciones_app USING (true);
CREATE POLICY p10_susc_u ON uc_suscripciones.suscripcion FOR UPDATE TO uc_suscripciones_app USING (true) WITH CHECK (true);
CREATE POLICY p10_susc_s ON uc_suscripciones.historial_planes FOR SELECT TO uc_suscripciones_app USING (true);
CREATE POLICY p10_susc_i ON uc_suscripciones.historial_planes FOR INSERT TO uc_suscripciones_app WITH CHECK (true);
CREATE POLICY p10_susc_s ON uc_suscripciones.uso_mensual FOR SELECT TO uc_suscripciones_app USING (true);
CREATE POLICY p10_susc_i ON uc_suscripciones.uso_mensual FOR INSERT TO uc_suscripciones_app WITH CHECK (true);
CREATE POLICY p10_susc_u ON uc_suscripciones.uso_mensual FOR UPDATE TO uc_suscripciones_app USING (true) WITH CHECK (true);

-- Verificación (debe dar 4 tablas, 3 planes, 1 suscripción en Integral y 4 políticas de lectura).
SELECT
  (SELECT count(*) FROM pg_tables WHERE schemaname = 'uc_suscripciones') AS tablas,
  (SELECT count(*) FROM uc_suscripciones.planes) AS planes,
  (SELECT p.codigo FROM uc_suscripciones.suscripcion s JOIN uc_suscripciones.planes p ON p.id = s.plan_id) AS plan_inicial,
  (SELECT count(*) FROM pg_policies WHERE schemaname = 'uc_suscripciones' AND cmd = 'SELECT') AS politicas_lectura;
COMMIT;
SELECT rol, clave FROM claves_uc_suscripciones ORDER BY rol;
