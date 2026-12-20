import { useState } from 'react';
import { Link } from 'react-router';
import { KeyRound, Plus, SlidersHorizontal, UserCheck, UserX } from 'lucide-react';
import { Aviso, Encabezado, Estado, TarjetasResumen } from '../componentes/Estado';
import { Paginacion } from '../componentes/Paginacion';
import { INSTITUCION_INICIAL, usarInstitucion } from '../contexto/Institucion';
import { usarDatos } from '../hooks/usarDatos';
import { servicioDatos } from '../servicios/servicioDatos';
import { fecha } from '../utilidades/formato';
import { conHabilitacion } from '../utilidades/habilitacion';
import { BotonExportar, FuncionBloqueada, incluye, usarFunciones } from './Planes';

export function PanelAdministrador() {
  const { datos, cargando, error, recargar } = usarDatos(servicioDatos.resumen, []);
  const funciones = usarFunciones();
  return <><Encabezado seccion="ADMINISTRADOR" titulo="Administración"
    descripcion="Usuarios, configuración y trazabilidad del sistema." />
    <Estado cargando={cargando} error={error} alReintentar={recargar}>
      <TarjetasResumen elementos={[
        ['Perfiles', datos?.perfiles, 'Usuarios registrados'], ['Categorías', datos?.categorias, 'Activas'],
        ['Umbral IA', `${datos?.umbral_ia || 0}%`, 'Configuración actual'], ['Auditoría', datos?.auditorias, 'Acciones registradas'],
      ]} />
      <section className="tarjeta padding categorias-activas"><h2>Categorías activas</h2>
        {datos?.categorias_activas?.length
          ? <ul>{datos.categorias_activas.map((nombre) => <li key={nombre}>{nombre}</li>)}</ul>
          : <p className="vacio-breve">No hay categorías activas.</p>}
      </section>
      <div className="distribucion"><section className="tarjeta padding"><h2>Usuarios y roles</h2>
        <p className="descripcion">Crea perfiles internos y administra el acceso.</p>
        <Link to="/administrador/usuarios" className="btn btn-primary">Administrar usuarios</Link></section>
        <section className="tarjeta padding"><h2>Auditoría</h2><p className="descripcion">Consulta las decisiones y cambios registrados.</p>
          <Link to="/administrador/auditoria" className="btn btn-secondary">Ver auditoría</Link></section>
        <section className="tarjeta padding"><h2>Mi plan</h2>
          <p className="descripcion">{funciones ? `Plan ${funciones.nombre}. ` : ''}Revisa tu plan, el uso del mes y cámbialo cuando lo necesites.</p>
          <Link to="/administrador/plan" className="btn btn-secondary">Ver mi plan</Link></section>
        <section className="tarjeta padding"><h2>Exportar incidencias</h2>
          <p className="descripcion">Descarga las incidencias registradas en un archivo CSV.</p>
          <BotonExportar funcion="exportar_incidencias" funciones={funciones} archivo="incidencias.csv"
            etiqueta="Exportar incidencias (CSV)" descargar={servicioDatos.exportarIncidencias} /></section></div>
    </Estado></>;
}

function FormularioUsuario({ catalogos, alCompletar }) {
  const [datos, establecerDatos] = useState({ nombre: '', email: '', password: '', password_confirmation: '', rol_id: '', area_id: '' });
  const [error, establecerError] = useState('');
  const [enviando, establecerEnviando] = useState(false);
  const rol = catalogos.roles.find((item) => String(item.id) === datos.rol_id)?.nombre;
  async function enviar(evento) {
    evento.preventDefault();
    establecerError('');
    if (datos.password !== datos.password_confirmation) {
      establecerError('Las contraseñas no coinciden.');
      return;
    }
    if (datos.password.length < 8) {
      establecerError('La contraseña debe tener al menos 8 caracteres.');
      return;
    }
    establecerEnviando(true);
    try {
      await servicioDatos.crearUsuario({ ...datos, email: datos.email.trim().toLowerCase(),
        rol_id: Number(datos.rol_id),
        area_id: rol === 'Personal técnico' ? Number(datos.area_id) : null });
      establecerDatos({ nombre: '', email: '', password: '', password_confirmation: '', rol_id: '', area_id: '' });
      alCompletar();
    } catch (fallo) { establecerError(fallo.message); }
    finally { establecerEnviando(false); }
  }
  return <section className="tarjeta padding"><h2>Crear usuario interno</h2><Aviso mensaje={error} tipo="error" />
    <form className="formulario" onSubmit={enviar}>
      <label className="campo"><span>Nombre</span><input required type="text" value={datos.nombre}
        onChange={(evento) => establecerDatos({ ...datos, nombre: evento.target.value })} /></label>
      <label className="campo"><span>Correo</span>
        <input required type="email" autoComplete="off" autoCapitalize="none"
          spellCheck="false" placeholder="nombre@ejemplo.com" value={datos.email}
          onChange={(evento) => establecerDatos({ ...datos, email: evento.target.value })} />
      </label>
      {[['password', 'Contraseña'], ['password_confirmation', 'Confirmar contraseña']].map(([clave, etiqueta]) =>
        <label className="campo" key={clave}><span>{etiqueta}</span><input required type="password" value={datos[clave]}
          onChange={(evento) => establecerDatos({ ...datos, [clave]: evento.target.value })} /></label>)}
      <label className="campo"><span>Rol interno</span><select required value={datos.rol_id}
        onChange={(evento) => establecerDatos({ ...datos, rol_id: evento.target.value, area_id: '' })}>
        <option value="">Selecciona</option>{catalogos.roles.filter((item) => item.nombre !== 'Ciudadano')
          .map((item) => <option key={item.id} value={item.id}>{item.nombre}</option>)}</select></label>
      {rol === 'Personal técnico' && <label className="campo"><span>Área</span><select required value={datos.area_id}
        onChange={(evento) => establecerDatos({ ...datos, area_id: evento.target.value })}>
        <option value="">Selecciona</option>{catalogos.areas.map((area) =>
          <option key={area.id} value={area.id}>{area.nombre}</option>)}</select></label>}
      <button className="btn btn-primary" disabled={enviando}>
        <Plus size={17} aria-hidden="true" />Crear usuario</button>
    </form></section>;
}

export function UsuariosAdministrador() {
  const [filtros, establecerFiltros] = useState({ buscar: '', rol_id: '', activo: '' });
  const [aplicados, establecerAplicados] = useState({});
  const [pagina, establecerPagina] = useState(1);
  const { datos, cargando, error, recargar } = usarDatos(() => servicioDatos.usuarios(aplicados, pagina), [JSON.stringify(aplicados), pagina]);
  const { datos: catalogos } = usarDatos(servicioDatos.catalogos, []);
  const [mensaje, establecerMensaje] = useState('');
  const [trabajadorClave, establecerTrabajadorClave] = useState(null);
  const [claves, establecerClaves] = useState({ password: '', password_confirmation: '' });
  const [errorClave, establecerErrorClave] = useState('');
  async function cambiar(usuario) {
    try { await servicioDatos.cambiarUsuario(usuario.id, !usuario.activo);
      establecerMensaje('Estado actualizado.'); recargar(); }
    catch (fallo) { establecerMensaje(fallo.message); }
  }
  async function restablecerClave(evento) {
    evento.preventDefault();
    if (claves.password !== claves.password_confirmation) {
      establecerErrorClave('Las contraseñas no coinciden.'); return;
    }
    try {
      const respuesta = await servicioDatos.restablecerClaveUsuario(trabajadorClave.id, claves);
      establecerMensaje(respuesta.mensaje);
      establecerTrabajadorClave(null);
      establecerClaves({ password: '', password_confirmation: '' });
      establecerErrorClave('');
    } catch (fallo) { establecerErrorClave(fallo.message); }
  }
  return <><Encabezado seccion="ADMINISTRADOR" titulo="Usuarios y roles" />
    <Aviso mensaje={mensaje} />
    <form className="filtros" onSubmit={(evento) => { evento.preventDefault(); establecerPagina(1); establecerAplicados(Object.fromEntries(
      Object.entries(filtros).filter(([, valor]) => valor !== ''))); }}>
      <label className="campo"><span>Buscar</span><input value={filtros.buscar}
        onChange={(evento) => establecerFiltros({ ...filtros, buscar: evento.target.value })} placeholder="Nombre o correo" /></label>
      <label className="campo"><span>Rol</span><select value={filtros.rol_id}
        onChange={(evento) => establecerFiltros({ ...filtros, rol_id: evento.target.value })}>
        <option value="">Todos</option>{catalogos?.roles?.map((rol) => <option key={rol.id} value={rol.id}>{rol.nombre}</option>)}</select></label>
      <label className="campo"><span>Estado</span><select value={filtros.activo}
        onChange={(evento) => establecerFiltros({ ...filtros, activo: evento.target.value })}>
        <option value="">Todos</option><option value="1">Activo</option><option value="0">Inactivo</option></select></label>
      <button className="btn btn-secondary"><SlidersHorizontal size={16} aria-hidden="true" />Filtrar</button></form>
    <div className="distribucion"><div className="columna-lateral"><Estado cargando={cargando} error={error} alReintentar={recargar}>
      <div className="tarjeta tabla-contenedor"><table><thead><tr><th>Usuario</th><th>Rol</th><th>Área</th><th>Estado</th><th></th></tr></thead>
        <tbody>{datos?.data?.map((usuario) => <tr key={usuario.id}><td><strong>{usuario.nombre}</strong><small>{usuario.correo}</small></td>
          <td>{usuario.rol}</td><td>{usuario.area || '—'}</td><td>{usuario.activo ? 'Activo' : 'Inactivo'}</td>
          <td><button className="enlace-tabla" onClick={() => cambiar(usuario)}>
            {usuario.activo ? <UserX size={15} aria-hidden="true" /> : <UserCheck size={15} aria-hidden="true" />}
            {usuario.activo ? 'Desactivar' : 'Activar'}</button>
            {['Operador', 'Supervisor', 'Personal técnico'].includes(usuario.rol) &&
              <button type="button" className="enlace-tabla" onClick={() => {
                establecerTrabajadorClave(usuario);
                establecerMensaje('');
                establecerErrorClave('');
                establecerClaves({ password: '', password_confirmation: '' });
              }}>
                <KeyRound size={15} aria-hidden="true" /> Restablecer clave</button>}</td></tr>)}</tbody></table></div>
      {trabajadorClave && <div className="modal-fondo" onMouseDown={(evento) => {
        if (evento.target === evento.currentTarget) establecerTrabajadorClave(null);
      }}>
        <section className="tarjeta padding modal-clave" role="dialog" aria-modal="true"
          aria-labelledby="titulo-restablecer-clave" onKeyDown={(evento) => {
            if (evento.key === 'Escape') establecerTrabajadorClave(null);
          }}>
          <h2 id="titulo-restablecer-clave">Contraseña de {trabajadorClave.nombre}</h2>
          <p className="descripcion">El trabajador deberá usar la nueva contraseña en su próximo ingreso. Sus sesiones actuales se cerrarán.</p>
          <Aviso mensaje={errorClave} tipo="error" />
          <form className="formulario" onSubmit={restablecerClave}>
            <label className="campo"><span>Nueva contraseña</span><input type="password" required minLength={8} autoFocus
              value={claves.password} onChange={(evento) => establecerClaves({ ...claves, password: evento.target.value })} /></label>
            <label className="campo"><span>Confirmar contraseña</span><input type="password" required minLength={8}
              value={claves.password_confirmation} onChange={(evento) => establecerClaves({ ...claves, password_confirmation: evento.target.value })} /></label>
            <div className="acciones-encabezado"><button className="btn btn-primary">Guardar contraseña</button>
              <button type="button" className="btn btn-secondary" onClick={() => establecerTrabajadorClave(null)}>Cancelar</button></div>
          </form>
        </section>
      </div>}
      <Paginacion datos={datos} alCambiar={establecerPagina} />
    </Estado></div>{catalogos && <FormularioUsuario catalogos={catalogos} alCompletar={() => { establecerMensaje('Usuario creado.'); recargar(); }} />}</div>
  </>;
}

export function ConfiguracionAdministrador() {
  const funciones = usarFunciones();
  if (!incluye(funciones, 'configuracion')) {
    return <><Encabezado seccion="ADMINISTRADOR" titulo="Configuración" />
      <FuncionBloqueada funcion="configuracion" titulo="Configuración avanzada" /></>;
  }
  return <ConfiguracionDisponible />;
}

function ConfiguracionDisponible() {
  const [habilitando, establecerHabilitando] = useState(false);
  const { datos, cargando, error, recargar } = usarDatos(
    () => conHabilitacion(servicioDatos.configuracion, establecerHabilitando), []);
  const [valores, establecerValores] = useState(null);
  const [mensaje, establecerMensaje] = useState('');
  const base = valores || {
    umbral_confianza_ia: Number(datos?.find((item) => item.clave === 'UMBRAL_CONFIANZA_IA')?.valor || 70),
    alertas_duplicados_activas: datos?.find((item) => item.clave === 'ALERTAS_DUPLICADOS_ACTIVAS')?.valor === 'true',
  };
  async function guardar(evento) {
    evento.preventDefault();
    try { await servicioDatos.guardarConfiguracion(base); establecerMensaje('Configuración guardada.'); recargar(); }
    catch (fallo) { establecerMensaje(fallo.message); }
  }
  return <><Encabezado seccion="ADMINISTRADOR" titulo="Configuración" />
    <Aviso mensaje={mensaje} /><Estado cargando={cargando} error={error} alReintentar={recargar} habilitando={habilitando}>
      <div className="distribucion"><section className="tarjeta padding"><h2>Reglas del sistema</h2>
        <form className="formulario" onSubmit={guardar}><label className="campo"><span>Umbral de confianza IA (%)</span>
          <input type="number" min="0" max="100" value={base.umbral_confianza_ia}
            onChange={(evento) => establecerValores({ ...base, umbral_confianza_ia: Number(evento.target.value) })} /></label>
          <label className="confirmacion"><input type="checkbox" checked={base.alertas_duplicados_activas}
            onChange={(evento) => establecerValores({ ...base, alertas_duplicados_activas: evento.target.checked })} /> Alertas de duplicados activas</label>
          <button className="btn btn-primary">Guardar</button></form></section>
        <section className="tarjeta padding"><h2>Estados públicos</h2>
          {['En revisión', 'Derivado', 'Asignado', 'En atención', 'Atendido', 'Cerrado', 'Revisión solicitada', 'Impedido']
            .map((estado) => <div className="fila-metrica" key={estado}>{estado}</div>)}</section></div>
    </Estado></>;
}

export function AuditoriaAdministrador() {
  const funciones = usarFunciones();
  if (!incluye(funciones, 'auditoria')) {
    return <><Encabezado seccion="ADMINISTRADOR" titulo="Auditoría" />
      <FuncionBloqueada funcion="auditoria" titulo="Consulta de auditoría" /></>;
  }
  return <AuditoriaDisponible funciones={funciones} />;
}

function AuditoriaDisponible({ funciones }) {
  const [pagina, establecerPagina] = useState(1);
  const [habilitando, establecerHabilitando] = useState(false);
  const { datos, cargando, error, recargar } = usarDatos(
    () => conHabilitacion(() => servicioDatos.auditoria(pagina), establecerHabilitando), [pagina]);
  return <><Encabezado seccion="ADMINISTRADOR" titulo="Auditoría" accion={
    <BotonExportar funcion="exportar_auditoria" funciones={funciones} archivo="auditoria.csv"
      etiqueta="Exportar auditoría (CSV)" descargar={servicioDatos.exportarAuditoria} />} />
    <Estado cargando={cargando} error={error} alReintentar={recargar} habilitando={habilitando}>
      <div className="tarjeta tabla-contenedor"><table><thead><tr><th>Momento</th><th>Acción</th><th>Responsable</th><th>Incidencia</th><th>Detalle</th></tr></thead>
        <tbody>{datos?.data?.map((item) => <tr key={item.id}><td>{fecha(item.fecha)}</td><td>{item.accion}</td>
          <td>{item.responsable || 'Sistema'}</td><td>{item.incidencia || '—'}</td>
          <td><small>{item.detalle ? JSON.stringify(item.detalle) : '—'}</small></td></tr>)}</tbody></table></div>
      <Paginacion datos={datos} alCambiar={establecerPagina} />
    </Estado></>;
}

const SECCIONES_INSTITUCION = [
  ['Identidad', 'Cómo se llama la institución dentro de la plataforma.', [
    ['nombre', 'Nombre oficial', { requerido: true, minimo: 3, maximo: 120, ayuda: 'Aparece en las constancias de pago.' }],
    ['nombre_corto', 'Nombre corto', { requerido: true, minimo: 2, maximo: 60, ayuda: 'Aparece en el menú lateral y en el mapa.' }],
  ]],
  ['Contacto', 'Los datos que ven las personas ciudadanas en el botón «?» de la barra superior.', [
    ['correo', 'Correo de contacto', { requerido: true, tipo: 'email', maximo: 120 }],
    ['telefono', 'Teléfono', { maximo: 40 }],
    ['direccion', 'Dirección de atención', { maximo: 160 }],
  ]],
];

function CampoInstitucion({ nombre, etiqueta, opciones, valor, alCambiar }) {
  const { requerido, minimo, maximo, tipo = 'text', ayuda, largo } = opciones;
  const id = `institucion-${nombre}`;
  const comunes = { id, value: valor, required: requerido, minLength: minimo, maxLength: maximo,
    'aria-describedby': ayuda ? `${id}-ayuda` : undefined,
    onChange: (evento) => alCambiar(nombre, evento.target.value) };
  return <div className="campo"><label htmlFor={id}><span>{etiqueta}</span></label>
    {largo ? <textarea rows={3} {...comunes} /> : <input type={tipo} {...comunes} />}
    {ayuda && <small id={`${id}-ayuda`}>{ayuda}</small>}</div>;
}

function VistaPreviaInstitucion({ datos }) {
  const contacto = [datos.telefono && `Tel. ${datos.telefono}`, datos.direccion].filter(Boolean).join(' · ');
  return <section className="tarjeta padding" aria-label="Vista previa">
    <h2>Vista previa</h2>
    <div className="previa-bloque"><small>Menú lateral</small>
      <div className="previa-menu"><strong>UrbanCloud <b>AI</b></strong><span>{datos.nombre_corto || '—'}</span></div></div>
    <div className="previa-bloque"><small>Botón «?» de la barra superior</small>
      <p><strong>Información de la institución</strong></p>
      <p>{datos.nombre}</p>
      {contacto && <p>{contacto}</p>}
      <p>{datos.correo}</p></div>
    <div className="previa-bloque"><small>Constancia de pago</small>
      <p><strong>Institución:</strong> {datos.nombre}</p></div>
  </section>;
}

/** «Mi institución»: el administrador corrige los datos que la plataforma muestra de su institución. */
export function InstitucionAdministrador() {
  const { establecer } = usarInstitucion();
  const [habilitando, establecerHabilitando] = useState(false);
  const { datos, cargando, error, recargar } = usarDatos(
    () => conHabilitacion(servicioDatos.institucion, establecerHabilitando), []);
  const [valores, establecerValores] = useState(null);
  const [mensaje, establecerMensaje] = useState('');
  const [guardando, establecerGuardando] = useState(false);
  const base = valores || { ...INSTITUCION_INICIAL, ...datos };
  const cambiar = (campo, valor) => establecerValores({ ...base, [campo]: valor });

  async function guardar(evento) {
    evento.preventDefault();
    establecerGuardando(true);
    try {
      const guardado = await servicioDatos.guardarInstitucion(base);
      establecer(guardado);
      establecerValores(null);
      establecerMensaje('Datos de la institución guardados.');
      recargar();
    } catch (fallo) { establecerMensaje(fallo.message); }
    finally { establecerGuardando(false); }
  }

  return <><Encabezado seccion="ADMINISTRADOR" titulo="Mi institución"
    descripcion="Los datos de tu institución que la plataforma muestra a la ciudadanía." />
    <Aviso mensaje={mensaje} />
    <Estado cargando={cargando} error={error} alReintentar={recargar} habilitando={habilitando}>
      <div className="distribucion">
        <form className="formulario" onSubmit={guardar}>
          {SECCIONES_INSTITUCION.map(([titulo, descripcion, campos]) =>
            <section className="tarjeta padding" key={titulo}>
              <h2>{titulo}</h2><p className="descripcion-seccion">{descripcion}</p>
              <div className="formulario-dos">{campos.map(([campo, etiqueta, opciones]) =>
                <CampoInstitucion key={campo} nombre={campo} etiqueta={etiqueta} opciones={opciones}
                  valor={base[campo] ?? ''} alCambiar={cambiar} />)}</div>
            </section>)}
          <div className="acciones-encabezado">
            <button className="btn btn-primary" disabled={guardando}>{guardando ? 'Guardando…' : 'Guardar'}</button>
            <button type="button" className="btn btn-secondary" disabled={!valores}
              onClick={() => establecerValores(null)}>Descartar cambios</button>
          </div>
        </form>
        <VistaPreviaInstitucion datos={base} />
      </div>
    </Estado></>;
}
