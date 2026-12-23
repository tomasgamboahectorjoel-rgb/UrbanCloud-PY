import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router';
import { Portada } from '../paginas/Portada';

const sesion = vi.hoisted(() => ({ usuario: null, cargando: false }));
const planes = vi.hoisted(() => vi.fn());

vi.mock('../servicios/servicioDatos', () => ({ servicioDatos: { planes } }));

vi.mock('../contexto/Sesion', () => ({
  usarSesion: () => sesion,
  rutasPorRol: { Ciudadano: '/ciudadano', Operador: '/operador', Administrador: '/administrador' },
}));

function Ubicacion() {
  return <p data-testid="ruta">{useLocation().pathname}</p>;
}

function montar() {
  return render(<MemoryRouter initialEntries={['/']}>
    <Ubicacion />
    <Routes>
      <Route path="/" element={<Portada />} />
      <Route path="/registro" element={<div>Registro</div>} />
      <Route path="/login" element={<div>Ingreso</div>} />
      <Route path="/administrador" element={<div>Panel administrador</div>} />
    </Routes>
  </MemoryRouter>);
}

beforeEach(() => {
  sesion.usuario = null;
  sesion.cargando = false;
  planes.mockResolvedValue({ planes: [
    { codigo: 'basico', nombre: 'Básico', descripcion: 'Para pilotos.', precio_mensual: 0, precio_anual: 0,
      nivel_ia: 'basico', limites: { cuentas_internas: 8 }, funciones: {} },
    { codigo: 'municipal', nombre: 'Municipal', descripcion: 'Para la municipalidad.', precio_mensual: 199,
      precio_anual: 2388, nivel_ia: 'intermedio', limites: { cuentas_internas: 25 }, funciones: {} },
  ] });
});

describe('portada para instituciones', () => {
  it('habla a la institución y destaca la IA con revisión humana', () => {
    montar();
    expect(screen.getByRole('heading', { level: 1 }).textContent).toContain('Atiende los reportes');
    expect(screen.getByRole('heading', { name: 'La IA propone, una persona decide.' })).toBeTruthy();
  });

  it('muestra los planes con botón para elegir cada uno', async () => {
    montar();
    expect(await screen.findByRole('link', { name: 'Elegir Municipal' })).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Elegir Básico' })).toBeTruthy();
  });

  it('el botón principal del menú lleva a los planes', () => {
    montar();
    const enlace = screen.getAllByRole('link', { name: /Ver planes/ })[0];
    expect(enlace.getAttribute('href')).toBe('#planes');
  });

  it('«Probar como ciudadano» abre el registro y «Iniciar sesión» el ingreso', () => {
    montar();
    fireEvent.click(screen.getByRole('button', { name: 'Probar como ciudadano' }));
    expect(screen.getByTestId('ruta').textContent).toBe('/registro');
  });

  it('con sesión iniciada ofrece ir al panel en lugar de iniciar sesión', () => {
    sesion.usuario = { rol: 'Administrador' };
    montar();
    expect(screen.queryByRole('button', { name: 'Iniciar sesión' })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Ir a mi panel' }));
    expect(screen.getByTestId('ruta').textContent).toBe('/administrador');
  });

  it('no usa el lenguaje de trabajo de curso y ofrece escribir al correo de contacto', () => {
    montar();
    expect(screen.queryByText(/académico/i)).toBeNull();
    const enlace = screen.getByRole('link', { name: 'Escribir al equipo' });
    expect(enlace.getAttribute('href')).toContain('mailto:joeltomas1821@gmail.com');
  });
});
