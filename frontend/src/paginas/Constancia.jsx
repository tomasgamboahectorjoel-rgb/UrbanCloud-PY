import { useEffect } from 'react';
import { Link, useParams } from 'react-router';
import { ArrowLeft, CircleCheck, CreditCard, Printer, Smartphone, Wallet } from 'lucide-react';
import { Estado } from '../componentes/Estado';
import { LogoMarca } from '../componentes/LogoMarca';
import { usarDatos } from '../hooks/usarDatos';
import { usarInstitucion } from '../contexto/Institucion';
import { servicioDatos } from '../servicios/servicioDatos';
import { fecha } from './Planes';

const DIAS = { mensual: 30, anual: 365 };
const PERIODO = { mensual: 'Mensual', anual: 'Anual' };
const PROVEEDOR = 'Mercado Pago';
const TARJETAS = { credit_card: 'Tarjeta de crédito', debit_card: 'Tarjeta de débito', prepaid_card: 'Tarjeta prepago' };
const MARCAS = {
  visa: 'Visa', debvisa: 'Visa', master: 'Mastercard', debmaster: 'Mastercard',
  amex: 'American Express', diners: 'Diners Club',
};

/** Con qué se pagó, a partir de «tipo:medio» tal como lo informa la pasarela. */
export function medioDePago(medio) {
  if (!medio) return null;
  const [tipo, id] = medio.split(':');
  if (id === 'yape') return { nombre: 'Yape', Icono: Smartphone };
  if (tipo === 'account_money') return { nombre: `Saldo en ${PROVEEDOR}`, Icono: Wallet };
  if (TARJETAS[tipo]) {
    return { nombre: MARCAS[id] ? `${TARJETAS[tipo]} ${MARCAS[id]}` : TARJETAS[tipo], Icono: CreditCard };
  }
  return { nombre: id || tipo, Icono: Wallet };
}

const importe = (monto) => `S/ ${Number(monto).toLocaleString('es-PE',
  { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

const momento = (valor) => new Date(valor).toLocaleString('es-PE',
  { timeZone: 'America/Lima', dateStyle: 'long', timeStyle: 'short' });

export const numeroDeConstancia = (pago) => `UC-${pago.id.slice(0, 8).toUpperCase()}`;

/** Lo que dicen la pantalla y la hoja impresa: se calcula una sola vez. */
function datosDe(pago) {
  // En una renovación la vigencia empieza donde terminaba la anterior: se cuenta desde el final.
  const desde = new Date(new Date(pago.vence_en).getTime() - DIAS[pago.periodo] * 86400000);
  return {
    numero: numeroDeConstancia(pago), total: importe(pago.monto), cuando: momento(pago.fecha),
    plan: `Plan ${pago.nombre}`, periodo: PERIODO[pago.periodo], medio: medioDePago(pago.medio),
    vigencia: `${fecha(desde)} al ${fecha(pago.vence_en)}`, operacion: pago.operacion,
  };
}

const Dato = ({ nombre, children }) => <div><dt>{nombre}</dt><dd>{children}</dd></div>;

const NOTA = 'Documento informativo: no reemplaza a la boleta ni a la factura.';

/**
 * En pantalla: una sola tarjeta. A la izquierda el resultado y la vigencia; a la derecha los datos,
 * sin repetir el logo (ya está en el menú y en la barra) ni los mismos datos dos veces.
 */
function Vista({ datos, institucion }) {
  const Icono = datos.medio?.Icono;
  return <article className="tarjeta constancia-pantalla" aria-label={`Constancia ${datos.numero}`}>
    <section className="constancia-total">
      <CircleCheck className="constancia-check" size={60} strokeWidth={1.5} aria-hidden="true" />
      <h2>Pago aprobado</h2>
      <strong>{datos.total}</strong>
      <span>{datos.cuando}</span>
      <div className="constancia-vigencia">
        <span>Tu plan queda activo</span><b>{datos.vigencia}</b></div>
    </section>
    <section className="constancia-detalle">
      <h2>Detalles del pago</h2>
      <dl>
        <Dato nombre="N.º de constancia">{datos.numero}</Dato>
        <Dato nombre="Institución">{institucion.nombre}</Dato>
        <Dato nombre="Plan">{datos.plan} · Suscripción {datos.periodo.toLowerCase()}</Dato>
        {datos.medio && <Dato nombre="Medio de pago">
          <Icono size={16} aria-hidden="true" />{datos.medio.nombre}</Dato>}
        <Dato nombre="Procesado por">{PROVEEDOR}</Dato>
        {datos.operacion && <Dato nombre="N.º de operación">{datos.operacion}</Dato>}
      </dl>
      <p className="constancia-nota">{NOTA}</p>
    </section>
  </article>;
}

/** Solo al imprimir o guardar como PDF: un documento a la medida de una hoja A4. */
function HojaImpresa({ datos, institucion }) {
  return <div className="hoja-impresa">
    <div className="hoja-cabecera">
      <div className="hoja-marca"><LogoMarca />
        <div><strong>UrbanCloud <b>AI</b></strong><span>Ciudad mejor conectada</span></div></div>
      <div className="hoja-titulo"><strong>Constancia de pago</strong><span>N.º {datos.numero}</span></div>
    </div>
    <div className="hoja-cuerpo">
      <div className="hoja-resumen">
        <CircleCheck size={46} strokeWidth={1.6} aria-hidden="true" />
        <span>Pago aprobado</span>
        <strong>{datos.total}</strong>
        <p>UrbanCloud AI deja constancia de que recibió el pago que se detalla a continuación.</p>
      </div>
      <div className="hoja-datos"><h2>Datos del pago</h2><dl>
        <Dato nombre="Institución">{institucion.nombre}</Dato>
        <Dato nombre="Fecha y hora">{datos.cuando}</Dato>
        {datos.medio && <Dato nombre="Medio de pago">{datos.medio.nombre}</Dato>}
        <Dato nombre="Procesado por">{PROVEEDOR}</Dato>
        {datos.operacion && <Dato nombre="N.º de operación">{datos.operacion}</Dato>}
      </dl></div>
      <table className="hoja-tabla">
        <thead><tr><th scope="col">Concepto</th><th scope="col">Vigencia</th><th scope="col">Importe</th></tr></thead>
        <tbody><tr>
          <td><strong>{datos.plan}</strong><span>Suscripción {datos.periodo.toLowerCase()}</span></td>
          <td>{datos.vigencia}</td><td>{datos.total}</td>
        </tr></tbody>
        <tfoot><tr><th scope="row" colSpan={2}>Total</th><td>{datos.total}</td></tr></tfoot>
      </table>
    </div>
    <div className="hoja-pie">
      <strong>Gracias por confiar en UrbanCloud AI.</strong>
      <span>{NOTA}</span>
    </div>
  </div>;
}

/** Constancia de un pago aprobado, dentro de la aplicación y con vuelta a «Mi plan». */
export function PaginaConstancia() {
  const { id } = useParams();
  const { institucion } = usarInstitucion();
  const { datos: historial, cargando, error, recargar } = usarDatos(servicioDatos.pagos, []);
  const pago = historial?.pagos?.find((item) => item.id === id && item.estado === 'APROBADO');
  const nombre = pago && numeroDeConstancia(pago);
  const datos = pago && datosDe(pago);

  useEffect(() => { document.documentElement.scrollTop = 0; }, []);

  // El navegador propone el título como nombre del PDF.
  useEffect(() => {
    if (!nombre) return undefined;
    const anterior = document.title;
    document.title = `Constancia ${nombre} - UrbanCloud AI`;
    return () => { document.title = anterior; };
  }, [nombre]);

  return <div className="vista-constancia">
    <div className="barra-constancia">
      <Link className="btn btn-secondary" to="/administrador/plan" state={{ historial: true }}>
        <ArrowLeft size={16} aria-hidden="true" />Volver a Mi plan</Link>
      <h1>Constancia de pago</h1>
      {pago && <button type="button" className="btn btn-primary" onClick={() => window.print()}>
        <Printer size={16} aria-hidden="true" />Imprimir o guardar PDF</button>}
    </div>
    <Estado cargando={cargando} error={error} alReintentar={recargar}>
      {datos ? <>
        {/* Sin margen de página el navegador no añade fecha ni dirección al PDF. Solo en esta vista. */}
        <style>{'@page { size: A4; margin: 0; }'}</style>
        <Vista datos={datos} institucion={institucion} />
        <HojaImpresa datos={datos} institucion={institucion} />
      </> : <div className="estado-panel">No encontramos esa constancia.</div>}
    </Estado>
  </div>;
}
