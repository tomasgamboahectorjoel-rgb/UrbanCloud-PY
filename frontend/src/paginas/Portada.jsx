import { useEffect, useRef, useState } from 'react';
import { Navigate, Outlet, useLocation, useNavigate } from 'react-router';
import { rutasPorRol, usarSesion } from '../contexto/Sesion';
import { LogoMarca } from '../componentes/LogoMarca';
import { destinoTrasEntrar } from '../utilidades/destino';
import { SeccionPlanes } from './Planes';
import '../estilos/portada.css';
import '../estilos/portada-ajustes.css';
import '../estilos/portada-instituciones.css';
import { VERSION } from '../utilidades/version';

export const documentos = {
  'Privacidad': (
    <>
      <p>UrbanCloud AI es una plataforma web para registrar y dar seguimiento a incidencias urbanas en Nuevo Chimbote.</p>
      <h3>Responsable del tratamiento</h3>
      <p>El responsable es el equipo desarrollador de UrbanCloud AI, estudiantes de la Universidad Nacional del Santa (UNS). Para consultas sobre privacidad o el tratamiento de datos, puedes escribir a urbancloudai@gmail.com.</p>
      <h3>Información que utilizamos</h3>
      <p>Al crear una cuenta podemos solicitar tu nombre y correo electrónico. La contraseña se almacena protegida mediante mecanismos de seguridad. Al registrar una incidencia, puedes proporcionar su título, descripción, distrito, dirección o referencia, ubicación en el mapa y fotografías de evidencia.</p>
      <p>Si eliges “Usar mi ubicación”, el navegador solicitará permiso para acceder a la ubicación de tu dispositivo. También puedes ubicar el incidente manualmente en el mapa. La ubicación del incidente corresponde al lugar que reportas y puede ser distinta de tu ubicación actual.</p>
      <h3>Para qué utilizamos la información</h3>
      <p>Utilizamos los datos para crear y proteger cuentas, registrar y gestionar incidencias, revisar la evidencia, proponer una clasificación inicial con ayuda de inteligencia artificial, asignar tareas al personal autorizado, actualizar el estado del reporte y enviar mensajes relacionados con la cuenta o la incidencia.</p>
      <p>La inteligencia artificial puede ayudar a analizar una incidencia, pero sus resultados son sugerencias sujetas a revisión por el personal responsable.</p>
      <h3>Acceso y proveedores</h3>
      <p>El acceso a la información de los reportes se limita a las personas autorizadas que participan en su revisión y atención. UrbanCloud utiliza proveedores tecnológicos para alojar y procesar información, entre ellos Supabase para los servicios de datos y almacenamiento, y Resend para el envío de correos. Estos proveedores procesan información necesaria para prestar sus servicios.</p>
      <h3>Conservación de la información</h3>
      <p>Conservamos la información mientras sea necesaria para mantener la cuenta, gestionar las incidencias y mantener el historial de atención. Cuando deje de ser necesaria, podrá eliminarse o anonimizarse, salvo que exista una razón válida para conservarla por más tiempo.</p>
      <h3>Tus consultas y solicitudes</h3>
      <p>Puedes escribir a urbancloudai@gmail.com para consultar sobre tus datos o solicitar su actualización o eliminación. Para proteger tu cuenta, podremos pedirte información que permita verificar tu identidad.</p>
    </>
  ),
  'Términos de uso': (
    <>
      <p>Al crear una cuenta o utilizar UrbanCloud AI, aceptas estos términos.</p>
      <p>UrbanCloud AI permite registrar incidencias urbanas, adjuntar evidencia, indicar su ubicación y consultar el estado de los reportes. La plataforma también ayuda al personal autorizado a revisar, clasificar, asignar y dar seguimiento a los casos.</p>
      <h3>Uso responsable</h3>
      <p>Debes proporcionar información veraz y relacionada con una incidencia urbana. No utilices la plataforma para enviar reportes deliberadamente falsos, contenido ilegal, material ofensivo o información de otras personas que no sea necesaria para describir el problema.</p>
      <p>Antes de adjuntar una fotografía, revisa que sea pertinente para el reporte y que no exponga innecesariamente información personal de terceros.</p>
      <h3>Ubicación y fotografías</h3>
      <p>La ubicación que indiques debe corresponder, en lo posible, al lugar de la incidencia. Puedes colocar o mover el pin manualmente. La función de ubicación actual requiere que concedas permiso al navegador y puede variar en precisión según el dispositivo y su conexión.</p>
      <h3>Revisión de reportes</h3>
      <p>La inteligencia artificial puede analizar la información y sugerir una categoría o prioridad. Estas sugerencias no representan una decisión definitiva: el personal autorizado revisa y gestiona los reportes. El envío de un reporte no garantiza que sea aceptado, que se atienda ni que se resuelva dentro de un plazo determinado.</p>
      <h3>Emergencias</h3>
      <p>UrbanCloud AI no es un servicio de emergencias. Si existe un peligro inmediato para una persona o la comunidad, comunícate directamente con las autoridades o servicios de emergencia correspondientes.</p>
      <h3>Disponibilidad y cambios</h3>
      <p>La plataforma puede actualizarse para corregir errores, mejorar funciones o realizar tareas de mantenimiento. El equipo procurará comunicar los cambios relevantes dentro de la aplicación.</p>
      <p>Si tienes consultas sobre estos términos, escribe a urbancloudai@gmail.com.</p>
    </>
  ),
  'Cookies y almacenamiento': (
    <>
      <p>UrbanCloud AI puede utilizar cookies o almacenamiento local estrictamente necesarios para mantener la sesión, proteger la cuenta y permitir el funcionamiento de la plataforma.</p>
      <p>Estas tecnologías no se utilizan para publicidad. Si en el futuro se incorporan herramientas opcionales de analítica o seguimiento, esta página se actualizará y podrás revisar las opciones disponibles en Preferencias de almacenamiento.</p>
    </>
  ),
  'Preferencias de almacenamiento': (
    <>
      <h3>Configuración de almacenamiento</h3>
      <p>Las tecnologías necesarias para iniciar sesión, proteger tu cuenta y utilizar las funciones de UrbanCloud AI siempre están activas.</p>
      <h3>Almacenamiento necesario</h3>
      <p>Permite mantener la sesión y aplicar medidas de seguridad. No se puede desactivar desde esta pantalla porque la plataforma lo necesita para funcionar.</p>
      <div className="lp-necessary-row"><span>Almacenamiento necesario</span><span className="lp-necessary-badge" aria-label="Siempre activo">Siempre activo</span></div>
    </>
  ),
};

// Correo para pedir una demostración. Si se deja vacío, no se muestra el botón.
const CORREO_CONTACTO = 'joeltomas1821@gmail.com';

const beneficios = [
  ['Reportes que llegan revisados', 'La IA valida la foto y la descripción de cada reporte y marca los casos dudosos para que una persona decida.'],
  ['Seguimiento y auditoría completos', 'Cada acción queda registrada con su historial. El ciudadano consulta el avance y tu equipo responde con trazabilidad.'],
  ['Ciudadanos sin costo', 'Tus vecinos reportan gratis y sin límite. La institución elige el plan según el tamaño de su equipo.'],
];

const pasos = [
  ['01', 'Reporta el ciudadano', 'Registra el problema con una foto y su ubicación desde su cuenta, sin costo.'],
  ['02', 'Revisa la IA', 'Sugiere la categoría, calcula un porcentaje de confianza y marca los casos dudosos.'],
  ['03', 'Valida el operador', 'Confirma la categoría, define prioridad y área, y atiende primero los casos marcados.'],
  ['04', 'Atiende el equipo', 'El supervisor asigna a un técnico, con plazos y avisos de vencimiento.'],
  ['05', 'Se valida el cierre', 'El supervisor valida el cierre. El ciudadano revisa el historial y puede pedir una revisión.'],
];

const respaldo = [
  ['Dos nubes', 'Los servicios corren de forma independiente en Google Cloud y en AWS.'],
  ['Monitoreo y alertas', 'Las alertas avisan por correo si un servicio empieza a fallar.'],
  ['Recuperación definida', 'Hay un procedimiento documentado para respaldar y recuperar el sistema.'],
];

const enlaces = [['#problema', 'Beneficios'], ['#funciona', 'Cómo funciona'], ['#ia', 'La IA'], ['#planes', 'Planes'], ['#ciudadanos', 'Para ciudadanos']];

/** Portada pública, pensada para quien contrata: una institución que evalúa UrbanCloud AI como servicio.
 * Los diálogos de acceso (login, registro, recuperación) se muestran encima, como hijos. */
export function Portada({ children }) {
  const navegar = useNavigate();
  const { usuario } = usarSesion();
  const raiz = useRef(null);
  const barra = useRef(null);
  const cerrarInfo = useRef(null);
  const origenInfo = useRef(null);
  const [menuAbierto, establecerMenuAbierto] = useState(false);
  const [info, establecerInfo] = useState(null);

  const { hash } = useLocation();
  useEffect(() => {
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView?.();
  }, [hash]);

  useEffect(() => {
    const anterior = document.title;
    document.title = 'UrbanCloud AI · Plataforma de incidencias para municipalidades';
    return () => { document.title = anterior; };
  }, []);

  useEffect(() => {
    const elementos = raiz.current?.querySelectorAll('.lp-reveal') ?? [];
    if (typeof IntersectionObserver === 'undefined') {
      elementos.forEach((el) => el.classList.add('lp-visible'));
      return undefined;
    }
    const observador = new IntersectionObserver((entradas) => entradas.forEach((entrada) => {
      if (entrada.isIntersecting) {
        entrada.target.classList.add('lp-visible');
        observador.unobserve(entrada.target);
      }
    }), { threshold: 0.12 });
    elementos.forEach((el) => observador.observe(el));
    return () => observador.disconnect();
  }, []);

  useEffect(() => {
    function alDesplazar() { barra.current?.classList.toggle('lp-scrolled', window.scrollY > 16); }
    window.addEventListener('scroll', alDesplazar, { passive: true });
    alDesplazar();
    return () => window.removeEventListener('scroll', alDesplazar);
  }, []);

  useEffect(() => {
    if (!info) return undefined;
    document.body.style.overflow = 'hidden';
    cerrarInfo.current?.focus();
    function alTeclear(evento) { if (evento.key === 'Escape') cerrar(); }
    window.addEventListener('keydown', alTeclear);
    return () => { document.body.style.overflow = ''; window.removeEventListener('keydown', alTeclear); };
  }, [info]);

  function abrirInfo(titulo) {
    origenInfo.current = document.activeElement;
    establecerInfo(titulo);
  }

  function cerrar() {
    establecerInfo(null);
    origenInfo.current?.focus?.();
  }

  const irLogin = () => navegar('/login');
  const irRegistro = () => navegar('/registro');
  const irPanel = () => navegar(rutasPorRol[usuario?.rol] || '/');
  const correo = CORREO_CONTACTO
    ? <a className="lp-btn lp-btn-light" href={`mailto:${CORREO_CONTACTO}?subject=Quiero%20conocer%20UrbanCloud%20AI`}>Escribir al equipo</a>
    : null;

  return (
    <div className="lp-root" ref={raiz}>
      <header className="lp-topbar" ref={barra}>
        <div className="lp-wrap lp-nav">
          <a className="lp-brand" href="#inicio"><LogoMarca alt="Logo UrbanCloud AI" /><span>UrbanCloud <span>AI</span></span></a>
          <nav className={`lp-navlinks${menuAbierto ? ' lp-open' : ''}`} aria-label="Navegación principal">
            {enlaces.map(([destino, texto]) =>
              <a key={destino} href={destino} onClick={() => establecerMenuAbierto(false)}>{texto}</a>)}
          </nav>
          <div className="lp-navright">
            {usuario
              ? <button type="button" className="lp-text-btn" onClick={irPanel}>Ir a mi panel</button>
              : <button type="button" className="lp-text-btn" onClick={irLogin}>Iniciar sesión</button>}
            <a className="lp-btn lp-btn-dark" href="#planes">Ver planes <span aria-hidden="true">↗</span></a>
            <button type="button" className="lp-menu" aria-label="Abrir menú" aria-expanded={menuAbierto}
              onClick={() => establecerMenuAbierto(!menuAbierto)}>☰</button>
          </div>
        </div>
      </header>

      <main>
        <section className="lp-hero" id="inicio">
          <div className="lp-wrap">
            <LogoMarca className="lp-hero-logo" />
            <h1>Atiende los reportes<br />de tu distrito <em>con IA y con control humano.</em></h1>
            <p className="lp-hero-copy">UrbanCloud AI recibe cada reporte con foto y ubicación, la IA lo revisa y marca los casos dudosos, y tu equipo los atiende con seguimiento completo.</p>
            <div className="lp-hero-actions">
              <a className="lp-btn lp-btn-blue" href="#planes">Ver planes <span aria-hidden="true">→</span></a>
              <button type="button" className="lp-btn lp-btn-light" onClick={irRegistro}>Probar como ciudadano</button>
            </div>
            <p className="lp-hero-note">Los ciudadanos usan el servicio sin costo.</p>
          </div>
          <div className="lp-hero-stage">
            <div className="lp-stage-grid" />
            <span className="lp-stage-label">Atención ordenada, caso por caso</span>
            <img className="lp-stage-photo" src="/ejemplo-incidencia.jpg" alt="Residuos acumulados frente a un parque de Nuevo Chimbote" />
            <span className="lp-photo-tag">EJEMPLO ILUSTRATIVO</span>
            <article className="lp-incident-card">
              <div className="lp-incident-kicker"><span>Reporte recibido</span><span>Nuevo Chimbote</span></div>
              <h2>Acumulación de residuos</h2>
              <p>La IA sugiere la categoría y calcula su nivel de confianza.</p>
              <div className="lp-incident-bottom"><span className="pi-chip">Confianza 41 % · En revisión</span></div>
            </article>
          </div>
        </section>

        <section className="lp-section" id="problema">
          <div className="lp-wrap">
            <div className="lp-section-head lp-reveal">
              <span className="lp-eyebrow">Por qué UrbanCloud AI</span>
              <h2>Menos reportes falsos, más control sobre cada caso.</h2>
              <p>Un servicio listo para que tu municipalidad reciba, revise y atienda las incidencias de sus vecinos.</p>
            </div>
            <div className="pi-grid3">
              {beneficios.map(([titulo, texto]) => <article className="pi-card lp-reveal" key={titulo}>
                <h3>{titulo}</h3><p>{texto}</p></article>)}
            </div>
          </div>
        </section>

        <section className="lp-section pi-alt" id="funciona">
          <div className="lp-wrap">
            <div className="lp-section-head lp-reveal">
              <span className="lp-eyebrow">Cómo funciona</span>
              <h2>Del reporte del vecino al cierre validado.</h2>
              <p>Cada paso tiene un responsable y deja su registro.</p>
            </div>
            <ol className="pi-steps">
              {pasos.map(([numero, titulo, texto]) => <li className="pi-step lp-reveal" key={numero}>
                <span className="pi-step-num">{numero}</span><h3>{titulo}</h3><p>{texto}</p></li>)}
            </ol>
          </div>
        </section>

        <section className="lp-section" id="ia">
          <div className="lp-wrap pi-ia">
            <div className="lp-reveal">
              <span className="lp-eyebrow">La IA con revisión humana</span>
              <h2>La IA propone, una persona decide.</h2>
              <p className="pi-lead">Cada reporte pasa por la IA, que sugiere la categoría y da un porcentaje de confianza. Si ese porcentaje queda bajo el umbral que fija tu institución, el caso se marca en rojo para que el operador lo revise antes de continuar.</p>
              <ul className="pi-lista">
                <li>El umbral lo configura el administrador de la institución.</li>
                <li>El operador ve la marca en su lista, sin buscar.</li>
                <li>La confianza queda guardada en el historial del caso.</li>
              </ul>
            </div>
            <div className="pi-mock lp-reveal" role="img" aria-label="Ejemplo ilustrativo de la lista del operador con un caso en revisión">
              <div className="pi-mock-fila"><span>Acumulación de residuos</span><strong>92 %</strong><em className="pi-ok">Sigue su curso</em></div>
              <div className="pi-mock-fila pi-alerta"><span>Acumulación de residuos</span><strong>41 %</strong><em>En revisión</em></div>
              <p className="pi-mock-nota">Ejemplo ilustrativo con un umbral de 70 %.</p>
            </div>
          </div>
        </section>

        <section className="lp-section lp-planes pi-planes" id="planes" aria-labelledby="pi-planes-titulo">
          <div className="lp-wrap">
            <div className="lp-section-head lp-reveal">
              <span className="lp-eyebrow">Planes para instituciones</span>
              <h2 id="pi-planes-titulo">Elige el plan de tu equipo.</h2>
              <p>Empieza sin costo con el plan Básico y cambia de plan cuando tu equipo lo necesite. Los ciudadanos nunca pagan y la IA revisa todos los reportes en cualquiera de ellos.</p>
            </div>
            <SeccionPlanes />
          </div>
        </section>

        <section className="lp-section pi-alt" id="respaldo">
          <div className="lp-wrap">
            <div className="lp-section-head lp-reveal">
              <span className="lp-eyebrow">Confianza</span>
              <h2>Un servicio que no depende de un solo lugar.</h2>
            </div>
            <div className="pi-grid3">
              {respaldo.map(([titulo, texto]) => <article className="pi-card lp-reveal" key={titulo}>
                <h3>{titulo}</h3><p>{texto}</p></article>)}
            </div>
          </div>
        </section>

        <section className="lp-section" id="ciudadanos">
          <div className="lp-wrap pi-ciudadanos">
            <div className="lp-reveal">
              <span className="lp-eyebrow">Para tus vecinos</span>
              <h2>Siempre sin costo para el ciudadano.</h2>
              <p className="pi-lead">Reporta con una foto y su ubicación, y consulta el avance del caso desde un mismo lugar. Disponible hoy en Nuevo Chimbote.</p>
            </div>
            {!usuario && <div className="pi-acciones lp-reveal">
              <button type="button" className="lp-btn lp-btn-blue" onClick={irRegistro}>Crear una cuenta ciudadana <span aria-hidden="true">→</span></button>
              <button type="button" className="lp-btn lp-btn-light" onClick={irLogin}>Iniciar sesión</button>
            </div>}
          </div>
        </section>

        <section className="lp-closing" id="contacto">
          <div className="lp-wrap lp-reveal">
            <h2>Lleva UrbanCloud AI a tu municipalidad.</h2>
            <p>Elige un plan y empieza, o coordina una demostración con el equipo.</p>
            <div className="lp-closing-actions">
              <a className="lp-btn lp-btn-blue" href="#planes">Ver planes</a>
              {correo}
            </div>
          </div>
        </section>
      </main>

      <footer className="lp-footer">
        <div className="lp-wrap">
          <div className="lp-footer-grid">
            <div className="lp-footer-brand">
              <a className="lp-brand" href="#inicio"><LogoMarca /><span>UrbanCloud <span>AI</span></span></a>
              <p>Registro, atención y seguimiento de incidencias urbanas.</p>
              <p>Servicio para municipalidades · Nuevo Chimbote</p>
            </div>
            <nav className="lp-footer-links" aria-label="Información del servicio">
              {Object.keys(documentos).map((titulo) =>
                <button type="button" key={titulo} onClick={() => abrirInfo(titulo)}>{titulo}</button>)}
            </nav>
          </div>
          <div className="lp-footer-bottom"><span>{`© 2026 UrbanCloud AI · v${VERSION}`}</span><span>Servicio de atención de incidencias</span></div>
        </div>
      </footer>

      {info && (
        <div className="lp-overlay lp-open" onClick={(evento) => { if (evento.target === evento.currentTarget) cerrar(); }}>
          <section className="lp-dialog lp-legal-dialog" role="dialog" aria-modal="true" aria-labelledby="pi-info-titulo">
            <button type="button" className="lp-close" aria-label="Cerrar" ref={cerrarInfo} onClick={cerrar}>×</button>
            <div className="lp-dialog-brand"><LogoMarca /><span>UrbanCloud AI</span></div>
            <h2 id="pi-info-titulo">{info === 'Privacidad' ? 'Política de privacidad' : info}</h2>
            <div className="lp-legal-content">{documentos[info]}</div>
            <div className="lp-legal-bottom"><button type="button" className="lp-btn lp-btn-dark" onClick={cerrar}>Cerrar</button></div>
          </section>
        </div>
      )}

      {children}
    </div>
  );
}

const rutasDeAcceso = ['/', '/login', '/registro'];

/** Mantiene la portada montada mientras cambian los diálogos. Conserva el comportamiento previo de sesión. */
export function LayoutPortada() {
  const { usuario, cargando } = usarSesion();
  const ubicacion = useLocation();
  const esAcceso = rutasDeAcceso.includes(ubicacion.pathname);
  if (esAcceso && cargando) return <div className="estado-panel pantalla-carga" role="status">Cargando UrbanCloud AI…</div>;
  if (esAcceso && usuario) return <Navigate to={destinoTrasEntrar(usuario, ubicacion.state)} replace />;
  return <Portada><Outlet /></Portada>;
}
