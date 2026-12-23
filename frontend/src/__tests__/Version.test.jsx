import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router';
import { LayoutPortada } from '../paginas/Portada';
import { TEXTO_PIE, VERSION } from '../utilidades/version';
import paquete from '../../package.json';

const sesion = vi.hoisted(() => ({ usuario: null, cargando: false, iniciar: vi.fn(), registrar: vi.fn() }));

vi.mock('../servicios/servicioDatos', () => ({ servicioDatos: { planes: vi.fn().mockResolvedValue({ planes: [] }) } }));
vi.mock('../contexto/Sesion', () => ({
  usarSesion: () => sesion,
  rutasPorRol: { Ciudadano: '/ciudadano', Operador: '/operador', Administrador: '/administrador' },
}));

describe('versión del sistema', () => {
  it('sale de package.json', () => {
    expect(VERSION).toBe(paquete.version);
    expect(VERSION).toMatch(/^\d+\.\d+\.\d+/);
  });

  it('el pie de la portada y el del sistema muestran el año y la versión', () => {
    render(<MemoryRouter initialEntries={['/']}><Routes>
      <Route element={<LayoutPortada />}><Route path="/" element={null} /></Route>
    </Routes></MemoryRouter>);
    expect(TEXTO_PIE).toBe(`© 2026 UrbanCloud AI · Proyecto académico · v${paquete.version}`);
    expect(screen.getByText(`© 2026 UrbanCloud AI · v${paquete.version}`)).toBeTruthy();
  });
});
