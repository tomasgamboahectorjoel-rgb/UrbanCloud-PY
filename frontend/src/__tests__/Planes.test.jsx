import { beforeEach, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router';
import { AuditoriaAdministrador, ConfiguracionAdministrador } from '../paginas/Administrador';
import { ElegirPlan, MiPlan } from '../paginas/Planes';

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
    precio_anual: 1990, orden: 2, nivel_ia: 'intermedio', limites: { cuentas_internas: 25 },
    funciones: { configuracion: true, auditoria: true, exportar_incidencias: true, exportar_auditoria: false } },
  { codigo: 'integral', nombre: 'Integral', descripcion: 'Todo incluido.', precio_mensual: 349,
    precio_anual: 3490, orden: 3, nivel_ia: 'avanzado', limites: { cuentas_internas: 80 },
    funciones: { configuracion: true, auditoria: true, exportar_incidencias: true, exportar_auditoria: true } },
];
const [BASICO, MUNICIPAL, INTEGRAL] = PLANES;
const enDias = (dias) => new Date(Date.now() + dias * 86400000 - 60000).toISOString();

function funcionesDe(plan) {
  return { plan: plan.codigo, nombre: plan.nombre, funciones: plan.funciones, limites: plan.limites };
}

function suscripcion(extra = {}) {
  servicios.suscripcion.mockResolvedValue({ plan: BASICO, pagos_activos: true, periodo: null,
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

function abrir(ruta = '/administrador/plan', props = {}) {
  return render(<MemoryRouter initialEntries={[ruta]}><Routes>
    <Route path="/administrador/plan" element={<MiPlan />} />
    <Route path="/administrador/plan/elegir" element={<ElegirPlan {...props} />} />
  </Routes></MemoryRouter>);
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
  fireEvent.click(await screen.findByRole('button', { name: 'Anual · 2 meses gratis' }));
  expect(screen.getByText('S/ 1,990')).toBeTruthy();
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
  expect(screen.getByText('S/ 3,490')).toBeTruthy();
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
  abrir('/administrador/plan?pago=abc&payment_id=1000');
  await screen.findByText('Pago aprobado: el plan Municipal está activo hasta el 11/01/2027.');
  expect(servicios.verificarPago).toHaveBeenCalledTimes(1);
  expect(servicios.verificarPago).toHaveBeenCalledWith('abc', '1000');
});

it('un pago pendiente se puede verificar desde el historial', async () => {
  servicios.pagos.mockResolvedValue({ pagos: [{ id: 'p9', plan: 'integral', nombre: 'Integral',
    periodo: 'mensual', monto: 349, estado: 'PENDIENTE', fecha: '2026-12-12T12:00:00+00:00' }] });
  servicios.verificarPago.mockResolvedValue({ estado: 'PENDIENTE' });
  abrir();
  fireEvent.click(await screen.findByRole('button', { name: 'Verificar' }));
  await screen.findByText(/todavía no está confirmado/);
  expect(servicios.verificarPago).toHaveBeenCalledWith('p9', undefined);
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
