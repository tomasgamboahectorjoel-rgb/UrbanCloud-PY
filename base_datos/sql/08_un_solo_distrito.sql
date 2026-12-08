-- Migración: la plataforma atiende un solo distrito (Nuevo Chimbote) y los planes ya no lo contemplan.
-- Ejecutar UNA VEZ en el SQL Editor de Supabase (rol postgres) en una base que ya tiene los scripts 01 a 07.
-- En una instalación nueva NO hace falta: 03 y 07 ya vienen actualizados.
--
-- ORDEN IMPORTANTE: ejecutar este script ANTES de desplegar la versión nueva de las imágenes (v0.3.0).
-- La versión anterior (v0.2.0) deja de funcionar con las columnas quitadas; la nueva no las usa.
--
-- Qué hace:
--   1) Desactiva el distrito «Chimbote» (se conserva la fila por las incidencias que la citan; el catálogo
--      solo ofrece distritos activos, así que desaparece de las pantallas).
--   2) Quita el límite «distritos» de los planes y ajusta sus descripciones.
--   3) Quita las columnas de distritos habilitados de la suscripción y de su historial.
BEGIN;

UPDATE uc_catalogos.distritos SET activo = false, updated_at = now() WHERE nombre = 'Chimbote';

UPDATE uc_suscripciones.planes SET limites = limites - 'distritos', updated_at = now();
UPDATE uc_suscripciones.planes SET descripcion = 'Para juntas vecinales y pilotos: un equipo pequeño y las herramientas básicas.'
 WHERE codigo = 'basico';
UPDATE uc_suscripciones.planes SET descripcion = 'Para una municipalidad distrital: más personal y herramientas de gestión.'
 WHERE codigo = 'municipal';
UPDATE uc_suscripciones.planes SET descripcion = 'Para quien necesita todo: el mayor equipo, la IA más avanzada y todas las herramientas.'
 WHERE codigo = 'integral';

ALTER TABLE uc_suscripciones.suscripcion DROP COLUMN IF EXISTS distritos_habilitados;
ALTER TABLE uc_suscripciones.historial_planes DROP COLUMN IF EXISTS distritos_anteriores;
ALTER TABLE uc_suscripciones.historial_planes DROP COLUMN IF EXISTS distritos_nuevos;

-- Comprobación (debe dar: 1 distrito activo, ningún plan con «distritos» y 0 columnas de distritos)
SELECT
  (SELECT string_agg(nombre, ', ') FROM uc_catalogos.distritos WHERE activo) AS distritos_activos,
  (SELECT count(*) FROM uc_suscripciones.planes WHERE limites ? 'distritos') AS planes_con_limite_de_distritos,
  (SELECT count(*) FROM information_schema.columns
    WHERE table_schema = 'uc_suscripciones' AND column_name LIKE 'distritos%') AS columnas_de_distritos;
COMMIT;
