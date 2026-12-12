import { rutasPorRol } from '../contexto/Sesion';

/** Tras iniciar sesión: el administrador que venía a ver o contratar un plan vuelve a esa pantalla. */
export function destinoTrasEntrar(usuario, estado) {
  const desde = estado?.desde;
  if (usuario.rol === 'Administrador' && desde?.startsWith('/administrador/plan')) return desde;
  return rutasPorRol[usuario.rol];
}
