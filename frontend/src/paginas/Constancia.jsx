import { useEffect } from 'react';
import { Link, useParams } from 'react-router';
import { ArrowLeft, CircleCheck, Printer } from 'lucide-react';
import { Encabezado, Estado } from '../componentes/Estado';
import { LogoMarca } from '../componentes/LogoMarca';
import { usarDatos } from '../hooks/usarDatos';
import { servicioDatos } from '../servicios/servicioDatos';
import { fecha } from './Planes';

const DIAS = { mensual: 30, anual: 365 };
const PERIODO = { mensual: 'Suscripción mensual', anual: 'Suscripción anual' };

const importe = (monto) => `S/ ${Number(monto).toLocaleString('es-PE',
  { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

const momento = (valor) => new Date(valor).toLocaleString('es-PE',
  { timeZone: 'America/Lima', dateStyle: 'long', timeStyle: 'short' });

export const numeroDeConstancia = (pago) => `UC-${pago.id.slice(0, 8).toUpperCase()}`;

/** La hoja de la constancia: es lo único que sale al imprimir o guardar como PDF. */
function Hoja({ pago }) {
  const numero = numeroDeConstancia(pago);
  // En una renovación la vigencia empieza donde terminaba la anterior: se cuenta desde el final.
  const desde = new Date(new Date(pago.vence_en).getTime() - DIAS[pago.periodo] * 86400000);
  return <article className="recibo" aria-label={`Constancia ${numero}`}>
    <header className="recibo-cabecera">
      <div className="recibo-marca">
        <LogoMarca />
        <div><strong>UrbanCloud <b>AI</b></strong><span>Ciudad mejor conectada</span></div>
      </div>
      <div className="recibo-numero"><span>Constancia de pago</span><strong>{numero}</strong></div>
    </header>

    <div className="recibo-cuerpo">
      <div className="recibo-total">
        <div><span>Total pagado</span><strong>{importe(pago.monto)}</strong></div>
        <p className="recibo-sello"><CircleCheck size={18} aria-hidden="true" />Pago aprobado</p>
      </div>

      <dl className="recibo-datos">
        <div><dt>Fecha de compra</dt><dd>{momento(pago.fecha)}</dd></div>
        <div><dt>Medio de pago</dt><dd>Mercado Pago</dd></div>
        {pago.operacion && <div><dt>N.º de operación</dt><dd>{pago.operacion}</dd></div>}
      </dl>

      <table className="recibo-detalle">
        <thead><tr><th scope="col">Concepto</th><th scope="col">Vigencia</th><th scope="col">Importe</th></tr></thead>
        <tbody><tr>
          <td><strong>Plan {pago.nombre}</strong><span>{PERIODO[pago.periodo]}</span></td>
          <td>{fecha(desde)} al {fecha(pago.vence_en)}</td>
          <td>{importe(pago.monto)}</td>
        </tr></tbody>
        <tfoot><tr><th scope="row" colSpan={2}>Total</th><td>{importe(pago.monto)}</td></tr></tfoot>
      </table>
    </div>

    <footer className="recibo-pie">
      <strong>Gracias por confiar en UrbanCloud AI.</strong>
      <span>Documento informativo: no reemplaza a la boleta ni a la factura.</span>
    </footer>
  </article>;
}

/** Constancia de un pago aprobado, dentro de la aplicación y con vuelta a «Mi plan». */
export function PaginaConstancia() {
  const { id } = useParams();
  const { datos, cargando, error, recargar } = usarDatos(servicioDatos.pagos, []);
  const pago = datos?.pagos?.find((item) => item.id === id && item.estado === 'APROBADO');
  const nombre = pago && numeroDeConstancia(pago);

  useEffect(() => { document.documentElement.scrollTop = 0; }, []);

  // El navegador propone el título como nombre del PDF.
  useEffect(() => {
    if (!nombre) return undefined;
    const anterior = document.title;
    document.title = `Constancia ${nombre} - UrbanCloud AI`;
    return () => { document.title = anterior; };
  }, [nombre]);

  const volver = <Link className="btn btn-secondary" to="/administrador/plan" state={{ historial: true }}>
    <ArrowLeft size={16} aria-hidden="true" />Volver a Mi plan</Link>;

  return <div className="vista-constancia">
    <Encabezado seccion="MI PLAN" titulo="Constancia de pago" descripcion="El detalle de tu pago."
      accion={<>{volver}{pago && <button type="button" className="btn btn-primary" onClick={() => window.print()}>
        <Printer size={16} aria-hidden="true" />Imprimir o guardar PDF</button>}</>} />
    <Estado cargando={cargando} error={error} alReintentar={recargar}>
      {pago ? <>
        {/* Sin margen de página el navegador no añade fecha ni dirección al PDF. Solo en esta vista. */}
        <style>{'@page { size: A4; margin: 0; }'}</style>
        <Hoja pago={pago} />
      </> : <div className="estado-panel">No encontramos esa constancia.</div>}
    </Estado>
  </div>;
}
