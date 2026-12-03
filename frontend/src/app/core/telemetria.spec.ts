import { nombreSpan, trazasHabilitadas, urlDelSpan } from './telemetria';

describe('Trazas del navegador', () => {
  it('se apagan en desarrollo local y se encienden en cafetsic.com', () => {
    expect(trazasHabilitadas('localhost')).toBe(false);
    expect(trazasHabilitadas('127.0.0.1')).toBe(false);
    expect(trazasHabilitadas('cafetsic.com')).toBe(true);
  });

  it('nombra el span con método y ruta, sin dominio ni query string', () => {
    expect(nombreSpan('post', 'https://cafetsic.com/api/pedidos')).toBe('POST /api/pedidos');
    expect(nombreSpan(undefined, 'https://cafetsic.com/api/catalogo/productos?x=1')).toBe('GET /api/catalogo/productos');
  });

  it('obtiene la URL del span aunque no haya respuesta', () => {
    expect(urlDelSpan({ attributes: { 'url.full': 'https://cafetsic.com/api/auth/yo' } })).toBe('https://cafetsic.com/api/auth/yo');
    expect(urlDelSpan({ attributes: {} })).toBeUndefined();
    expect(urlDelSpan({})).toBeUndefined();
  });
});
