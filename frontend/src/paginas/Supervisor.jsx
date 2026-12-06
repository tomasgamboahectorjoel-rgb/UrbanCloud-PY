import { useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { Aviso, Encabezado, Estado, TarjetasResumen } from '../componentes/Estado';
import { DatosIncidencia, HistorialIncidencia, TablaIncidencias } from '../componentes/Incidencias';
import { Evidencias } from '../componentes/Evidencias';
import { Mapa } from '../componentes/Mapa';
import { Paginacion } from '../componentes/Paginacion';
import { usarDatos } from '../hooks/usarDatos';
import { servicioDatos } from '../servicios/servicioDatos';

export function PanelSupervisor() {
  const { datos, cargando, error, recargar } = usarDatos(servicioDatos.resumen, []);
  return <><Encabezado seccion="SUPERVISOR" titulo="Resumen operativo"
    accion={<><Link className="btn btn-primary" to="/supervisor/derivados">Ver casos derivados</Link>
      <Link className="btn btn-secondary" to="/supervisor/atendidos">Ver cierres pendientes</Link></>} />
    <Estado cargando={cargando} error={error} alReintentar={recargar}>
      <TarjetasResumen elementos={[
        ['Abiertas', datos?.abiertas, 'Casos activos'], ['Próximas a vencer', datos?.proximas_vencer, 'Dentro de 48 horas'],
        ['Sin responsable', datos?.sin_responsable, 'Asignación pendiente'], ['Cierres validados', datos?.cerradas, 'Finalizados'],
      ]} />
      <div className="distribucion"><section className="tarjeta padding"><h2>Atención prioritaria</h2>
        <p className="descripcion">Consulta las incidencias impedidas, sin responsable y los vencimientos próximos.</p>
        <Link className="btn btn-secondary" to="/supervisor/riesgos">Ver riesgos</Link></section>
        <section className="tarjeta padding"><h2>Capacidad por área</h2>
          {datos?.carga_por_area?.map((area) => <div className="fila-metrica" key={area.id}>
            <span>{area.nombre}</span><strong>{area.tecnicos_activos} técnicos</strong></div>)}</section></div>
    </Estado></>;
}

export function ListaSupervisor({ tipo = 'derivados' }) {
  const [pagina, establecerPagina] = useState(1);
  const { datos, cargando, error, recargar } = usarDatos(() => servicioDatos.casosSupervisor(
    tipo === 'derivados' ? { estado: 'Derivado' }
      : tipo === 'atendidos' ? { estado: 'Atendido' } : { riesgos: 1 }, pagina), [tipo, pagina]);
  const titulo = tipo === 'derivados' ? 'Casos derivados'
    : tipo === 'atendidos' ? 'Pendientes de cierre' : 'Riesgos y SLA';
  return <><Encabezado seccion="SUPERVISOR" titulo={titulo} />
    <Estado cargando={cargando} error={error} alReintentar={recargar}>
      <TablaIncidencias incidencias={datos?.data || []} prefijo="/supervisor/incidencias" />
      <Paginacion datos={datos} alCambiar={establecerPagina} />
    </Estado></>;
}

export function EquipoSupervisor() {
  const { datos, cargando, error, recargar } = usarDatos(servicioDatos.equipo, []);
  return <><Encabezado seccion="SUPERVISOR" titulo="Carga del equipo" />
    <Estado cargando={cargando} error={error} alReintentar={recargar}>
      <div className="tarjeta tabla-contenedor"><table><thead><tr><th>Técnico</th><th>Área</th><th>Tareas activas</th><th>Disponibilidad</th></tr></thead>
        <tbody>{datos?.map((tecnico) => <tr key={tecnico.id}><td><strong>{tecnico.nombre}</strong></td>
          <td>{tecnico.area}</td><td>{tecnico.tareas_activas}</td>
          <td>{tecnico.tareas_activas === 0 ? 'Disponible' : 'En servicio'}</td></tr>)}</tbody></table></div>
    </Estado></>;
}

function AccionesSupervisor({ incidencia, tecnicos, alCompletar, alConflicto }) {
  const [tecnicoId, establecerTecnicoId] = useState('');
  const [comentario, establecerComentario] = useState('');
  const [error, establecerError] = useState('');
  const [enviando, establecerEnviando] = useState(false);
  const [editando, establecerEditando] = useState(
    incidencia.estado === 'Derivado' && !incidencia.asignaciones?.length,
  );
  const ocupado = useRef(false);
  const responsableActual = incidencia.asignaciones?.find((asignacion) => asignacion.activa)?.tecnico_id ?? null;
  const reasignacion = Boolean(incidencia.asignaciones?.length);
  const asignable = ['Derivado', 'Asignado', 'En atención', 'Impedido'].includes(incidencia.estado);

  async function ejecutar(accion, datos) {
    if (ocupado.current) return;
    if (accion === 'asignar' && (!tecnicoId || Number(tecnicoId) === responsableActual)) {
      establecerError('Selecciona otro técnico compatible.');
      return;
    }
    ocupado.current = true;
    establecerError(''); establecerEnviando(true);
    try {
      if (accion === 'asignar') await servicioDatos.asignar(incidencia.id, datos);
      if (accion === 'cerrar') await servicioDatos.cerrar(incidencia.id, datos);
      if (accion === 'devolver') await servicioDatos.devolver(incidencia.id, datos);
      if (accion === 'asignar') {
        establecerEditando(false);
        establecerTecnicoId('');
        establecerComentario('');
      }
      alCompletar(accion === 'asignar'
        ? (reasignacion ? 'Técnico reasignado correctamente.' : 'Técnico asignado correctamente.')
        : 'Decisión registrada.');
    } catch (fallo) {
      establecerError(fallo.message);
      if (fallo.estado === 409) {
        establecerEditando(false);
        alConflicto(fallo.message);
      }
    } finally { ocupado.current = false; establecerEnviando(false); }
  }
  return <div className="columna-lateral"><Aviso mensaje={error} tipo="error" />
    {asignable && !editando && <section className="tarjeta padding">
      <h2>{responsableActual === null ? 'Asignación pendiente' : 'Técnico responsable'}</h2>
      {responsableActual !== null && <p className="descripcion">
        {tecnicos?.find((tecnico) => tecnico.id === responsableActual)?.nombre || 'Técnico asignado'}
      </p>}
      <button type="button" className="btn btn-secondary" disabled={enviando}
        onClick={() => { establecerError(''); establecerEditando(true); }}>
        {reasignacion ? 'Reasignar técnico' : 'Asignar técnico'}
      </button>
    </section>}
    {asignable && editando &&
      <section className="tarjeta padding"><h2>{reasignacion ? 'Reasignar técnico' : 'Asignar técnico'}</h2>
        <form className="formulario" onSubmit={(evento) => { evento.preventDefault(); ejecutar('asignar', {
          tecnico_id: Number(tecnicoId), comentario, responsable_actual_id: responsableActual,
        }); }}>
          <label className="campo"><span>Técnico compatible</span><select required value={tecnicoId}
            onChange={(evento) => establecerTecnicoId(evento.target.value)}><option value="">Selecciona</option>
            {tecnicos?.map((tecnico) => <option key={tecnico.id} value={tecnico.id}
              disabled={tecnico.id === responsableActual}>
              {tecnico.nombre} · {tecnico.asignaciones_activas} tareas
              {tecnico.id === responsableActual ? ' · responsable actual' : ''}</option>)}</select></label>
          <label className="campo"><span>Comentario</span><textarea value={comentario}
            onChange={(evento) => establecerComentario(evento.target.value)} /></label>
          <button className="btn btn-primary" disabled={enviando || !tecnicos?.length || !tecnicoId ||
            Number(tecnicoId) === responsableActual}>Confirmar asignación</button>
          {responsableActual !== null && <button type="button" className="btn btn-secondary"
            disabled={enviando} onClick={() => establecerEditando(false)}>Cancelar</button>}
        </form></section>}
    {incidencia.estado === 'Impedido' && <section className="tarjeta padding"><h2>Devolver al Operador</h2>
      <p className="descripcion">Úsalo cuando el caso requiera nueva clasificación.</p>
      <form className="formulario" onSubmit={(evento) => { evento.preventDefault(); ejecutar('devolver', { motivo: comentario }); }}>
        <label className="campo"><span>Motivo</span><textarea required minLength={10} value={comentario}
          onChange={(evento) => establecerComentario(evento.target.value)} /></label>
        <button className="btn btn-secondary" disabled={enviando}>Devolver</button></form></section>}
    {incidencia.estado === 'Atendido' && <section className="tarjeta padding"><h2>Validar cierre</h2>
      <p className="descripcion">Revisa las notas y evidencias antes de aprobar.</p>
      <form className="formulario" onSubmit={(evento) => { evento.preventDefault(); ejecutar('cerrar', { comentario }); }}>
        <label className="campo"><span>Comentario</span><textarea value={comentario}
          onChange={(evento) => establecerComentario(evento.target.value)} /></label>
        <button className="btn btn-primary" disabled={enviando}>Aprobar cierre</button></form></section>}
  </div>;
}

export function DetalleSupervisor() {
  const { id } = useParams();
  const navegar = useNavigate();
  const { datos, cargando, error, recargar } = usarDatos(() => servicioDatos.detalleSupervisor(id), [id]);
  const [mensaje, establecerMensaje] = useState('');
  const [tipoMensaje, establecerTipoMensaje] = useState('exito');
  return <><Encabezado seccion="SUPERVISOR" titulo="Detalle de incidencia"
    accion={<button className="btn btn-secondary" onClick={() => navegar(-1)}>Volver</button>} />
    <Aviso mensaje={mensaje} tipo={tipoMensaje} />
    <Estado cargando={cargando} error={error} alReintentar={recargar}>
      <div className="distribucion"><div className="columna-lateral"><DatosIncidencia incidencia={datos?.incidencia} />
        {datos?.incidencia?.latitud && datos.incidencia.longitud && <section className="tarjeta padding"><h2>Ubicación</h2>
          <Mapa latitud={datos.incidencia.latitud} longitud={datos.incidencia.longitud} /></section>}
        <Evidencias evidencias={datos?.incidencia?.evidencias} />
        <HistorialIncidencia historial={datos?.incidencia?.historial} actualizaciones={datos?.incidencia?.actualizaciones} /></div>
        <AccionesSupervisor key={`${datos?.incidencia?.id}-${datos?.incidencia?.estado}-${datos?.incidencia?.asignaciones?.find((asignacion) => asignacion.activa)?.tecnico_id ?? 'sin-responsable'}`}
          incidencia={datos?.incidencia} tecnicos={datos?.tecnicos_compatibles}
          alCompletar={(aviso) => { establecerTipoMensaje('exito'); establecerMensaje(aviso); recargar(); }}
          alConflicto={(aviso) => { establecerTipoMensaje('error'); establecerMensaje(aviso); recargar(); }} /></div>
    </Estado></>;
}
