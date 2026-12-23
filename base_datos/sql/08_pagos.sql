-- Pagos de planes. Ejecutar en SQL Editor DESPUÉS de 07_suscripciones.sql, una sola vez.
-- Solo añade columnas y una tabla: la versión anterior del servicio sigue funcionando.
BEGIN;
DO $$ BEGIN
 IF NOT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'uc_suscripciones') THEN
   RAISE EXCEPTION 'Ejecuta primero 07_suscripciones.sql';
 END IF;
 IF to_regclass('uc_suscripciones.pagos') IS NOT NULL THEN
   RAISE EXCEPTION 'La tabla de pagos ya existe: este script se ejecuta una sola vez';
 END IF;
END $$;

-- El precio anual equivale a doce mensualidades, sin descuento. Es un dato: se cambia con un UPDATE.
ALTER TABLE uc_suscripciones.planes
  ADD COLUMN precio_anual NUMERIC(10, 2) NOT NULL DEFAULT 0 CHECK (precio_anual >= 0);
UPDATE uc_suscripciones.planes SET precio_anual = 2388 WHERE codigo = 'municipal';
UPDATE uc_suscripciones.planes SET precio_anual = 4188 WHERE codigo = 'integral';

-- Sin fecha de vencimiento, el plan vigente no vence (caso de la instalación actual).
ALTER TABLE uc_suscripciones.suscripcion
  ADD COLUMN periodo VARCHAR(10) CHECK (periodo IN ('mensual', 'anual')),
  ADD COLUMN vence_el TIMESTAMPTZ;

CREATE TABLE uc_suscripciones.pagos (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    plan_id SMALLINT NOT NULL REFERENCES uc_suscripciones.planes(id) ON DELETE RESTRICT,
    periodo VARCHAR(10) NOT NULL CHECK (periodo IN ('mensual', 'anual')),
    usuario_id BIGINT NOT NULL,
    monto NUMERIC(10, 2) NOT NULL CHECK (monto > 0),
    moneda CHAR(3) NOT NULL,
    estado VARCHAR(12) NOT NULL DEFAULT 'PENDIENTE'
        CHECK (estado IN ('PENDIENTE', 'APROBADO', 'RECHAZADO')),
    preferencia_id VARCHAR(120),
    pago_externo_id VARCHAR(40) UNIQUE,
    detalle VARCHAR(80),
    medio VARCHAR(60),
    vence_el TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX pagos_fecha_idx ON uc_suscripciones.pagos (created_at DESC);

ALTER TABLE uc_suscripciones.pagos ENABLE ROW LEVEL SECURITY;
GRANT SELECT, INSERT, UPDATE ON TABLE uc_suscripciones.pagos TO uc_suscripciones_app;
CREATE POLICY p10_susc_s ON uc_suscripciones.pagos FOR SELECT TO uc_suscripciones_app USING (true);
CREATE POLICY p10_susc_i ON uc_suscripciones.pagos FOR INSERT TO uc_suscripciones_app WITH CHECK (true);
CREATE POLICY p10_susc_u ON uc_suscripciones.pagos FOR UPDATE TO uc_suscripciones_app
    USING (true) WITH CHECK (true);

-- Verificación: 5 tablas y los precios anuales.
SELECT
  (SELECT count(*) FROM pg_tables WHERE schemaname = 'uc_suscripciones') AS tablas,
  (SELECT string_agg(codigo || '=' || precio_anual, ', ' ORDER BY orden)
     FROM uc_suscripciones.planes) AS precios_anuales;
COMMIT;
