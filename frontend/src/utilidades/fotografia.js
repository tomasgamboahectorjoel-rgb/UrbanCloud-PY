export const LIMITE_FOTOGRAFIA = 3 * 1024 * 1024;
const TIPOS_PERMITIDOS = ['image/jpeg', 'image/png'];

function enMiB(bytes) {
  return (bytes / (1024 * 1024)).toFixed(1).replace('.', ',');
}

/** Devuelve el motivo por el que la fotografía no sirve, o una cadena vacía si es válida. */
export function problemaFotografia(archivo) {
  if (!archivo) return '';
  if (!TIPOS_PERMITIDOS.includes(archivo.type)) return 'Usa una fotografía en formato JPG o PNG.';
  if (archivo.size > LIMITE_FOTOGRAFIA) {
    return `La fotografía pesa ${enMiB(archivo.size)} MiB y el máximo permitido es ${enMiB(LIMITE_FOTOGRAFIA)} MiB. Elige una más liviana.`;
  }
  return '';
}
