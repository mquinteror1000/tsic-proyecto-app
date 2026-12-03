import { ANUNCIO, VERSION_TIENDA } from './anuncio';

describe('Anuncio y versión de la tienda (los edita la Demo 1)', () => {
  it('la versión tiene formato MAYOR.MENOR.PARCHE', () => {
    expect(VERSION_TIENDA).toMatch(/^\d+\.\d+\.\d+$/);
  });

  it('el anuncio es texto corto', () => {
    expect(typeof ANUNCIO).toBe('string');
    expect(ANUNCIO.length).toBeLessThanOrEqual(120);
  });
});
