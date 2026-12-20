import { useNavigate } from 'react-router';
import { MapPin, Mail, Phone } from 'lucide-react';
import { Encabezado } from '../componentes/Estado';
import { usarInstitucion } from '../contexto/Institucion';

export function InformacionInstitucion() {
  const { institucion } = usarInstitucion();
  const navegar = useNavigate();
  const telefonoEnlace = (institucion.telefono || '').replace(/[^\d+]/g, '');
  const datos = [
    ['Teléfono', institucion.telefono, Phone, telefonoEnlace && `tel:${telefonoEnlace}`],
    ['Correo', institucion.correo, Mail, institucion.correo && `mailto:${institucion.correo}`],
    ['Dirección', institucion.direccion, MapPin, null],
  ].filter(([, valor]) => valor);
  return <><Encabezado seccion="INFORMACIÓN" titulo="Información de la institución"
    accion={<button type="button" className="btn btn-secondary" onClick={() => navegar(-1)}>Volver</button>} />
    <section className="tarjeta hero institucion-cabecera" aria-label="Institución">
      <span className="eyebrow">INSTITUCIÓN</span>
      <h2>{institucion.nombre}</h2>
      <p>Si necesitas ayuda con un reporte o tienes una consulta, comunícate por cualquiera de estos medios.</p>
    </section>
    <div className="institucion-rejilla" aria-label="Datos de contacto">
      {datos.map(([etiqueta, valor, Icono, enlace]) => <section className="tarjeta institucion-dato" key={etiqueta}>
        <span className="institucion-icono"><Icono size={22} aria-hidden="true" /></span>
        <div><small>{etiqueta}</small>
          {enlace ? <a href={enlace}>{valor}</a> : <strong>{valor}</strong>}</div></section>)}
    </div></>;
}
