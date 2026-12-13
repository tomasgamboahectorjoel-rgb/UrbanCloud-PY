import { useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';
import { Printer, X } from 'lucide-react';
import { LogoMarca } from './LogoMarca';

/**
 * Constancia de un pago aprobado, en una ventana sobre el historial. No es un comprobante
 * tributario. Va fuera de #root para poder imprimirla (o guardarla como PDF) ella sola.
 */
export function Constancia({ monto, filas, alCerrar }) {
  const cerrar = useRef(null);
  const salir = useRef(alCerrar);
  salir.current = alCerrar;

  useEffect(() => {
    const origen = document.activeElement;
    const fondo = document.getElementById('root');
    fondo?.setAttribute('inert', '');
    document.body.style.overflow = 'hidden';
    cerrar.current?.focus();
    const alTeclear = (evento) => { if (evento.key === 'Escape') salir.current(); };
    document.addEventListener('keydown', alTeclear);
    return () => {
      document.removeEventListener('keydown', alTeclear);
      document.body.style.overflow = '';
      fondo?.removeAttribute('inert');
      origen?.focus?.();
    };
  }, []);

  return createPortal(
    <div className="modal-fondo constancia-fondo"
      onMouseDown={(evento) => { if (evento.target === evento.currentTarget) alCerrar(); }}>
      <section className="tarjeta modal-constancia" role="dialog" aria-modal="true" aria-labelledby="titulo-constancia">
        <header>
          <LogoMarca />
          <div><h2 id="titulo-constancia">Constancia de pago</h2><span>UrbanCloud AI</span></div>
          <button type="button" className="constancia-cerrar" aria-label="Cerrar" ref={cerrar} onClick={alCerrar}>
            <X size={18} aria-hidden="true" /></button>
        </header>
        <div className="constancia-monto">
          <strong>{monto}</strong><span className="insignia insignia-verde">Pago aprobado</span></div>
        <dl>{filas.map(([nombre, valor]) => <div key={nombre}><dt>{nombre}</dt><dd>{valor}</dd></div>)}</dl>
        <p className="constancia-nota">Documento informativo: no reemplaza a la boleta ni a la factura.</p>
        <div className="constancia-acciones">
          <button type="button" className="btn btn-primary" onClick={() => window.print()}>
            <Printer size={16} aria-hidden="true" />Imprimir o guardar PDF</button>
        </div>
      </section>
    </div>, document.body);
}
