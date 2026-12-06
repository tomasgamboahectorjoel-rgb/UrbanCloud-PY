import { useCallback, useEffect, useState } from 'react';

export function usarDatos(cargar, dependencias = []) {
  const [datos, establecerDatos] = useState(null);
  const [cargando, establecerCargando] = useState(true);
  const [error, establecerError] = useState('');
  const [codigoError, establecerCodigoError] = useState(null);

  const recargar = useCallback(async () => {
    establecerCargando(true);
    establecerError('');
    establecerCodigoError(null);
    try {
      establecerDatos(await cargar());
    } catch (fallo) {
      establecerError(fallo.message);
      establecerCodigoError(fallo.codigo || null);
    } finally {
      establecerCargando(false);
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, dependencias);

  useEffect(() => { recargar(); }, [recargar]);
  return { datos, cargando, error, codigoError, recargar };
}
