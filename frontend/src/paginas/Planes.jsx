import { Fragment, useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router';
import { ArrowLeft, Check, ChevronDown, Download, Lock, X } from 'lucide-react';
import { Constancia } from '../componentes/Constancia';
import { Aviso, Encabezado, Estado, TarjetasResumen } from '../componentes/Estado';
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
const RUTA_PLAN = '/administrador/plan';
const RUTA_ELEGIR = '/administrador/plan/elegir';
const DIA = 86400000;
const ID_DE_COBRO = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export const soles = (monto) => `S/ ${Number(monto).toLocaleString('es-PE', { maximumFractionDigits: 0 })}`;

export const precio = (plan, periodo = 'mensual') => (plan.precio_mensual > 0
  ? soles(periodo === 'anual' ? plan.precio_anual : plan.precio_mensual) : 'Gratis');

export const fecha = (valor, mes = '2-digit') => new Date(valor).toLocaleDateString('es-PE',
  { timeZone: 'America/Lima', day: mes === 'long' ? 'numeric' : '2-digit', month: mes, year: 'numeric' });

/** Días completos o empezados que faltan para una fecha. */
export const diasRestantes = (vence) => Math.max(0, Math.ceil((new Date(vence).getTime() - Date.now()) / DIA));

/** Primer plan, en orden, que incluye la función; sirve para decir «disponible desde…». */
export function planMinimo(planes, funcion) {
  return planes?.find((plan) => plan.funciones?.[funcion])?.nombre;
}

export function caracteristicas(plan) {
  const lineas = [NIVELES_IA[plan.nivel_ia] || `IA ${plan.nivel_ia}`,
    `Hasta ${plan.limites?.cuentas_internas} cuentas internas activas`,
    'Ciudadanos sin costo y sin límite de reportes'];
  Object.entries(plan.funciones || {}).forEach(([clave, activa]) => {
    if (activa) lineas.push(ETIQUETAS_FUNCION[clave] || clave);
  });
  return lineas;
}

const Lista = ({ plan, clase = '' }) => <ul className={`lista-plan ${clase}`}>{caracteristicas(plan).map((linea) =>
  <li key={linea}><Check size={15} aria-hidden="true" />{linea}</li>)}</ul>;

// Lo que ningún plan limita: se marca en todos.
const EN_TODOS_LOS_PLANES = [
  'Ciudadanos sin costo y sin límite de reportes',
  'Cada reporte validado con IA',
  'Reportes con foto y ubicación en el mapa',
  'Revisión, asignación y cierre por el equipo',
  'Seguimiento del caso y notificaciones',
];

const Marca = ({ incluido }) => (incluido
  ? <Check className="si" size={17} role="img" aria-label="Incluido" />
  : <X className="no" size={17} role="img" aria-label="No incluido" />);

/** Botón que despliega la tabla con lo que ofrece y lo que no ofrece cada plan. */
export function ComparacionPlanes({ planes, periodo = 'mensual', claseBoton = 'btn btn-secondary' }) {
  const [abierta, establecerAbierta] = useState(false);
  if (!planes?.length) return null;
  const funciones = [...new Set([...Object.keys(ETIQUETAS_FUNCION),
    ...planes.flatMap((plan) => Object.keys(plan.funciones || {}))])]
    .filter((clave) => planes.some((plan) => clave in (plan.funciones || {})));
  const filas = [
    ['Precio', (plan) => `${precio(plan, periodo)}${plan.precio_mensual > 0
      ? (periodo === 'anual' ? ' al año' : ' al mes') : ''}`],
    ['Modelo de inteligencia artificial', (plan) => NIVELES_IA[plan.nivel_ia] || `IA ${plan.nivel_ia}`],
    ['Cuentas internas activas', (plan) => `Hasta ${plan.limites?.cuentas_internas}`],
    ...EN_TODOS_LOS_PLANES.map((nombre) => [nombre, () => <Marca incluido />]),
    ...funciones.map((clave) => [ETIQUETAS_FUNCION[clave] || clave,
      (plan) => <Marca incluido={Boolean(plan.funciones?.[clave])} />]),
  ];
  return <div className="comparacion-planes">
    <button type="button" className={`${claseBoton} boton-comparar`} aria-expanded={abierta}
      onClick={() => establecerAbierta(!abierta)}>
      {abierta ? 'Ocultar detalles' : 'Ver más detalles'}<ChevronDown size={16} aria-hidden="true" /></button>
    {abierta && <div className="tabla-comparacion"><table>
      <caption>Comparación de planes</caption>
      <thead><tr><th scope="col">Qué ofrece</th>
        {planes.map((plan) => <th scope="col" key={plan.codigo}>{plan.nombre}</th>)}</tr></thead>
      <tbody>{filas.map(([nombre, valor]) => <tr key={nombre}><th scope="row">{nombre}</th>
        {planes.map((plan) => <td key={plan.codigo}>{valor(plan)}</td>)}</tr>)}</tbody>
    </table></div>}
  </div>;
}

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

function Precio({ plan, periodo }) {
  const anual = periodo === 'anual' && plan.precio_anual > 0;
  return <p className="precio-plan"><strong>{precio(plan, anual ? 'anual' : 'mensual')}</strong>
    {plan.precio_mensual > 0 && <small>{anual ? ' al año' : ' al mes'}</small>}
    {anual && <small className="precio-equivalente">Equivale a {soles(plan.precio_anual / 12)} al mes</small>}</p>;
}

export function TarjetaPlan({ plan, actual = false, accion = null, periodo = 'mensual' }) {
  return <article className={`tarjeta padding tarjeta-plan${actual ? ' plan-actual' : ''}`}>
    <header><h2>{plan.nombre}</h2>{actual && <span className="insignia insignia-verde">Plan actual</span>}</header>
    <Precio plan={plan} periodo={periodo} />
    <p className="descripcion">{plan.descripcion}</p>
    <Lista plan={plan} />
    {accion}
  </article>;
}

/** Precios dentro de la portada: al elegir uno se entra como administrador y se llega al pago. */
export function SeccionPlanes() {
  const { datos, cargando, error } = usarDatos(servicioDatos.planes, []);
  const [periodo, establecerPeriodo] = useState('mensual');
  if (cargando) return <p className="lp-plan-nota" role="status">Cargando planes…</p>;
  if (error || !datos?.planes?.length) {
    return <p className="lp-plan-nota">Los planes no están disponibles en este momento.</p>;
  }
  return <>
    <SelectorPeriodo planes={datos.planes} periodo={periodo} alCambiar={establecerPeriodo} />
    <div className="lp-plan-grid">{datos.planes.map((plan) => {
      const pagado = plan.precio_mensual > 0;
      const destino = `${RUTA_ELEGIR}?plan=${plan.codigo}&periodo=${periodo}`;
      return <article className="lp-plan-card" key={plan.codigo}>
        <h3>{plan.nombre}</h3>
        <Precio plan={plan} periodo={periodo} />
        <p>{plan.descripcion}</p>
        <Lista plan={plan} />
        <Link className={`lp-btn ${pagado ? 'lp-btn-blue' : 'lp-btn-light'}`} to="/login"
          state={{ desde: destino }}>Elegir {plan.nombre}</Link>
      </article>;
    })}</div>
    <ComparacionPlanes planes={datos.planes} periodo={periodo} claseBoton="lp-btn lp-btn-light" />
  </>;
}

/** Aviso que reemplaza una pantalla cuando el plan vigente no incluye la función. */
export function FuncionBloqueada({ funcion, titulo }) {
  const { datos } = usarDatos(servicioDatos.planes, []);
  const desde = planMinimo(datos?.planes, funcion);
  return <section className="tarjeta padding bloqueo-plan" role="status">
    <Lock size={22} aria-hidden="true" />
    <h2>{titulo}</h2>
    <p>Tu plan actual no incluye esta función{desde ? <>; está disponible desde el plan <strong>{desde}</strong></> : ''}.</p>
    <Link to={RUTA_ELEGIR} className="btn btn-primary">Mejorar plan</Link>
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

function avisoDeResultado(pago) {
  if (pago.enlace_vencido) {
    return { tipo: 'advertencia', texto: 'El enlace de pago venció y no se registró ningún pago. Si quieres pagar, genera uno nuevo.' };
  }
  if (pago.sin_intento) {
    return { tipo: 'advertencia', texto: 'No se registró ningún pago. Si saliste antes de pagar, puedes intentarlo de nuevo.' };
  }
  if (pago.estado === 'APROBADO') {
    return { tipo: 'exito', texto: `Pago aprobado: el plan ${pago.nombre} está activo hasta el ${fecha(pago.vence_en)}.` };
  }
  if (pago.estado === 'RECHAZADO') {
    return { tipo: 'error', texto: 'El pago fue rechazado. El plan no cambió; puedes intentarlo de nuevo.' };
  }
  return { tipo: 'advertencia', texto: 'El pago todavía no está confirmado. Puedes verificarlo luego en el historial.' };
}

/** Un cobro que pudo pagarse sin que la aplicación se enterara (se cerró la pestaña al pagar). */
function porConfirmar(pago) {
  const margen = pago.sin_intento ? DIA : 7 * DIA; // un pago en revisión puede tardar días
  return pago.estado !== 'APROBADO' && Date.now() - new Date(pago.fecha).getTime() < margen;
}

const enRevision = (pago) => pago.estado === 'PENDIENTE' && pago.sin_intento === false;

/** Al entrar, pregunta por los cobros sin confirmar: no depende de volver desde la pasarela.
 *  Devuelve el pago que sigue en revisión, si hay alguno. */
function usarPagosSinRegistrar(activo, alEncontrar) {
  const hecho = useRef(false);
  const [revision, establecerRevision] = useState(null);
  useEffect(() => {
    if (!activo || hecho.current) return;
    hecho.current = true;
    (async () => {
      const { pagos } = await servicioDatos.pagos();
      const dudosos = (pagos || []).filter(porConfirmar).slice(0, 5).reverse();
      // Se avisa con lo que ya se sabe y se corrige con lo que responda la pasarela.
      establecerRevision(dudosos.findLast(enRevision) || null);
      let encontrado;
      let sigueEnRevision = null;
      // Del más antiguo al más reciente: si se pagaron varios, manda el último.
      for (const pago of dudosos) {
        const resultado = await servicioDatos.verificarPago(pago.id).catch(() => null);
        if (resultado?.estado === 'APROBADO') encontrado = resultado;
        else if (enRevision(resultado || pago)) sigueEnRevision = pago;
      }
      establecerRevision(sigueEnRevision);
      if (encontrado) alEncontrar(encontrado);
    })().catch(() => {}); // si no se puede preguntar ahora, se reintenta en la próxima visita
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activo]);
  return revision;
}

const avisoDeRevision = (pago) => `Tienes un pago de ${soles(pago.monto)} (plan ${pago.nombre}) en revisión. ${
  ''}Si vuelves a pagar y ese también se aprueba, serán dos cobros.`;

const avisoDeHallazgo = (pago) => `Confirmamos un pago que no se había registrado: el plan ${
  pago.nombre} está activo hasta el ${fecha(pago.vence_en)}.`;

const momento = (valor) => new Date(valor).toLocaleString('es-PE',
  { timeZone: 'America/Lima', dateStyle: 'long', timeStyle: 'short' });

function filasDeConstancia(pago) {
  return [
    ['N.º de constancia', `UC-${pago.id.slice(0, 8).toUpperCase()}`],
    ['Fecha de compra', momento(pago.fecha)],
    ['Plan', pago.nombre],
    ['Periodo', NOMBRE_PERIODO[pago.periodo]],
    pago.vence_en && ['Activo hasta', fecha(pago.vence_en, 'long')],
    pago.operacion && ['N.º de operación', pago.operacion],
  ].filter(Boolean);
}

function HistorialPagos({ alVerificar, ocupado }) {
  const { datos, cargando, error, recargar } = usarDatos(servicioDatos.pagos, []);
  const [abierto, establecerAbierto] = useState(null);
  const [vistos, establecerVistos] = useState([]); // quedan montados para poder plegarse con suavidad
  const alternar = (id) => {
    establecerAbierto(abierto === id ? null : id);
    if (!vistos.includes(id)) establecerVistos([...vistos, id]);
  };
  return <section className="historial-pagos" aria-labelledby="titulo-historial">
    <h2 id="titulo-historial">Historial de pagos</h2>
    <Estado cargando={cargando} error={error} alReintentar={recargar}>
      {datos?.pagos?.length ? <div className="tarjeta tabla-contenedor"><table>
        <thead><tr><th>Fecha</th><th>Plan</th><th>Periodo</th><th>Monto</th><th>Estado</th><th></th></tr></thead>
        <tbody>{datos.pagos.map((pago) => {
          const [etiqueta, tono] = pago.enlace_vencido ? ['Vencido', 'azul']
            : ESTADOS_PAGO[pago.estado] || [pago.estado, 'azul'];
          const desplegado = abierto === pago.id;
          return <Fragment key={pago.id}><tr>
            <td>{fecha(pago.fecha)}</td><td>{pago.nombre}</td><td>{NOMBRE_PERIODO[pago.periodo]}</td>
            <td>{soles(pago.monto)}</td><td><span className={`insignia insignia-${tono}`}>{etiqueta}</span></td>
            <td>{pago.estado === 'APROBADO'
              ? <button type="button" className="enlace-tabla boton-detalle" aria-expanded={desplegado}
                aria-controls={vistos.includes(pago.id) ? `constancia-${pago.id}` : undefined}
                onClick={() => alternar(pago.id)}>{desplegado ? 'Ocultar detalles' : 'Ver detalles'}
                <ChevronDown size={14} aria-hidden="true" /></button>
              : <button type="button" className="enlace-tabla" disabled={ocupado}
                onClick={() => alVerificar(pago.id)}>Verificar</button>}</td>
          </tr>
          {vistos.includes(pago.id) && <tr className="fila-constancia"><td colSpan={6}>
            <Constancia id={`constancia-${pago.id}`} abierta={desplegado} monto={soles(pago.monto)}
              filas={filasDeConstancia(pago)} /></td></tr>}
          </Fragment>;
        })}</tbody></table></div>
        : <div className="estado-panel">Todavía no hay pagos.</div>}
    </Estado>
  </section>;
}

/** Cuánto le queda al plan y qué día vence. */
function Vigencia({ actual }) {
  const pagado = actual.plan.precio_mensual > 0;
  if (!pagado || !actual.vence_en) {
    return <div className="plan-vigencia">
      <span>Vigencia</span><strong className="texto">Sin vencimiento</strong>
      <small>{pagado ? 'Plan asignado al instalar la plataforma.' : 'El plan gratuito no vence.'}</small></div>;
  }
  const dias = diasRestantes(actual.vence_en);
  return <div className={`plan-vigencia${dias <= 7 ? ' pronto' : ''}`}>
    <span>Te {dias === 1 ? 'queda' : 'quedan'}</span>
    <strong>{dias} {dias === 1 ? 'día' : 'días'}</strong>
    <small>Vence el {fecha(actual.vence_en, 'long')}</small></div>;
}

/** «Mi plan»: solo el plan contratado, su vigencia y los pagos. Elegir otro va en su propia pantalla. */
export function MiPlan() {
  const { datos: actual, cargando, error, recargar } = usarDatos(servicioDatos.suscripcion, []);
  const { datos: oferta } = usarDatos(servicioDatos.planes, []);
  const [parametros, establecerParametros] = useSearchParams();
  const ubicacion = useLocation();
  const [mensaje, establecerMensaje] = useState({ texto: ubicacion.state?.mensaje || '', tipo: 'exito' });
  const [verificando, establecerVerificando] = useState(false);
  const retornoAtendido = useRef(false);
  const pagos = Boolean(actual?.pagos_activos);
  // Al volver de la pasarela ya se verifica ese cobro: no se pregunta por los demás a la vez.
  const volvio = useRef(parametros.has('pago'));
  usarPagosSinRegistrar(pagos && !volvio.current, (pago) => {
    establecerMensaje({ texto: avisoDeHallazgo(pago), tipo: 'exito' });
    recargar();
  });

  async function verificar(id, alVolver = false) {
    establecerVerificando(true);
    establecerMensaje({ texto: 'Confirmando tu pago…', tipo: 'info' });
    try {
      establecerMensaje(avisoDeResultado(await servicioDatos.verificarPago(id)));
      recargar();
      return true;
    } catch (fallo) {
      const reintentable = alVolver && (!fallo.estado || fallo.estado >= 500);
      establecerMensaje({ tipo: 'error', texto: reintentable
        ? `${fallo.message} Recarga la página para volver a confirmar el pago.` : fallo.message });
      return false;
    } finally { establecerVerificando(false); }
  }

  // Regreso desde la pasarela: la dirección trae el pago; el resultado lo decide el servidor.
  useEffect(() => {
    const id = parametros.get('pago');
    if (!id || retornoAtendido.current) return;
    retornoAtendido.current = true;
    const limpiar = () => establecerParametros({}, { replace: true });
    // La dirección la puede escribir cualquiera y el identificador pasa a formar parte de una
    // petición con la sesión del administrador: solo se usa si tiene la forma esperada.
    if (!ID_DE_COBRO.test(id)) { limpiar(); return; }
    // Se limpia la dirección solo si hubo respuesta: si falla, recargar vuelve a intentarlo.
    verificar(id, true)
      .then((confirmado) => { if (confirmado) limpiar(); });
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [parametros]);

  const hayMejor = oferta?.planes?.some((plan) => plan.orden > actual?.plan.orden);
  const renovable = pagos && actual.plan.precio_mensual > 0 && actual.vence_en;

  return <><Encabezado seccion="ADMINISTRADOR" titulo="Mi plan"
    descripcion="El plan contratado por tu institución, su vigencia y sus pagos." />
    <Aviso mensaje={mensaje.texto} tipo={mensaje.tipo} />
    <Estado cargando={cargando} error={error} alReintentar={recargar}>
      {actual && <>
        {pagos && actual.plan_vencido && <Aviso tipo="advertencia"
          mensaje={`Tu plan ${actual.plan_vencido} venció el ${fecha(actual.vence_en)}: la institución está en ${actual.plan.nombre}.`} />}
        <section className="tarjeta padding plan-resumen" aria-labelledby="titulo-mi-plan">
          <div>
            <h2 id="titulo-mi-plan">Plan {actual.plan.nombre}
              <span className="insignia insignia-verde">Activo</span></h2>
            <Precio plan={actual.plan} periodo={actual.periodo || 'mensual'} />
            <p className="descripcion">{actual.plan.descripcion}</p>
          </div>
          <Vigencia actual={actual.plan_vencido ? { ...actual, vence_en: null } : actual} />
          <div className="plan-acciones">
            <Link className="btn btn-primary" to={RUTA_ELEGIR}>{hayMejor === false ? 'Cambiar de plan' : 'Mejorar plan'}</Link>
            {renovable && !actual.plan_vencido && <Link className="btn btn-secondary"
              to={`${RUTA_ELEGIR}?plan=${actual.plan.codigo}&periodo=${actual.periodo || 'mensual'}`}>Renovar</Link>}
          </div>
        </section>
        <TarjetasResumen elementos={[
          ['Reportes este mes', actual.uso.reportes, 'Solo informativo, sin tope'],
          ['Cuentas internas', `hasta ${actual.plan.limites.cuentas_internas}`, 'Activas a la vez'],
        ]} />
        <section className="tarjeta padding" aria-labelledby="titulo-incluye">
          <h2 id="titulo-incluye">Lo que incluye tu plan</h2>
          <Lista plan={actual.plan} clase="en-columnas" />
        </section>
        {pagos && <HistorialPagos alVerificar={verificar} ocupado={verificando} />}
      </>}
    </Estado></>;
}

/** Fecha hasta la que quedaría activo el plan si el pago se aprobara ahora. */
function vencimientoEstimado(actual, plan, periodo) {
  const vence = actual.vence_en ? new Date(actual.vence_en).getTime() : 0;
  const renueva = actual.plan.codigo === plan.codigo && vence > Date.now();
  return new Date((renueva ? vence : Date.now()) + DIAS[periodo] * DIA);
}

const irEnElNavegador = (url) => window.location.assign(url);

/** Elegir plan y confirmar. La elección va en la dirección: se puede volver atrás y enlazar. */
export function ElegirPlan({ irA = irEnElNavegador }) {
  const { datos: actual, cargando, error, recargar } = usarDatos(servicioDatos.suscripcion, []);
  const { datos: oferta, cargando: cargandoPlanes, error: errorPlanes, recargar: recargarPlanes } =
    usarDatos(servicioDatos.planes, []);
  const [parametros, establecerParametros] = useSearchParams();
  const navegar = useNavigate();
  const [fallo, establecerFallo] = useState('');
  const [guardando, establecerGuardando] = useState(false);
  const pedido = parametros.get('periodo') === 'anual' ? 'anual' : 'mensual';
  const pagos = Boolean(actual?.pagos_activos);
  const [hallazgo, establecerHallazgo] = useState('');
  // Antes de dejar pagar otra vez, se pregunta por lo que pudo quedar cobrado sin registrar.
  const revision = usarPagosSinRegistrar(pagos, (pago) => {
    establecerHallazgo(avisoDeHallazgo(pago));
    recargar();
  });

  const esActual = (plan) => plan.codigo === actual?.plan.codigo;
  /** El plan actual solo se puede volver a pagar si tiene fecha de vencimiento. */
  const disponible = (plan) => !esActual(plan) || Boolean(pagos && plan.precio_mensual > 0 && actual.vence_en);
  const elegido = actual && oferta?.planes?.find((plan) => plan.codigo === parametros.get('plan') && disponible(plan));
  const cobra = pagos && elegido?.precio_mensual > 0;
  // Un enlace antiguo puede pedir el pago anual de un plan que ya no lo ofrece.
  const periodo = elegido && !(elegido.precio_anual > 0) ? 'mensual' : pedido;

  // Lo que el usuario tiene delante. Si cambia mientras se crea el cobro, no se le lleva a pagar.
  const enPantalla = useRef('');
  enPantalla.current = `${elegido?.codigo}|${periodo}`;
  const montada = useRef(true);
  useEffect(() => {
    montada.current = true;
    // Al volver con «Atrás», el navegador puede restaurar la página con el botón bloqueado.
    const restaurar = (evento) => { if (evento.persisted) establecerGuardando(false); };
    window.addEventListener('pageshow', restaurar);
    return () => { montada.current = false; window.removeEventListener('pageshow', restaurar); };
  }, []);

  const irAPaso = (plan, forma = periodo) => {
    establecerFallo('');
    establecerParametros({ ...(plan && { plan }), periodo: forma }, { replace: plan === parametros.get('plan') });
  };

  async function confirmar() {
    establecerGuardando(true);
    establecerFallo('');
    try {
      if (cobra) {
        const eleccion = enPantalla.current;
        const cobro = await servicioDatos.crearPago(elegido.codigo, periodo);
        if (!montada.current) return;
        if (enPantalla.current !== eleccion) establecerGuardando(false);
        else irA(cobro.url); // la página se abandona: el botón sigue deshabilitado
        return;
      }
      const respuesta = await servicioDatos.cambiarPlan(elegido.codigo);
      navegar(RUTA_PLAN, { state: { mensaje: respuesta.mensaje } });
    } catch (problema) {
      establecerFallo(problema.message);
      establecerGuardando(false);
    }
  }

  /** Qué se pierde al confirmar: los cambios entre planes de pago no tienen vuelta atrás. */
  function perdida() {
    if (!pagos || !elegido || esActual(elegido) || !(actual.plan.precio_mensual > 0)) return '';
    const nombre = actual.plan.nombre;
    if (!actual.vence_en) {
      return `Tu plan ${nombre} no tiene vencimiento. Si lo reemplazas, para volver a él tendrás que pagarlo.`;
    }
    const dias = diasRestantes(actual.vence_en);
    const restante = dias === 1 ? 'el día que le queda' : `los ${dias} días que le quedan`;
    return cobra
      ? `Reemplaza al plan ${nombre} desde que se confirma el pago: pierdes ${restante}.`
      : `Se aplica de inmediato: pierdes ${restante} a ${nombre} y para volver tendrás que pagar de nuevo.`;
  }

  const textoBoton = (plan) => {
    if (esActual(plan)) return disponible(plan) ? 'Renovar' : 'Tu plan';
    return `Elegir ${plan.nombre}`;
  };

  return <><Encabezado seccion="MI PLAN" titulo={elegido ? 'Confirmar plan' : 'Elegir plan'}
    descripcion={elegido ? 'Revisa el detalle antes de continuar.'
      : `Tu plan actual es ${actual?.plan.nombre || '…'}. Elige el que necesita tu institución.`}
    accion={<Link className="btn btn-secondary" to={RUTA_PLAN}><ArrowLeft size={16} aria-hidden="true" />Volver a Mi plan</Link>} />
    <Aviso mensaje={fallo} tipo="error" />
    <Aviso mensaje={hallazgo} tipo="exito" />
    <Aviso mensaje={revision && (!elegido || cobra) ? avisoDeRevision(revision) : ''} tipo="advertencia" />
    <Estado cargando={cargando || cargandoPlanes} error={error || errorPlanes}
      alReintentar={() => { recargar(); recargarPlanes(); }}>
      {actual && !elegido && <>
        {pagos && <SelectorPeriodo planes={oferta?.planes} periodo={periodo}
          alCambiar={(forma) => establecerParametros({ periodo: forma }, { replace: true })} />}
        <div className="rejilla-planes">{oferta?.planes?.map((plan) =>
          <TarjetaPlan key={plan.codigo} plan={plan} periodo={pagos ? periodo : 'mensual'} actual={esActual(plan)}
            accion={<button type="button" className="btn btn-primary" disabled={!disponible(plan)}
              onClick={() => irAPaso(plan.codigo)}>{textoBoton(plan)}</button>} />)}</div>
        <ComparacionPlanes planes={oferta?.planes} periodo={pagos ? periodo : 'mensual'} />
      </>}
      {elegido && <section className="tarjeta padding paso-pago" aria-labelledby="titulo-confirmar-plan">
        <h2 id="titulo-confirmar-plan">Plan {elegido.nombre}</h2>
        {cobra && <SelectorPeriodo planes={[elegido]} periodo={periodo}
          alCambiar={(forma) => irAPaso(elegido.codigo, forma)} />}
        <Precio plan={elegido} periodo={cobra ? periodo : 'mensual'} />
        {cobra ? <p>Activo hasta el <strong>{fecha(vencimientoEstimado(actual, elegido, periodo), 'long')}</strong>.</p>
          : !perdida() && <p className="descripcion">{pagos ? 'El plan gratuito se aplica de inmediato.'
            : 'Pago simulado: no se realiza ningún cobro.'}</p>}
        <Aviso mensaje={perdida()} tipo="advertencia" />
        <Lista plan={elegido} />
        {cobra && actual.minutos_enlace > 0 && <p className="nota-plan">
          El enlace de pago vence en {actual.minutos_enlace} {actual.minutos_enlace === 1 ? 'minuto' : 'minutos'}.</p>}
        <div className="acciones-encabezado">
          <button type="button" className="btn btn-primary" disabled={guardando} onClick={confirmar}>
            {cobra ? (guardando ? 'Abriendo el pago…' : 'Ir a pagar')
              : (guardando ? 'Guardando…' : 'Confirmar cambio de plan')}</button>
          <button type="button" className="btn btn-secondary" disabled={guardando}
            onClick={() => irAPaso(null)}>Ver los demás planes</button></div>
      </section>}
    </Estado></>;
}
