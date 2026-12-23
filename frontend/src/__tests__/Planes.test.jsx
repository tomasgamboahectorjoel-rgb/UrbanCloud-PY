import { beforeEach, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router';
import { AuditoriaAdministrador, ConfiguracionAdministrador } from '../paginas/Administrador';
import { PaginaConstancia } from '../paginas/Constancia';
import { ElegirPlan, MiPlan, SelectorPeriodo } from '../paginas/Planes';

const servicios = vi.hoisted(() => ({
  planes: vi.fn(), suscripcion: vi.fn(), funciones: vi.fn(), catalogos: vi.fn(),
  cambiarPlan: vi.fn(), configuracion: vi.fn(), auditoria: vi.fn(),
  exportarAuditoria: vi.fn(), pagos: vi.fn(), crearPago: vi.fn(), verificarPago: vi.fn(),
}));

vi.mock('../servicios/servicioDatos', () => ({ servicioDatos: servicios }));

const PLANES = [
  { codigo: 'basico', nombre: 'Básico', descripcion: 'Para empezar.', precio_mensual: 0, precio_anual: 0,
    orden: 1, nivel_ia: 'basico', limites: { cuentas_internas: 8 },
    funciones: { configuracion: false, auditoria: false, exportar_incidencias: false, exportar_auditoria: false } },
  { codigo: 'municipal', nombre: 'Municipal', descripcion: 'Para la municipalidad.', precio_mensual: 199,
    precio_anual: 2388, orden: 2, nivel_ia: 'intermedio', limites: { cuentas_internas: 25 },
    funciones: { configuracion: true, auditoria: true, exportar_incidencias: true, exportar_auditoria: false } },
  { codigo: 'integral', nombre: 'Integral', descripcion: 'Todo incluido.', precio_mensual: 349,
    precio_anual: 4188, orden: 3, nivel_ia: 'avanzado', limites: { cuentas_internas: 80 },
    funciones: { configuracion: true, auditoria: true, exportar_incidencias: true, exportar_auditoria: true } },
];
const [BASICO, MUNICIPAL, INTEGRAL] = PLANES;
const enDias = (dias) => new Date(Date.now() + dias * 86400000 - 60000).toISOString();

function funcionesDe(plan) {
  return { plan: plan.codigo, nombre: plan.nombre, funciones: plan.funciones, limites: plan.limites };
}

function suscripcion(extra = {}) {
  servicios.suscripcion.mockResolvedValue({ plan: BASICO, pagos_activos: true, minutos_enlace: 5, periodo: null,
    uso: { periodo: '2026-12', reportes: 7 }, vence_en: null, plan_vencido: null, ...extra });
}

beforeEach(() => {
  Object.values(servicios).forEach((mock) => mock.mockReset());
  servicios.planes.mockResolvedValue({ planes: PLANES });
  servicios.catalogos.mockResolvedValue({ distritos: [{ id: 1, nombre: 'Nuevo Chimbote' }] });
  servicios.funciones.mockResolvedValue(funcionesDe(BASICO));
  servicios.configuracion.mockResolvedValue([]);
  servicios.auditoria.mockResolvedValue({ data: [], last_page: 1 });
  servicios.pagos.mockResolvedValue({ pagos: [] });
  suscripcion();
});

const COBRO = '3f2b8c1a-9d4e-4b7a-8a21-5c6d7e8f9a0b';
const Direccion = () => <span data-testid="direccion">{useLocation().search}</span>;

function abrir(ruta = '/administrador/plan', props = {}) {
  return render(<MemoryRouter initialEntries={[ruta]}><Routes>
    <Route path="/administrador/plan" element={<MiPlan />} />
    <Route path="/administrador/plan/elegir" element={<ElegirPlan {...props} />} />
    <Route path="/administrador/plan/constancia/:id" element={<PaginaConstancia />} />
  </Routes><Direccion /></MemoryRouter>);
}

it('Mi plan muestra solo el plan contratado, cuánto le queda y cuándo vence', async () => {
  const vence = '2027-01-11T12:00:00+00:00';
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date('2026-12-12T13:00:00+00:00'));
  suscripcion({ plan: MUNICIPAL, periodo: 'mensual', vence_en: vence });
  abrir();
  await screen.findByRole('heading', { name: /Plan Municipal/ });
  expect(screen.getByText('30 días')).toBeTruthy();
  expect(screen.getByText('Vence el 11 de enero de 2027')).toBeTruthy();
  expect(screen.queryByRole('heading', { name: /Integral/ })).toBeNull();
  expect(screen.queryByRole('heading', { name: /Básico/ })).toBeNull();
  expect((await screen.findByRole('link', { name: 'Mejorar plan' })).getAttribute('href'))
    .toBe('/administrador/plan/elegir');
  expect(screen.getByRole('link', { name: 'Renovar' }).getAttribute('href'))
    .toBe('/administrador/plan/elegir?plan=municipal&periodo=mensual');
  vi.useRealTimers();
});

it('el plan gratuito no vence ni se renueva', async () => {
  abrir();
  await screen.findByRole('heading', { name: /Plan Básico/ });
  expect(screen.getByText('Sin vencimiento')).toBeTruthy();
  expect(screen.queryByRole('link', { name: 'Renovar' })).toBeNull();
});

it('desde Mejorar plan se elige, se confirma y se sale hacia la pasarela', async () => {
  servicios.crearPago.mockResolvedValue({ id: 'p1', url: 'https://pagar.ejemplo/1' });
  const irA = vi.fn();
  abrir('/administrador/plan', { irA });
  fireEvent.click(await screen.findByRole('link', { name: 'Mejorar plan' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Anual' }));
  expect(screen.getByText('S/ 2,388')).toBeTruthy();
  fireEvent.click(screen.getByRole('button', { name: 'Elegir Municipal' }));
  await screen.findByRole('heading', { name: 'Confirmar plan' });
  expect(screen.queryByRole('button', { name: 'Elegir Integral' })).toBeNull();
  fireEvent.click(screen.getByRole('button', { name: 'Ir a pagar' }));
  await waitFor(() => expect(irA).toHaveBeenCalledWith('https://pagar.ejemplo/1'));
  expect(servicios.crearPago).toHaveBeenCalledWith('municipal', 'anual');
  expect(servicios.cambiarPlan).not.toHaveBeenCalled();
});

it('un enlace con el plan elegido llega directo a la confirmación y se puede volver', async () => {
  abrir('/administrador/plan/elegir?plan=integral&periodo=anual');
  await screen.findByRole('button', { name: 'Ir a pagar' });
  expect(screen.getByText('S/ 4,188')).toBeTruthy();
  fireEvent.click(screen.getByRole('button', { name: 'Ver los demás planes' }));
  await screen.findByRole('button', { name: 'Elegir Municipal' });
});

it('sin pagos activos el cambio se confirma y vuelve a Mi plan', async () => {
  suscripcion({ plan: MUNICIPAL, pagos_activos: false });
  servicios.cambiarPlan.mockResolvedValue({ mensaje: 'Plan actualizado.' });
  abrir('/administrador/plan/elegir');
  fireEvent.click(await screen.findByRole('button', { name: 'Elegir Integral' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Confirmar cambio de plan' }));
  await waitFor(() => expect(servicios.cambiarPlan).toHaveBeenCalledWith('integral'));
  await screen.findByText('Plan actualizado.');
  await screen.findByRole('heading', { name: /Plan Municipal/ });
});

it('al volver de la pasarela verifica el pago y muestra el resultado', async () => {
  servicios.verificarPago.mockResolvedValue({ estado: 'APROBADO', nombre: 'Municipal',
    vence_en: '2027-01-11T12:00:00+00:00' });
  abrir(`/administrador/plan?pago=${COBRO}&payment_id=1000`);
  await screen.findByText('Pago aprobado: el plan Municipal está activo hasta el 11/01/2027. Las funciones nuevas pueden tardar hasta un minuto en habilitarse.');
  expect(servicios.verificarPago).toHaveBeenCalledTimes(1);
  expect(servicios.verificarPago).toHaveBeenCalledWith(COBRO);
});

it.each(['..%2F..%2Flogout%3F', 'abc', `${COBRO}%2F..`])(
  'un enlace manipulado (%s) no envía ninguna petición', async (valor) => {
    abrir(`/administrador/plan?pago=${valor}`);
    await screen.findByRole('heading', { name: /Plan Básico/ });
    expect(servicios.verificarPago).not.toHaveBeenCalled();
  });

it('si falla la confirmación al volver, conserva la dirección para reintentar', async () => {
  servicios.verificarPago.mockRejectedValue(Object.assign(new Error('No hay conexión.'), { estado: 0 }));
  abrir(`/administrador/plan?pago=${COBRO}`);
  await screen.findByText('No hay conexión. Recarga la página para volver a confirmar el pago.');
  expect(screen.getByTestId('direccion').textContent).toBe(`?pago=${COBRO}`);
});

it('si el usuario se va mientras se crea el cobro, no se le lleva a pagar', async () => {
  let responder;
  servicios.crearPago.mockReturnValue(new Promise((resolver) => { responder = resolver; }));
  const irA = vi.fn();
  abrir('/administrador/plan/elegir?plan=municipal&periodo=mensual', { irA });
  fireEvent.click(await screen.findByRole('button', { name: 'Ir a pagar' }));
  fireEvent.click(screen.getByRole('link', { name: 'Volver a Mi plan' }));
  await screen.findByRole('heading', { name: /Plan Básico/ });
  await act(async () => responder({ id: 'p1', url: 'https://pagar.ejemplo/1' }));
  expect(irA).not.toHaveBeenCalled();
});

it('al volver con «Atrás» el botón de pago se puede usar otra vez', async () => {
  servicios.crearPago.mockResolvedValue({ id: 'p1', url: 'https://pagar.ejemplo/1' });
  const irA = vi.fn();
  abrir('/administrador/plan/elegir?plan=municipal&periodo=mensual', { irA });
  fireEvent.click(await screen.findByRole('button', { name: 'Ir a pagar' }));
  await waitFor(() => expect(irA).toHaveBeenCalled());
  expect(screen.getByRole('button', { name: 'Abriendo el pago…' }).disabled).toBe(true);
  act(() => { window.dispatchEvent(Object.assign(new Event('pageshow'), { persisted: true })); });
  expect(screen.getByRole('button', { name: 'Ir a pagar' }).disabled).toBe(false);
});

it.each([
  ['basico', INTEGRAL, enDias(365), /pierdes los 365 días que le quedan a Integral/],
  ['municipal', INTEGRAL, enDias(1), /desde que se confirma el pago: pierdes el día que le queda/],
  ['basico', INTEGRAL, null, /no tiene vencimiento.*tendrás que pagarlo/],
])('antes de pasar a %s avisa lo que se pierde', async (codigo, plan, vence, texto) => {
  suscripcion({ plan, periodo: 'anual', vence_en: vence });
  abrir(`/administrador/plan/elegir?plan=${codigo}`);
  await screen.findByText(texto);
});

it('un enlace anual de un plan sin precio anual cae al pago mensual', async () => {
  servicios.planes.mockResolvedValue({ planes: [BASICO, { ...MUNICIPAL, precio_anual: 0 }] });
  servicios.crearPago.mockResolvedValue({ id: 'p1', url: 'https://pagar.ejemplo/1' });
  abrir('/administrador/plan/elegir?plan=municipal&periodo=anual', { irA: vi.fn() });
  fireEvent.click(await screen.findByRole('button', { name: 'Ir a pagar' }));
  await waitFor(() => expect(servicios.crearPago).toHaveBeenCalledWith('municipal', 'mensual'));
});

it('si no cargan los planes lo dice y permite reintentar', async () => {
  servicios.planes.mockRejectedValueOnce(new Error('No hay conexión.'));
  abrir('/administrador/plan/elegir');
  await screen.findByText('No hay conexión.');
  fireEvent.click(screen.getByRole('button', { name: 'Reintentar' }));
  await screen.findByRole('button', { name: 'Elegir Municipal' });
});

it('un pago pendiente se puede verificar desde el historial', async () => {
  servicios.pagos.mockResolvedValue({ pagos: [{ id: 'p9', plan: 'integral', nombre: 'Integral',
    periodo: 'mensual', monto: 349, estado: 'PENDIENTE', fecha: '2026-12-12T12:00:00+00:00' }] });
  servicios.verificarPago.mockResolvedValue({ estado: 'PENDIENTE' });
  abrir();
  fireEvent.click(await screen.findByRole('button', { name: 'Verificar' }));
  await screen.findByText(/todavía no está confirmado/);
  expect(servicios.verificarPago).toHaveBeenCalledWith('p9');
});

it('antes de pagar dice cuánto dura el enlace', async () => {
  abrir('/administrador/plan/elegir?plan=municipal');
  await screen.findByText(/El enlace de pago vence en 5 minutos\./);
});

it('un intento con el enlace vencido se muestra así y al verificar lo explica', async () => {
  const vencido = { id: 'p9', plan: 'municipal', nombre: 'Municipal', periodo: 'mensual', monto: 199,
    estado: 'PENDIENTE', enlace_vencido: true, fecha: '2026-12-12T12:00:00+00:00' };
  servicios.pagos.mockResolvedValue({ pagos: [vencido] });
  servicios.verificarPago.mockResolvedValue(vencido);
  abrir();
  await screen.findByText('Vencido');
  fireEvent.click(screen.getByRole('button', { name: 'Verificar' }));
  await screen.findByText(/El enlace de pago venció y no se registró ningún pago/);
});

it('avisa cuando el plan venció', async () => {
  suscripcion({ plan_vencido: 'Municipal', vence_en: '2026-12-01T12:00:00+00:00' });
  abrir();
  await screen.findByText(/Tu plan Municipal venció el 01\/12\/2026/);
  expect(screen.getByText('Sin vencimiento')).toBeTruthy();
});

it('avisa con color cuando quedan pocos días', async () => {
  suscripcion({ plan: INTEGRAL, periodo: 'mensual', vence_en: enDias(1) });
  const { container } = abrir();
  await screen.findByText('1 día');
  expect(container.querySelector('.plan-vigencia.pronto')).toBeTruthy();
  expect(screen.getByRole('link', { name: 'Cambiar de plan' })).toBeTruthy();
});

it('la configuración se bloquea e indica desde qué plan está disponible', async () => {
  render(<MemoryRouter><ConfiguracionAdministrador /></MemoryRouter>);
  await screen.findByText(/Tu plan actual no incluye esta función/);
  expect(await screen.findByText('Municipal')).toBeTruthy();
  expect(screen.getByRole('link', { name: 'Mejorar plan' }).getAttribute('href'))
    .toBe('/administrador/plan/elegir');
});

it('la auditoría con plan Municipal se ve, pero exportarla queda bloqueado', async () => {
  servicios.funciones.mockResolvedValue(funcionesDe(MUNICIPAL));
  render(<MemoryRouter><AuditoriaAdministrador /></MemoryRouter>);
  const boton = await screen.findByRole('button', { name: /Exportar auditoría/ });
  expect(boton.disabled).toBe(true);
  await screen.findByText('Disponible desde el plan Integral');
});

it('Ver más detalles despliega qué ofrece y qué no cada plan', async () => {
  abrir('/administrador/plan/elegir');
  fireEvent.click(await screen.findByRole('button', { name: 'Ver más detalles' }));
  const fila = screen.getByRole('row', { name: /Exportar auditoría en CSV/ });
  const marcas = [...fila.querySelectorAll('svg')].map((marca) => marca.getAttribute('aria-label'));
  expect(marcas).toEqual(['No incluido', 'No incluido', 'Incluido']);
  expect(screen.getByRole('row', { name: /Cuentas internas activas/ }).textContent)
    .toContain('Hasta 8Hasta 25Hasta 80');
});

const sinConfirmar = (id, extra = {}) => ({ id, plan: 'municipal', nombre: 'Municipal', periodo: 'mensual',
  monto: 199, estado: 'PENDIENTE', sin_intento: true, fecha: new Date().toISOString(), ...extra });
const APROBADO = { estado: 'APROBADO', nombre: 'Municipal', vence_en: '2027-01-11T12:00:00+00:00' };
const HALLAZGO = /Confirmamos un pago que no se había registrado: el plan Municipal/;

it('al entrar confirma un cobro pagado que nunca volvió de la pasarela', async () => {
  servicios.pagos.mockResolvedValue({ pagos: [sinConfirmar('p2'), sinConfirmar('p1')] });
  servicios.verificarPago.mockImplementation(async (id) => (id === 'p1' ? APROBADO : { estado: 'PENDIENTE' }));
  abrir();
  await screen.findByText(HALLAZGO);
  expect(servicios.verificarPago.mock.calls).toEqual([['p1'], ['p2']]); // del más antiguo al más reciente
  expect(servicios.suscripcion.mock.calls.length).toBeGreaterThan(1);
});

it('no pregunta por lo aprobado ni por intentos viejos', async () => {
  const hace = (dias) => new Date(Date.now() - dias * 86400000).toISOString();
  servicios.pagos.mockResolvedValue({ pagos: [sinConfirmar('a', { estado: 'APROBADO', sin_intento: false }),
    sinConfirmar('viejo', { fecha: hace(2) }), sinConfirmar('revision', { sin_intento: false, fecha: hace(2) })] });
  servicios.verificarPago.mockResolvedValue({ estado: 'PENDIENTE' });
  abrir();
  await waitFor(() => expect(servicios.verificarPago).toHaveBeenCalledWith('revision'));
  expect(servicios.verificarPago).toHaveBeenCalledTimes(1);
});

it('antes de dejar pagar otra vez también pregunta por lo pendiente', async () => {
  servicios.pagos.mockResolvedValue({ pagos: [sinConfirmar('p1')] });
  servicios.verificarPago.mockResolvedValue(APROBADO);
  abrir('/administrador/plan/elegir?plan=municipal&periodo=mensual');
  await screen.findByText(HALLAZGO);
});

it('salir de la pasarela sin pagar no se anuncia como un pago en curso', async () => {
  servicios.verificarPago.mockResolvedValue({ estado: 'PENDIENTE', sin_intento: true });
  abrir(`/administrador/plan?pago=${COBRO}`);
  await screen.findByText(/No se registró ningún pago/);
  expect(screen.queryByText(/todavía no está confirmado/)).toBeNull();
});

const EN_REVISION = sinConfirmar('r1', { sin_intento: false });
const AVISO_REVISION = /Tienes un pago de S\/ 199 \(plan Municipal\) en revisión/;

it.each(['', '?plan=municipal&periodo=mensual'])(
  'con un pago en revisión avisa antes de volver a pagar (%s)', async (consulta) => {
    servicios.pagos.mockResolvedValue({ pagos: [EN_REVISION] });
    servicios.verificarPago.mockResolvedValue({ ...EN_REVISION });
    abrir(`/administrador/plan/elegir${consulta}`);
    await screen.findByText(AVISO_REVISION);
  });

it('si el pago en revisión ya se resolvió, no avisa', async () => {
  servicios.pagos.mockResolvedValue({ pagos: [EN_REVISION] });
  servicios.verificarPago.mockResolvedValue({ estado: 'RECHAZADO', sin_intento: false });
  abrir('/administrador/plan/elegir?plan=municipal&periodo=mensual');
  await screen.findByRole('button', { name: 'Ir a pagar' });
  await waitFor(() => expect(screen.queryByText(AVISO_REVISION)).toBeNull());
  expect(servicios.verificarPago).toHaveBeenCalledWith('r1');
});

it('un intento abandonado no se anuncia como pago en revisión', async () => {
  servicios.pagos.mockResolvedValue({ pagos: [sinConfirmar('a1')] });
  servicios.verificarPago.mockResolvedValue({ estado: 'PENDIENTE', sin_intento: true });
  abrir('/administrador/plan/elegir?plan=municipal&periodo=mensual');
  await waitFor(() => expect(servicios.verificarPago).toHaveBeenCalledWith('a1'));
  expect(screen.queryByText(/en revisión/)).toBeNull();
});

const PAGADO = { id: 'a1b2c3d4-0000-4000-8000-000000000000', plan: 'municipal', nombre: 'Municipal',
  periodo: 'mensual', monto: 199, estado: 'APROBADO', fecha: '2026-12-12T15:30:00Z',
  vence_en: '2027-01-11T15:31:00Z', operacion: 'PAY01EJEMPLO', medio: 'credit_card:master' };

const RUTA_CONSTANCIA = `/administrador/plan/constancia/${PAGADO.id}`;

it('desde el historial se entra a la constancia, se imprime y se vuelve a Mi plan', async () => {
  const imprimir = vi.spyOn(window, 'print').mockImplementation(() => {});
  document.title = 'UrbanCloud AI';
  servicios.pagos.mockResolvedValue({ pagos: [PAGADO] });
  abrir();
  const enlace = await screen.findByRole('link', { name: 'Ver detalles' });
  expect(enlace.getAttribute('href')).toBe(RUTA_CONSTANCIA);
  fireEvent.click(enlace);
  const hoja = await screen.findByRole('article', { name: 'Constancia UC-A1B2C3D4' });
  ['S/ 199.00', 'Pago aprobado', 'Plan Municipal', 'Suscripción mensual', '12/12/2026 al 11/01/2027',
    'PAY01EJEMPLO', 'Medio de pagoTarjeta de crédito Mastercard', 'Procesado porMercado Pago', 'Documento informativo: no reemplaza a la boleta ni a la factura.']
    .forEach((texto) => expect(hoja.textContent).toContain(texto));
  expect(screen.queryByRole('dialog')).toBeNull();
  expect(hoja.querySelector('img')).toBeNull(); // el logo ya está en el menú y en la barra
  expect(document.title).toBe('Constancia UC-A1B2C3D4 - UrbanCloud AI');
  fireEvent.click(screen.getByRole('button', { name: 'Imprimir o guardar PDF' }));
  expect(imprimir).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByRole('link', { name: 'Volver a Mi plan' }));
  await screen.findByRole('heading', { name: 'Historial de pagos' });
  expect(document.title).toBe('UrbanCloud AI');
  imprimir.mockRestore();
});

it.each([
  ['debit_card:yape', 'Medio de pagoYape'],
  ['debit_card:debvisa', 'Medio de pagoTarjeta de débito Visa'],
  ['account_money:account_money', 'Medio de pagoSaldo en Mercado Pago'],
])('la constancia distingue el medio %s del proveedor', async (medio, texto) => {
  servicios.pagos.mockResolvedValue({ pagos: [{ ...PAGADO, medio }] });
  abrir(RUTA_CONSTANCIA);
  const hoja = await screen.findByRole('article');
  expect(hoja.textContent).toContain(texto);
  expect(within(hoja).getByText('Mercado Pago')).toBeTruthy();
});

it('sin medio informado no inventa uno', async () => {
  servicios.pagos.mockResolvedValue({ pagos: [{ ...PAGADO, medio: null }] });
  abrir(RUTA_CONSTANCIA);
  expect((await screen.findByRole('article')).textContent).not.toContain('Medio de pago');
});

it.each([
  ['no existe', []],
  ['no está aprobado', [{ ...PAGADO, estado: 'RECHAZADO' }]],
])('no muestra constancia de un pago que %s', async (_caso, lista) => {
  servicios.pagos.mockResolvedValue({ pagos: lista });
  abrir(RUTA_CONSTANCIA);
  await screen.findByText('No encontramos esa constancia.');
  expect(screen.queryByRole('article')).toBeNull();
  expect(screen.queryByRole('button', { name: 'Imprimir o guardar PDF' })).toBeNull();
});

it('un pago sin aprobar no ofrece constancia', async () => {
  servicios.pagos.mockResolvedValue({ pagos: [{ ...PAGADO, estado: 'RECHAZADO', operacion: null }] });
  abrir();
  await screen.findByRole('button', { name: 'Verificar' });
  expect(screen.queryByRole('link', { name: 'Ver detalles' })).toBeNull();
});

const sinFuncionTodavia = () => Object.assign(
  new Error('Tu plan actual no incluye esta función. Mejora tu plan para usarla.'), { estado: 403 });

it('recién pagado, avisa que la función se está habilitando y reintenta sola', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  servicios.funciones.mockResolvedValue(funcionesDe(MUNICIPAL));
  servicios.auditoria.mockRejectedValueOnce(sinFuncionTodavia())
    .mockResolvedValue({ data: [], last_page: 1 });
  render(<MemoryRouter><AuditoriaAdministrador /></MemoryRouter>);
  expect(await screen.findByText('Estamos habilitando las mejoras de tu plan.')).toBeTruthy();
  expect(screen.queryByText(/no incluye esta función/)).toBeNull();
  await act(() => vi.advanceTimersByTimeAsync(5000));
  expect(await screen.findByRole('table')).toBeTruthy();
  expect(servicios.auditoria).toHaveBeenCalledTimes(2);
  vi.useRealTimers();
});

it('si la función sigue sin habilitarse, deja de reintentar y muestra el motivo', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  servicios.funciones.mockResolvedValue(funcionesDe(MUNICIPAL));
  servicios.configuracion.mockRejectedValue(sinFuncionTodavia());
  render(<MemoryRouter><ConfiguracionAdministrador /></MemoryRouter>);
  await screen.findByText('Estamos habilitando las mejoras de tu plan.');
  for (let vez = 0; vez < 10; vez += 1) await act(() => vi.advanceTimersByTimeAsync(5000));
  expect((await screen.findByRole('alert')).textContent).toMatch(/no incluye esta función/);
  expect(servicios.configuracion).toHaveBeenCalledTimes(10);
  vi.useRealTimers();
});

it('el selector solo anuncia meses gratis si el año cuesta menos que doce mensualidades', () => {
  const { rerender } = render(<SelectorPeriodo planes={PLANES} periodo="mensual" alCambiar={() => {}} />);
  expect(screen.getByRole('button', { name: 'Anual' })).toBeTruthy();
  const conDescuento = PLANES.map((plan) => ({ ...plan, precio_anual: plan.precio_mensual * 10 }));
  rerender(<SelectorPeriodo planes={conDescuento} periodo="mensual" alCambiar={() => {}} />);
  expect(screen.getByRole('button', { name: 'Anual · 2 meses gratis' })).toBeTruthy();
});
