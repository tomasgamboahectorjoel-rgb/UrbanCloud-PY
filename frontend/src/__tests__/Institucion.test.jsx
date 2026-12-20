import { beforeEach, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router';
import { InstitucionAdministrador } from '../paginas/Administrador';
import { PaginaConstancia } from '../paginas/Constancia';
import { Marca } from '../componentes/Marca';
import { InformacionInstitucion } from '../paginas/InformacionInstitucion';
import { ProveedorInstitucion } from '../contexto/Institucion';

const servicios = vi.hoisted(() => ({ institucion: vi.fn(), guardarInstitucion: vi.fn(), pagos: vi.fn() }));
const http = vi.hoisted(() => ({ obtener: vi.fn() }));

vi.mock('../servicios/servicioDatos', () => ({ servicioDatos: servicios }));
vi.mock('../servicios/servicioHttp', () => ({ servicioHttp: http }));

const COMPLETA = {
  nombre: 'Municipalidad Distrital de Prueba', nombre_corto: 'Prueba', correo: 'atencion@prueba.gob.pe',
  telefono: '043 123456', direccion: '',
};

beforeEach(() => {
  servicios.institucion.mockReset().mockResolvedValue(COMPLETA);
  servicios.guardarInstitucion.mockReset().mockImplementation(async (datos) => datos);
  http.obtener.mockReset().mockResolvedValue(COMPLETA);
  servicios.pagos.mockReset().mockResolvedValue({ pagos: [{
    id: 'abcdef12-0000-0000-0000-000000000000', estado: 'APROBADO', monto: 199, fecha: '2026-12-19T15:00:00Z',
    vence_en: '2027-01-18T15:00:00Z', periodo: 'mensual', nombre: 'Municipal', medio: 'credit_card:master', operacion: '123',
  }] });
});

it('muestra los datos actuales y una vista previa que sigue lo que se escribe', async () => {
  render(<MemoryRouter><InstitucionAdministrador /></MemoryRouter>);
  const corto = await screen.findByLabelText('Nombre corto');
  expect(corto.value).toBe('Prueba');
  fireEvent.change(corto, { target: { value: 'Santa Rosa' } });
  const previa = screen.getByLabelText('Vista previa');
  expect(previa.textContent).toContain('Santa Rosa');
  expect(previa.textContent).toContain('Información de la institución');
  expect(previa.textContent).toContain('atencion@prueba.gob.pe');
});

it('guarda todos los campos y avisa', async () => {
  render(<MemoryRouter><InstitucionAdministrador /></MemoryRouter>);
  fireEvent.change(await screen.findByLabelText('Dirección de atención'), { target: { value: 'Av. Pacífico 123' } });
  fireEvent.click(screen.getByRole('button', { name: 'Guardar' }));
  await waitFor(() => expect(servicios.guardarInstitucion).toHaveBeenCalledTimes(1));
  expect(servicios.guardarInstitucion.mock.calls[0][0]).toEqual({ ...COMPLETA, direccion: 'Av. Pacífico 123' });
  expect(await screen.findByText('Datos de la institución guardados.')).toBeTruthy();
});

it('permite descartar los cambios sin guardar', async () => {
  render(<MemoryRouter><InstitucionAdministrador /></MemoryRouter>);
  const nombre = await screen.findByLabelText('Nombre oficial');
  expect(screen.getByRole('button', { name: 'Descartar cambios' }).disabled).toBe(true);
  fireEvent.change(nombre, { target: { value: 'Otro nombre' } });
  fireEvent.click(screen.getByRole('button', { name: 'Descartar cambios' }));
  expect(screen.getByLabelText('Nombre oficial').value).toBe(COMPLETA.nombre);
  expect(servicios.guardarInstitucion).not.toHaveBeenCalled();
});

it('el menú lateral usa el nombre corto de la institución configurada', async () => {
  render(<ProveedorInstitucion><Marca /></ProveedorInstitucion>);
  expect(await screen.findByText('Prueba')).toBeTruthy();
});

it('sin conexión la marca conserva los valores iniciales', async () => {
  http.obtener.mockRejectedValue(new Error('sin red'));
  render(<ProveedorInstitucion><Marca /></ProveedorInstitucion>);
  await waitFor(() => expect(http.obtener).toHaveBeenCalled());
  expect(screen.getByText('Nuevo Chimbote')).toBeTruthy();
});

it('la constancia indica a qué institución corresponde', async () => {
  render(<MemoryRouter initialEntries={['/constancia/abcdef12-0000-0000-0000-000000000000']}>
    <ProveedorInstitucion><Routes><Route path="/constancia/:id" element={<PaginaConstancia />} /></Routes></ProveedorInstitucion>
  </MemoryRouter>);
  expect((await screen.findAllByText('Municipalidad Distrital de Prueba')).length).toBeGreaterThan(0);
});

it('la vista de información muestra solo los datos que la institución completó y permite volver', async () => {
  render(<MemoryRouter initialEntries={['/inicio', '/institucion']} initialIndex={1}>
    <ProveedorInstitucion><Routes>
      <Route path="/inicio" element={<p>Pantalla anterior</p>} />
      <Route path="/institucion" element={<InformacionInstitucion />} />
    </Routes></ProveedorInstitucion></MemoryRouter>);
  expect(await screen.findByText('Información de la institución')).toBeTruthy();
  expect(screen.getByText('Municipalidad Distrital de Prueba')).toBeTruthy();
  expect(screen.getByRole('link', { name: '043 123456' }).getAttribute('href')).toBe('tel:043123456');
  expect(screen.getByRole('link', { name: 'atencion@prueba.gob.pe' }).getAttribute('href')).toBe('mailto:atencion@prueba.gob.pe');
  expect(screen.queryByText('Dirección')).toBeNull();
  fireEvent.click(screen.getByRole('button', { name: 'Volver' }));
  expect(await screen.findByText('Pantalla anterior')).toBeTruthy();
});
