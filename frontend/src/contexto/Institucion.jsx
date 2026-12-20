import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { servicioHttp } from '../servicios/servicioHttp';

/** Lo que se muestra mientras llegan los datos, o si el servicio no responde. */
export const INSTITUCION_INICIAL = {
  nombre: 'Municipalidad Distrital de Nuevo Chimbote',
  nombre_corto: 'Nuevo Chimbote',
  correo: 'urbancloudai@gmail.com',
  telefono: '',
  direccion: '',
};

const ContextoInstitucion = createContext(null);
const SIN_PROVEEDOR = { institucion: INSTITUCION_INICIAL, recargar: async () => {}, establecer: () => {} };

export function ProveedorInstitucion({ children }) {
  const [institucion, establecerInstitucion] = useState(INSTITUCION_INICIAL);

  const recargar = useCallback(async () => {
    try {
      establecerInstitucion({ ...INSTITUCION_INICIAL, ...(await servicioHttp.obtener('/institucion')) });
    } catch {
      // Se conservan los valores que ya había: la portada nunca debe quedar vacía.
    }
  }, []);

  useEffect(() => { recargar(); }, [recargar]);

  const establecer = useCallback((datos) => establecerInstitucion({ ...INSTITUCION_INICIAL, ...datos }), []);
  const valor = useMemo(() => ({ institucion, recargar, establecer }), [institucion, recargar, establecer]);
  return <ContextoInstitucion.Provider value={valor}>{children}</ContextoInstitucion.Provider>;
}

/** Datos de la institución. Sin proveedor (por ejemplo en pruebas) devuelve los valores iniciales. */
export function usarInstitucion() {
  return useContext(ContextoInstitucion) ?? SIN_PROVEEDOR;
}
