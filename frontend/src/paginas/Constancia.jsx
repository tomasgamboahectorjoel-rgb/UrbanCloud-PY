import { useEffect } from 'react';
import { Link, useParams } from 'react-router';
import { ArrowLeft, CircleCheck, CreditCard, Printer, Smartphone, Wallet } from 'lucide-react';
import { Estado } from '../componentes/Estado';
import { LogoMarca } from '../componentes/LogoMarca';
import { usarDatos } from '../hooks/usarDatos';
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

const Dato = ({ nombre, children, ancho }) => <div className={ancho ? 'ancho' : undefined}>
  <dt>{nombre}</dt><dd>{children}</dd></div>;

const Detalle = ({ datos }) => <table className="detalle-pago">
  <thead><tr><th scope="col">Concepto</th><th scope="col">Vigencia</th><th scope="col">Importe</th></tr></thead>
  <tbody><tr>
    <td><strong>{datos.plan}</strong><span>Suscripción {datos.periodo.toLowerCase()}</span></td>
    <td>{datos.vigencia}</td><td>{datos.total}</td>
  </tr></tbody>
  <tfoot><tr><th scope="row" colSpan={2}>Total</th><td>{datos.total}</td></tr></tfoot>
</table>;

const NOTA = 'Documento informativo: no reemplaza a la boleta ni a la factura.';

/** En pantalla: dos columnas que aprovechan el ancho y se ven sin desplazarse. */
function Vista({ datos }) {
  const Icono = datos.medio?.Icono;
  return <article className="constancia-pantalla" aria-label={`Constancia ${datos.numero}`}>
    <section className="constancia-total">
      <LogoMarca />
      <span>Total pagado</span>
      <strong>{datos.total}</strong>
      <p className="sello-aprobado"><CircleCheck size={16} aria-hidden="true" />Pago aprobado</p>
      <dl>
        <Dato nombre="Plan contratado">{datos.plan} · {datos.periodo}</Dato>
        <Dato nombre="Vigencia">{datos.vigencia}</Dato>
      </dl>
    </section>
    <section className="tarjeta constancia-detalle">
      <dl>
        <Dato nombre="Fecha y hora">{datos.cuando}</Dato>
        {datos.medio && <Dato nombre="Medio de pago">
          <Icono size={15} aria-hidden="true" />{datos.medio.nombre}</Dato>}
        <Dato nombre="Procesado por">{PROVEEDOR}</Dato>
        {datos.operacion && <Dato nombre="N.º de operación" ancho>{datos.operacion}</Dato>}
      </dl>
      <Detalle datos={datos} />
      <p className="constancia-nota">{NOTA}</p>
    </section>
  </article>;
}

/** Solo al imprimir o guardar como PDF: un documento a la medida de una hoja A4. */
function HojaImpresa({ datos }) {
  return <div className="hoja-impresa">
    <div className="hoja-cabecera">
      <div className="hoja-marca"><LogoMarca />
        <div><strong>UrbanCloud <b>AI</b></strong><span>Ciudad mejor conectada</span></div></div>
      <div className="hoja-titulo"><strong>Constancia de pago</strong><span>N.º {datos.numero}</span></div>
    </div>
    <div className="hoja-cuerpo">
      <LogoMarca className="hoja-marca-de-agua" />
      <div className="hoja-resumen">
        <div><p className="sello-aprobado"><CircleCheck size={17} aria-hidden="true" />Pago aprobado</p>
          <p>UrbanCloud AI deja constancia de que recibió el pago que se detalla a continuación.</p></div>
        <div className="hoja-total"><span>Total pagado</span><strong>{datos.total}</strong></div>
      </div>
      <div className="hoja-bloques">
        <div><h2>Datos del pago</h2><dl>
          <Dato nombre="Fecha y hora">{datos.cuando}</Dato>
          {datos.medio && <Dato nombre="Medio de pago">{datos.medio.nombre}</Dato>}
          <Dato nombre="Procesado por">{PROVEEDOR}</Dato>
          {datos.operacion && <Dato nombre="N.º de operación">{datos.operacion}</Dato>}
        </dl></div>
        <div><h2>Datos de la suscripción</h2><dl>
          <Dato nombre="Plan">{datos.plan}</Dato>
          <Dato nombre="Periodo">{datos.periodo}</Dato>
          <Dato nombre="Vigencia">{datos.vigencia}</Dato>
        </dl></div>
      </div>
      <Detalle datos={datos} />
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
      <div><h1>Constancia de pago</h1>{nombre && <span>N.º {nombre}</span>}</div>
      {pago && <button type="button" className="btn btn-primary" onClick={() => window.print()}>
        <Printer size={16} aria-hidden="true" />Imprimir o guardar PDF</button>}
    </div>
    <Estado cargando={cargando} error={error} alReintentar={recargar}>
      {datos ? <>
        {/* Sin margen de página el navegador no añade fecha ni dirección al PDF. Solo en esta vista. */}
        <style>{'@page { size: A4; margin: 0; }'}</style>
        <Vista datos={datos} />
        <HojaImpresa datos={datos} />
      </> : <div className="estado-panel">No encontramos esa constancia.</div>}
    </Estado>
  </div>;
}
