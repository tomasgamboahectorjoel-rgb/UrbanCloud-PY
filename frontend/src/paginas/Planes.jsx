import { useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router';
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

const DIAS = { mensual: 30, anual: 365 };
const NOMBRE_PERIODO = { mensual: 'Mensual', anual: 'Anual' };
const ESTADOS_PAGO = {
  APROBADO: ['Aprobado', 'verde'], RECHAZADO: ['Rechazado', 'rojo'], PENDIENTE: ['Pendiente', 'ambar'],
};

export const soles = (monto) => `S/ ${Number(monto).toLocaleString('es-PE', { maximumFractionDigits: 0 })}`;

export const precio = (plan, periodo = 'mensual') => (plan.precio_mensual > 0
  ? soles(periodo === 'anual' ? plan.precio_anual : plan.precio_mensual) : 'Gratis');

export const fecha = (valor) => new Date(valor).toLocaleDateString('es-PE',
  { timeZone: 'America/Lima', day: '2-digit', month: '2-digit', year: 'numeric' });

/** Meses que se ahorran al pagar el año completo, según los precios del plan. */
function mesesGratis(planes) {
  const plan = planes?.find((item) => item.precio_mensual > 0 && item.precio_anual > 0);
  return plan ? Math.round(12 - plan.precio_anual / plan.precio_mensual) : 0;
}

export function SelectorPeriodo({ planes, periodo, alCambiar }) {
  if (!planes?.some((plan) => plan.precio_anual > 0)) return null;
  const gratis = mesesGratis(planes);
  return <div className="selector-periodo" role="group" aria-label="Forma de pago">
    {Object.entries(NOMBRE_PERIODO).map(([clave, nombre]) =>
      <button key={clave} type="button" aria-pressed={periodo === clave} onClick={() => alCambiar(clave)}>
        {clave === 'anual' && gratis > 0 ? `${nombre} · ${gratis} meses gratis` : nombre}
      </button>)}
  </div>;
}

/** Primer plan, en orden, que incluye la función; sirve para decir «disponible desde…». */
export function planMinimo(planes, funcion) {
  return planes?.find((plan) => plan.funciones?.[funcion])?.nombre;
}

function caracteristicas(plan) {
  const lineas = [NIVELES_IA[plan.nivel_ia] || `IA ${plan.nivel_ia}`,
    `Hasta ${plan.limites?.cuentas_internas} cuentas internas activas`,
    'Ciudadanos sin costo y sin límite de reportes'];
  Object.entries(plan.funciones || {}).forEach(([clave, activa]) => {
    if (activa) lineas.push(ETIQUETAS_FUNCION[clave] || clave);
  });
  return lineas;
}

export function TarjetaPlan({ plan, actual = false, accion = null, periodo = 'mensual' }) {
  const anual = periodo === 'anual' && plan.precio_anual > 0;
  return <article className={`tarjeta padding tarjeta-plan${actual ? ' plan-actual' : ''}`}>
    <header><h2>{plan.nombre}</h2>{actual && <span className="insignia insignia-verde">Plan actual</span>}</header>
    <p className="precio-plan"><strong>{precio(plan, anual ? 'anual' : 'mensual')}</strong>
      {plan.precio_mensual > 0 && <small>{anual ? ' al año' : ' al mes'}</small>}
      {anual && <small className="precio-equivalente">Equivale a {soles(plan.precio_anual / 12)} al mes</small>}</p>
    <p className="descripcion">{plan.descripcion}</p>
    <ul className="lista-plan">{caracteristicas(plan).map((linea) =>
      <li key={linea}><Check size={15} aria-hidden="true" />{linea}</li>)}</ul>
    {accion}
  </article>;
}

export function PaginaPlanes() {
  const { datos, cargando, error, recargar } = usarDatos(servicioDatos.planes, []);
  const [periodo, establecerPeriodo] = useState('mensual');
  return <div className="pagina-publica">
    <header className="cabecera-publica"><Link to="/" className="marca"><Marca /></Link>
      <Link to="/login" className="btn btn-secondary">Iniciar sesión</Link></header>
    <main className="contenido-publico">
      <Encabezado seccion="PLANES" titulo="Planes para instituciones"
        descripcion="La municipalidad elige un plan. Los ciudadanos usan UrbanCloud AI siempre sin costo y la IA valida todos los reportes en cualquier plan." />
      <Estado cargando={cargando} error={error} alReintentar={recargar}>
        <SelectorPeriodo planes={datos?.planes} periodo={periodo} alCambiar={establecerPeriodo} />
        <div className="rejilla-planes">{datos?.planes?.map((plan) =>
          <TarjetaPlan key={plan.codigo} plan={plan} periodo={periodo} />)}</div>
        <p className="nota-plan">Precios de ejemplo para un proyecto académico: no se realizan cobros reales.
          El plan lo paga el administrador de la institución desde «Mi plan».</p>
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

const irEnElNavegador = (url) => window.location.assign(url);

/** Fecha hasta la que quedaría activo el plan si el pago se aprobara ahora. */
function vencimientoEstimado(actual, plan, periodo) {
  const vence = actual.vence_en ? new Date(actual.vence_en).getTime() : 0;
  const renueva = actual.plan.codigo === plan.codigo && vence > Date.now();
  return new Date((renueva ? vence : Date.now()) + DIAS[periodo] * 86400000);
}

function avisoDeResultado(pago) {
  if (pago.estado === 'APROBADO') {
    return { tipo: 'exito', texto: `Pago aprobado: el plan ${pago.nombre} está activo hasta el ${fecha(pago.vence_en)}.` };
  }
  if (pago.estado === 'RECHAZADO') {
    return { tipo: 'error', texto: 'El pago fue rechazado. El plan no cambió; puedes intentarlo de nuevo.' };
  }
  return { tipo: 'advertencia', texto: 'El pago todavía no está confirmado. Puedes verificarlo luego en el historial.' };
}

function HistorialPagos({ alVerificar, ocupado }) {
  const { datos, cargando, error, recargar } = usarDatos(servicioDatos.pagos, []);
  return <section className="historial-pagos" aria-labelledby="titulo-historial">
    <h2 id="titulo-historial">Historial de pagos</h2>
    <Estado cargando={cargando} error={error} alReintentar={recargar}>
      {datos?.pagos?.length ? <div className="tarjeta tabla-contenedor"><table>
        <thead><tr><th>Fecha</th><th>Plan</th><th>Periodo</th><th>Monto</th><th>Estado</th><th></th></tr></thead>
        <tbody>{datos.pagos.map((pago) => {
          const [etiqueta, tono] = ESTADOS_PAGO[pago.estado] || [pago.estado, 'azul'];
          return <tr key={pago.id}>
            <td>{fecha(pago.fecha)}</td><td>{pago.nombre}</td><td>{NOMBRE_PERIODO[pago.periodo]}</td>
            <td>{soles(pago.monto)}</td><td><span className={`insignia insignia-${tono}`}>{etiqueta}</span></td>
            <td>{pago.estado !== 'APROBADO' && <button type="button" className="enlace-tabla" disabled={ocupado}
              onClick={() => alVerificar(pago.id)}>Verificar</button>}</td>
          </tr>;
        })}</tbody></table></div>
        : <div className="estado-panel">Todavía no hay pagos.</div>}
    </Estado>
  </section>;
}

export function MiPlan({ irA = irEnElNavegador }) {
  const { datos: actual, cargando, error, recargar } = usarDatos(servicioDatos.suscripcion, []);
  const { datos: oferta } = usarDatos(servicioDatos.planes, []);
  const [parametros, establecerParametros] = useSearchParams();
  const [elegido, establecerElegido] = useState(null);
  const [periodo, establecerPeriodo] = useState('mensual');
  const [mensaje, establecerMensaje] = useState({ texto: '', tipo: 'info' });
  const [guardando, establecerGuardando] = useState(false);
  const retornoAtendido = useRef(false);
  const pagos = Boolean(actual?.pagos_activos);
  const gratuito = elegido && !(elegido.precio_mensual > 0);
  const cobra = pagos && elegido && !gratuito;

  async function verificar(id, pagoExterno) {
    establecerGuardando(true);
    establecerMensaje({ texto: 'Confirmando tu pago…', tipo: 'info' });
    try {
      establecerMensaje(avisoDeResultado(await servicioDatos.verificarPago(id, pagoExterno)));
      recargar();
    } catch (fallo) { establecerMensaje({ texto: fallo.message, tipo: 'error' }); }
    finally { establecerGuardando(false); }
  }

  // Regreso desde la pasarela: la dirección trae el pago; el resultado lo decide el servidor.
  useEffect(() => {
    const id = parametros.get('pago');
    if (!id || retornoAtendido.current) return;
    retornoAtendido.current = true;
    const externo = parametros.get('payment_id');
    establecerParametros({}, { replace: true });
    verificar(id, /^[0-9]+$/.test(externo || '') ? externo : undefined);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [parametros]);

  async function confirmar() {
    establecerGuardando(true);
    try {
      if (cobra) {
        const cobro = await servicioDatos.crearPago(elegido.codigo, periodo);
        irA(cobro.url);
        return; // la página se abandona: el botón sigue deshabilitado
      }
      const respuesta = await servicioDatos.cambiarPlan(elegido.codigo);
      establecerMensaje({ texto: respuesta.mensaje, tipo: 'exito' });
      establecerElegido(null);
      recargar();
    } catch (fallo) { establecerMensaje({ texto: fallo.message, tipo: 'error' }); }
    establecerGuardando(false);
  }

  function elegir(plan) {
    establecerMensaje({ texto: '', tipo: 'info' });
    establecerElegido(plan);
  }

  function botonDe(plan) {
    const esActual = plan.codigo === actual?.plan.codigo;
    let texto = esActual ? 'Tu plan' : `Elegir ${plan.nombre}`;
    let activo = !esActual;
    if (pagos && plan.precio_mensual > 0) {
      texto = esActual ? 'Tu plan' : `Pagar ${plan.nombre}`;
      if (esActual && actual.vence_en) { texto = 'Renovar'; activo = true; }
    }
    return <button type="button" className="btn btn-primary" disabled={!activo || guardando}
      onClick={() => elegir(plan)}>{texto}</button>;
  }

  const notaPlanActual = () => {
    if (!pagos || !actual.vence_en || actual.plan_vencido) return precio(actual.plan);
    return `Vence el ${fecha(actual.vence_en)}`;
  };

  return <><Encabezado seccion="ADMINISTRADOR" titulo="Mi plan"
    descripcion={pagos ? 'Plan de la institución, uso del mes y pagos.'
      : 'Plan de la institución, uso del mes y cambio de plan. El pago está simulado.'} />
    <Aviso mensaje={mensaje.texto} tipo={mensaje.tipo} />
    <Estado cargando={cargando} error={error} alReintentar={recargar}>
      {pagos && actual.plan_vencido && <Aviso tipo="advertencia"
        mensaje={`Tu plan ${actual.plan_vencido} venció el ${fecha(actual.vence_en)}: la institución está en ${actual.plan.nombre}.`} />}
      {actual && <TarjetasResumen elementos={[
        ['Plan actual', actual.plan.nombre, notaPlanActual()],
        ['Reportes este mes', actual.uso.reportes, 'Solo informativo, sin tope'],
        ['Cuentas internas', `hasta ${actual.plan.limites.cuentas_internas}`, 'Activas a la vez'],
      ]} />}
      {pagos && <SelectorPeriodo planes={oferta?.planes} periodo={periodo} alCambiar={establecerPeriodo} />}
      <div className="rejilla-planes">{oferta?.planes?.map((plan) =>
        <TarjetaPlan key={plan.codigo} plan={plan} periodo={pagos ? periodo : 'mensual'}
          actual={plan.codigo === actual?.plan.codigo} accion={botonDe(plan)} />)}</div>
      {elegido && <section className="tarjeta padding confirmar-plan" aria-labelledby="titulo-confirmar-plan">
        <h2 id="titulo-confirmar-plan">{cobra ? `Pagar el plan ${elegido.nombre}` : `Cambiar al plan ${elegido.nombre}`}</h2>
        {cobra ? <>
          <p className="resumen-pago">{NOMBRE_PERIODO[periodo]} · <strong>{precio(elegido, periodo)}</strong> · activo
            hasta el {fecha(vencimientoEstimado(actual, elegido, periodo))}</p>
          {actual.plan.codigo !== elegido.codigo && actual.plan.precio_mensual > 0 &&
            <p className="descripcion">Reemplaza al plan {actual.plan.nombre} desde que se confirma el pago;
              los días que le queden no se trasladan.</p>}
          <p className="nota-plan">Modo de prueba: no se realiza ningún cobro real.</p>
        </> : <>
          <p className="descripcion">El plan define el modelo de IA, las cuentas internas y las herramientas de gestión disponibles.</p>
          <p className="nota-plan">{pagos ? 'El plan gratuito se aplica de inmediato.' : 'Pago simulado: no se realiza ningún cobro.'}</p>
        </>}
        <div className="acciones-encabezado">
          <button type="button" className="btn btn-primary" disabled={guardando} onClick={confirmar}>
            {cobra ? (guardando ? 'Abriendo el pago…' : 'Ir a pagar')
              : (guardando ? 'Guardando…' : 'Confirmar cambio de plan')}</button>
          <button type="button" className="btn btn-secondary" onClick={() => establecerElegido(null)}>Cancelar</button></div>
      </section>}
      {pagos && <HistorialPagos alVerificar={verificar} ocupado={guardando} />}
    </Estado></>;
}
