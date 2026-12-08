import { useEffect, useState } from 'react';
import { Link } from 'react-router';
import { Check, Download, Lock } from 'lucide-react';
import { Aviso, Encabezado, Estado, TarjetasResumen } from '../componentes/Estado';
import { Marca } from '../componentes/Marca';
import { usarDatos } from '../hooks/usarDatos';
import { servicioDatos } from '../servicios/servicioDatos';

// Etiquetas legibles. Una función o un límite nuevo definido en los datos del plan aparece igual,
// con su clave como texto, sin tocar este archivo.
const ETIQUETAS_FUNCION = {
  configuracion: 'Configuración avanzada (umbral de IA y alertas de duplicados)',
  auditoria: 'Consulta de auditoría',
  exportar_incidencias: 'Exportar incidencias en CSV',
  exportar_auditoria: 'Exportar auditoría en CSV',
};
const NIVELES_IA = { basico: 'IA básica', intermedio: 'IA intermedia', avanzado: 'IA avanzada' };

export const precio = (plan) => (plan.precio_mensual > 0
  ? `S/ ${plan.precio_mensual.toFixed(0)}` : 'Gratis');

/** Primer plan, en orden, que incluye la función; sirve para decir «disponible desde…». */
export function planMinimo(planes, funcion) {
  return planes?.find((plan) => plan.funciones?.[funcion])?.nombre;
}

function caracteristicas(plan) {
  const lineas = [NIVELES_IA[plan.nivel_ia] || `IA ${plan.nivel_ia}`,
    `Hasta ${plan.limites?.cuentas_internas} cuentas internas activas`,
    `${plan.limites?.distritos} ${plan.limites?.distritos === 1 ? 'distrito habilitado' : 'distritos habilitados'}`,
    'Ciudadanos sin costo y sin límite de reportes'];
  Object.entries(plan.funciones || {}).forEach(([clave, activa]) => {
    if (activa) lineas.push(ETIQUETAS_FUNCION[clave] || clave);
  });
  return lineas;
}

export function TarjetaPlan({ plan, actual = false, accion = null }) {
  return <article className={`tarjeta padding tarjeta-plan${actual ? ' plan-actual' : ''}`}>
    <header><h2>{plan.nombre}</h2>{actual && <span className="insignia insignia-verde">Plan actual</span>}</header>
    <p className="precio-plan"><strong>{precio(plan)}</strong>{plan.precio_mensual > 0 && <small> al mes</small>}</p>
    <p className="descripcion">{plan.descripcion}</p>
    <ul className="lista-plan">{caracteristicas(plan).map((linea) =>
      <li key={linea}><Check size={15} aria-hidden="true" />{linea}</li>)}</ul>
    {accion}
  </article>;
}

export function PaginaPlanes() {
  const { datos, cargando, error, recargar } = usarDatos(servicioDatos.planes, []);
  return <div className="pagina-publica">
    <header className="cabecera-publica"><Link to="/" className="marca"><Marca /></Link>
      <Link to="/login" className="btn btn-secondary">Iniciar sesión</Link></header>
    <main className="contenido-publico">
      <Encabezado seccion="PLANES" titulo="Planes para instituciones"
        descripcion="La municipalidad elige un plan. Los ciudadanos usan UrbanCloud AI siempre sin costo y la IA valida todos los reportes en cualquier plan." />
      <Estado cargando={cargando} error={error} alReintentar={recargar}>
        <div className="rejilla-planes">{datos?.planes?.map((plan) =>
          <TarjetaPlan key={plan.codigo} plan={plan} />)}</div>
        <p className="nota-plan">Precios de ejemplo para el proyecto académico; el pago está simulado.</p>
      </Estado>
    </main>
  </div>;
}

/** Aviso que reemplaza una pantalla cuando el plan vigente no incluye la función. */
export function FuncionBloqueada({ funcion, titulo }) {
  const { datos } = usarDatos(servicioDatos.planes, []);
  const desde = planMinimo(datos?.planes, funcion);
  return <section className="tarjeta padding bloqueo-plan" role="status">
    <Lock size={22} aria-hidden="true" />
    <h2>{titulo}</h2>
    <p>Tu plan actual no incluye esta función{desde ? <>; está disponible desde el plan <strong>{desde}</strong></> : ''}.</p>
    <Link to="/administrador/plan" className="btn btn-primary">Ver planes</Link>
  </section>;
}

/** Funciones del plan vigente. Sin respuesta (null) no se bloquea nada: decide el servidor. */
export function usarFunciones() {
  const { datos } = usarDatos(servicioDatos.funciones, []);
  return datos;
}

export const incluye = (funciones, nombre) => !funciones || Boolean(funciones.funciones?.[nombre]);

function guardarArchivo(contenido, nombre) {
  const direccion = URL.createObjectURL(contenido);
  const enlace = document.createElement('a');
  enlace.href = direccion;
  enlace.download = nombre;
  document.body.appendChild(enlace);
  enlace.click();
  enlace.remove();
  URL.revokeObjectURL(direccion);
}

/** Botón de exportación: bloqueado, con la explicación, si el plan no incluye la función. */
export function BotonExportar({ funcion, descargar, archivo, etiqueta, funciones }) {
  const [trabajando, establecerTrabajando] = useState(false);
  const [mensaje, establecerMensaje] = useState('');
  const { datos } = usarDatos(servicioDatos.planes, []);
  const permitido = incluye(funciones, funcion);
  async function exportar() {
    establecerTrabajando(true);
    establecerMensaje('');
    try { guardarArchivo(await descargar(), archivo); }
    catch (fallo) { establecerMensaje(fallo.message); }
    finally { establecerTrabajando(false); }
  }
  if (!permitido) {
    const desde = planMinimo(datos?.planes, funcion);
    return <span className="exportar-bloqueado">
      <button type="button" className="btn btn-secondary" disabled><Lock size={16} aria-hidden="true" />{etiqueta}</button>
      <small>{desde ? `Disponible desde el plan ${desde}` : 'No incluido en tu plan'}</small></span>;
  }
  return <span className="exportar-bloqueado">
    <button type="button" className="btn btn-secondary" onClick={exportar} disabled={trabajando}>
      <Download size={16} aria-hidden="true" />{trabajando ? 'Preparando…' : etiqueta}</button>
    {mensaje && <small role="alert">{mensaje}</small>}</span>;
}

export function MiPlan() {
  const { datos: actual, cargando, error, recargar } = usarDatos(servicioDatos.suscripcion, []);
  const { datos: oferta } = usarDatos(servicioDatos.planes, []);
  const { datos: catalogos } = usarDatos(servicioDatos.catalogos, []);
  const [elegido, establecerElegido] = useState(null);
  const [distritos, establecerDistritos] = useState([]);
  const [mensaje, establecerMensaje] = useState({ texto: '', tipo: 'info' });
  const [guardando, establecerGuardando] = useState(false);
  const limiteDistritos = elegido?.limites?.distritos ?? 0;

  useEffect(() => {
    if (elegido && actual) {
      establecerDistritos(actual.distritos_habilitados.slice(0, elegido.limites.distritos));
    }
  }, [elegido, actual]);

  function alternar(id) {
    establecerDistritos((previos) => (previos.includes(id)
      ? previos.filter((valor) => valor !== id) : [...previos, id]));
  }

  async function confirmar() {
    establecerGuardando(true);
    try {
      const respuesta = await servicioDatos.cambiarPlan(elegido.codigo, distritos);
      establecerMensaje({ texto: respuesta.mensaje, tipo: 'exito' });
      establecerElegido(null);
      recargar();
    } catch (fallo) { establecerMensaje({ texto: fallo.message, tipo: 'error' }); }
    finally { establecerGuardando(false); }
  }

  const nombresDistrito = Object.fromEntries((catalogos?.distritos || []).map((d) => [d.id, d.nombre]));
  const valido = distritos.length >= 1 && distritos.length <= limiteDistritos;
  return <><Encabezado seccion="ADMINISTRADOR" titulo="Mi plan"
    descripcion="Plan de la institución, uso del mes y cambio de plan. El pago está simulado." />
    <Aviso mensaje={mensaje.texto} tipo={mensaje.tipo} />
    <Estado cargando={cargando} error={error} alReintentar={recargar}>
      {actual && <TarjetasResumen elementos={[
        ['Plan actual', actual.plan.nombre, precio(actual.plan)],
        ['Reportes este mes', actual.uso.reportes, 'Solo informativo, sin tope'],
        ['Cuentas internas', `hasta ${actual.plan.limites.cuentas_internas}`, 'Activas a la vez'],
        ['Distritos', actual.distritos_habilitados.map((id) => nombresDistrito[id] || `#${id}`).join(', ') || '—',
          `Máximo ${actual.plan.limites.distritos}`],
      ]} />}
      <div className="rejilla-planes">{oferta?.planes?.map((plan) => {
        const esActual = plan.codigo === actual?.plan.codigo;
        return <TarjetaPlan key={plan.codigo} plan={plan} actual={esActual}
          accion={<button type="button" className="btn btn-primary" disabled={esActual}
            onClick={() => { establecerMensaje({ texto: '', tipo: 'info' }); establecerElegido(plan); }}>
            {esActual ? 'Tu plan' : `Elegir ${plan.nombre}`}</button>} />;
      })}</div>
      {elegido && <section className="tarjeta padding confirmar-plan" aria-labelledby="titulo-confirmar-plan">
        <h2 id="titulo-confirmar-plan">Cambiar al plan {elegido.nombre}</h2>
        <p className="descripcion">Elige {limiteDistritos === 1 ? 'el distrito que atenderás' : `hasta ${limiteDistritos} distritos`}.
          Los ciudadanos de los demás distritos no podrán enviar reportes mientras no estén habilitados.</p>
        <fieldset className="distritos-plan"><legend>Distritos habilitados</legend>
          {(catalogos?.distritos || []).map((distrito) => {
            const marcado = distritos.includes(distrito.id);
            return <label className="confirmacion" key={distrito.id}>
              <input type="checkbox" checked={marcado}
                disabled={!marcado && distritos.length >= limiteDistritos}
                onChange={() => alternar(distrito.id)} />{distrito.nombre}</label>;
          })}</fieldset>
        <p className="nota-plan">Pago simulado: no se realiza ningún cobro.</p>
        <div className="acciones-encabezado">
          <button type="button" className="btn btn-primary" disabled={!valido || guardando} onClick={confirmar}>
            {guardando ? 'Guardando…' : 'Confirmar cambio de plan'}</button>
          <button type="button" className="btn btn-secondary" onClick={() => establecerElegido(null)}>Cancelar</button></div>
      </section>}
    </Estado></>;
}
