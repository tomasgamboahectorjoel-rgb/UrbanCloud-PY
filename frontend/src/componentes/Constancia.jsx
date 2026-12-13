import { Printer } from 'lucide-react';
import { LogoMarca } from './LogoMarca';

/**
 * Constancia de un pago aprobado, desplegada dentro del historial. No es un comprobante
 * tributario. Al imprimir con ella abierta sale solo la constancia.
 */
export function Constancia({ id, abierta, monto, filas }) {
  return <div id={id} className={`constancia${abierta ? ' abierta' : ''}`}
    role="region" aria-label="Constancia de pago" aria-hidden={!abierta}>
    <div className="constancia-recorte">
      <div className="constancia-hoja">
        <div className="constancia-resumen">
          <LogoMarca />
          <h3>Constancia de pago</h3>
          <span>UrbanCloud AI</span>
          <strong>{monto}</strong>
          <span className="insignia insignia-verde">Pago aprobado</span>
        </div>
        <div className="constancia-datos">
          <dl>{filas.map(([nombre, valor]) => <div key={nombre}><dt>{nombre}</dt><dd>{valor}</dd></div>)}</dl>
          <footer>
            <small>Documento informativo: no reemplaza a la boleta ni a la factura.</small>
            <button type="button" className="btn btn-secondary" onClick={() => window.print()}>
              <Printer size={16} aria-hidden="true" />Imprimir o guardar PDF</button>
          </footer>
        </div>
      </div>
    </div>
  </div>;
}
