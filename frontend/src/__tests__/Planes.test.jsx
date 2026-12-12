import { beforeEach, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { AuditoriaAdministrador, ConfiguracionAdministrador } from '../paginas/Administrador';
import { MiPlan, PaginaPlanes } from '../paginas/Planes';

const servicios = vi.hoisted(() => ({
  planes: vi.fn(), suscripcion: vi.fn(), funciones: vi.fn(), catalogos: vi.fn(),
  cambiarPlan: vi.fn(), configuracion: vi.fn(), auditoria: vi.fn(),
  pagos: vi.fn(), crearPago: vi.fn(), verificarPago: vi.fn(),
  exportarAuditoria: vi.fn(),
}));

vi.mock('../servicios/servicioDatos', () => ({ servicioDatos: servicios }));

const PLANES = [
  { codigo: 'basico', nombre: 'Básico', descripcion: 'Para empezar.', precio_mensual: 0, nivel_ia: 'basico',
    limites: { cuentas_internas: 8 },
    funciones: { configuracion: false, auditoria: false, exportar_incidencias: false, exportar_auditoria: false } },
  { codigo: 'municipal', nombre: 'Municipal', descripcion: 'Para la municipalidad.', precio_mensual: 199, nivel_ia: 'intermedio',
    limites: { cuentas_internas: 25 },
    funciones: { configuracion: true, auditoria: true, exportar_incidencias: true, exportar_auditoria: false } },
  { codigo: 'integral', nombre: 'Integral', descripcion: 'Todo incluido.', precio_mensual: 349, nivel_ia: 'avanzado',
    limites: { cuentas_internas: 80 },
    funciones: { configuracion: true, auditoria: true, exportar_incidencias: true, exportar_auditoria: true } },
];

function funcionesDe(plan) {
  return { plan: plan.codigo, nombre: plan.nombre, funciones: plan.funciones, limites: plan.limites };
}

beforeEach(() => {
  Object.values(servicios).forEach((mock) => mock.mockReset());
  servicios.planes.mockResolvedValue({ planes: PLANES });
  servicios.catalogos.mockResolvedValue({ distritos: [{ id: 1, nombre: 'Nuevo Chimbote' }] });
  servicios.suscripcion.mockResolvedValue({ plan: PLANES[1],
    uso: { periodo: '2026-12', reportes: 7 } });
  servicios.funciones.mockResolvedValue(funcionesDe(PLANES[0]));
  servicios.configuracion.mockResolvedValue([]);
  servicios.auditoria.mockResolvedValue({ data: [], last_page: 1 });
});

it('la página pública muestra los tres planes con su precio', async () => {
  render(<MemoryRouter><PaginaPlanes /></MemoryRouter>);
  await screen.findByRole('heading', { name: 'Integral' });
  expect(screen.getByText('Gratis')).toBeTruthy();
  expect(screen.getByText('S/ 199')).toBeTruthy();
  expect(screen.getByText('S/ 349')).toBeTruthy();
  expect(screen.getAllByText('Exportar auditoría en CSV')).toHaveLength(1);
});

it('el administrador cambia de plan sin elegir distritos', async () => {
  servicios.cambiarPlan.mockResolvedValue({ mensaje: 'Plan actualizado.' });
  render(<MemoryRouter><MiPlan /></MemoryRouter>);
  await screen.findByText('Reportes este mes');
  expect(screen.getByText('7')).toBeTruthy();
  fireEvent.click(await screen.findByRole('button', { name: 'Elegir Integral' }));
  expect(screen.queryByText(/distrito/i)).toBeNull();
  fireEvent.click(await screen.findByRole('button', { name: 'Confirmar cambio de plan' }));
  await waitFor(() => expect(servicios.cambiarPlan).toHaveBeenCalledWith('integral'));
  await screen.findByText('Plan actualizado.');
});

it('los planes ya no mencionan distritos', async () => {
  render(<MemoryRouter><PaginaPlanes /></MemoryRouter>);
  await screen.findByRole('heading', { name: 'Integral' });
  expect(screen.queryByText(/distrito/i)).toBeNull();
});

it('la configuración se bloquea e indica desde qué plan está disponible', async () => {
  render(<MemoryRouter><ConfiguracionAdministrador /></MemoryRouter>);
  await screen.findByText(/Tu plan actual no incluye esta función/);
  expect(await screen.findByText('Municipal')).toBeTruthy();
});

it('la auditoría con plan Municipal se ve, pero exportarla queda bloqueado', async () => {
  servicios.funciones.mockResolvedValue(funcionesDe(PLANES[1]));
  render(<MemoryRouter><AuditoriaAdministrador /></MemoryRouter>);
  const boton = await screen.findByRole('button', { name: /Exportar auditoría/ });
  expect(boton.disabled).toBe(true);
  await screen.findByText('Disponible desde el plan Integral');
});

const CON_ANUAL = PLANES.map((plan) => ({ ...plan, precio_anual: plan.precio_mensual * 10 }));

function conPagos(extra = {}) {
  servicios.planes.mockResolvedValue({ planes: CON_ANUAL });
  servicios.suscripcion.mockResolvedValue({ plan: CON_ANUAL[0], pagos_activos: true,
    uso: { periodo: '2026-12', reportes: 0 }, vence_en: null, plan_vencido: null, ...extra });
  servicios.pagos.mockResolvedValue({ pagos: [] });
}

const abrir = (ruta = '/', props = {}) =>
  render(<MemoryRouter initialEntries={[ruta]}><MiPlan {...props} /></MemoryRouter>);

it('paga un plan anual y sale hacia la pasarela', async () => {
  conPagos();
  servicios.crearPago.mockResolvedValue({ id: 'p1', url: 'https://pagar.ejemplo/1' });
  const irA = vi.fn();
  abrir('/', { irA });
  fireEvent.click(await screen.findByRole('button', { name: /Anual/ }));
  expect(screen.getByRole('button', { name: /Anual · 2 meses gratis/ })).toBeTruthy();
  expect(screen.getByText('S/ 1,990')).toBeTruthy();
  fireEvent.click(screen.getByRole('button', { name: 'Pagar Municipal' }));
  fireEvent.click(screen.getByRole('button', { name: 'Ir a pagar' }));
  await waitFor(() => expect(irA).toHaveBeenCalledWith('https://pagar.ejemplo/1'));
  expect(servicios.crearPago).toHaveBeenCalledWith('municipal', 'anual');
  expect(servicios.cambiarPlan).not.toHaveBeenCalled();
});

it('al volver de la pasarela verifica el pago y muestra el resultado', async () => {
  conPagos();
  servicios.verificarPago.mockResolvedValue({ estado: 'APROBADO', nombre: 'Municipal',
    vence_en: '2027-01-11T12:00:00+00:00' });
  abrir('/?pago=abc&payment_id=1000');
  await screen.findByText('Pago aprobado: el plan Municipal está activo hasta el 11/01/2027.');
  expect(servicios.verificarPago).toHaveBeenCalledTimes(1);
  expect(servicios.verificarPago).toHaveBeenCalledWith('abc', '1000');
});

it('ofrece renovar el plan vigente y verificar un pago pendiente', async () => {
  conPagos({ plan: CON_ANUAL[1], vence_en: '2027-01-11T12:00:00+00:00' });
  servicios.pagos.mockResolvedValue({ pagos: [{ id: 'p9', plan: 'integral', nombre: 'Integral',
    periodo: 'mensual', monto: 349, estado: 'PENDIENTE', fecha: '2026-12-12T12:00:00+00:00' }] });
  servicios.verificarPago.mockResolvedValue({ estado: 'PENDIENTE' });
  abrir();
  await screen.findByRole('button', { name: 'Renovar' });
  expect(screen.getByText('Vence el 11/01/2027')).toBeTruthy();
  fireEvent.click(await screen.findByRole('button', { name: 'Verificar' }));
  await screen.findByText(/todavía no está confirmado/);
  expect(servicios.verificarPago).toHaveBeenCalledWith('p9', undefined);
});

it('avisa cuando el plan venció', async () => {
  conPagos({ plan_vencido: 'Municipal', vence_en: '2026-12-01T12:00:00+00:00' });
  abrir();
  await screen.findByText(/Tu plan Municipal venció el 01\/12\/2026/);
});
