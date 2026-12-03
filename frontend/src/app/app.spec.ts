import { TestBed } from '@angular/core/testing';
import { CarritoService, PesosPipe } from './core/infra';
import { Producto, abiertoAhora, iconoCategoria } from './core/modelos';

const cafe: Producto = { id: 1, nombre: 'Latte', categoria: 'Cafe Caliente', precio: 55, descripcion: '', inventario: 3, tiene_imagen: false, version: 1 };

describe('Café tsic', () => {
  beforeEach(() => localStorage.clear());

  it('el carrito suma total y 10% en puntos', () => {
    const c = TestBed.inject(CarritoService);
    c.agregar(cafe);
    c.agregar(cafe);
    expect(c.piezas()).toBe(2);
    expect(c.total()).toBe(110);
    expect(c.puntosAGanar()).toBe(11);
  });

  it('el carrito no excede el inventario', () => {
    const c = TestBed.inject(CarritoService);
    for (let i = 0; i < 5; i++) c.agregar(cafe);
    expect(c.piezas()).toBe(3);
  });

  it('horario de servicio 7:00 a 11:00 (hora centro de México, UTC-6)', () => {
    expect(abiertoAhora(new Date('2026-12-03T14:00:00Z'))).toBe(true); // 08:00
    expect(abiertoAhora(new Date('2026-12-03T17:30:00Z'))).toBe(false); // 11:30
  });

  it('formatos e iconos', () => {
    expect(new PesosPipe().transform(55)).toContain('55.00');
    expect(iconoCategoria('Bebidas Frias')).toBe('🧊');
  });
});
