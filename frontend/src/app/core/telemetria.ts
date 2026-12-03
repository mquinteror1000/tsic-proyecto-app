// Trazas del navegador (OpenTelemetry web).
//
// Cada llamada a /api/ que hace el frontend (Angular HttpClient con fetch) crea un span en el
// navegador y le agrega el header W3C `traceparent`. Los microservicios Flask continuan esa misma
// traza, asi que en Tempo un pedido se ve de punta a punta: navegador -> svc-pedidos -> Postgres
// -> svc-lealtad. Los spans se envian por lotes a /otlp/v1/traces (mismo dominio, sin CORS), que
// el Ingress reenvia a Tempo con limite de tamano y de peticiones por IP.
import { context, propagation, trace } from '@opentelemetry/api';
import { W3CTraceContextPropagator } from '@opentelemetry/core';
import { OTLPTraceExporter } from '@opentelemetry/exporter-trace-otlp-http';
import { registerInstrumentations } from '@opentelemetry/instrumentation';
import { FetchInstrumentation } from '@opentelemetry/instrumentation-fetch';
import { resourceFromAttributes } from '@opentelemetry/resources';
import { BatchSpanProcessor, StackContextManager, TracerProvider } from '@opentelemetry/sdk-trace';

export const SERVICIO_WEB = 'frontend-web';
export const RUTA_OTLP = '/otlp/v1/traces';

/** En desarrollo local (ng serve) no hay Tempo detras de /otlp: no se envian trazas. */
export function trazasHabilitadas(host = location.hostname): boolean {
  return !/^(localhost|127\.|0\.0\.0\.0|\[::1\])/.test(host);
}

/** Nombre legible en Tempo: "POST /api/pedidos" (sin dominio ni query string). */
export function nombreSpan(metodo: string | undefined, url: string): string {
  return `${(metodo || 'GET').toUpperCase()} ${new URL(url, 'http://x').pathname}`;
}

/** Lee url.full de un span del SDK (la API publica de Span no expone sus atributos). */
export function urlDelSpan(span: object): string | undefined {
  const url = (span as { attributes?: Record<string, unknown> }).attributes?.['url.full'];
  return typeof url === 'string' && url ? url : undefined;
}

export function iniciarTelemetria(): void {
  if (!trazasHabilitadas()) return;
  try {
    const provider = new TracerProvider({
      resource: resourceFromAttributes({ 'service.name': SERVICIO_WEB }),
      spanProcessors: [
        new BatchSpanProcessor({
          exporter: new OTLPTraceExporter({ url: location.origin + RUTA_OTLP }), // el exportador exige URL absoluta
          maxExportBatchSize: 50,
          scheduledDelayMillis: 3000,
        }),
      ],
    });
    // Sin context manager, context.active() siempre esta vacio y no se propaga traceparent.
    context.setGlobalContextManager(new StackContextManager().enable());
    trace.setGlobalTracerProvider(provider);
    propagation.setGlobalPropagator(new W3CTraceContextPropagator());
    registerInstrumentations({
      instrumentations: [
        new FetchInstrumentation({
          // Solo se propaga traceparent al mismo dominio (por defecto) y nunca se traza el envio de trazas.
          ignoreUrls: [/\/otlp\//],
          clearTimingResources: true,
          applyCustomAttributesOnSpan: (span, peticion, resultado) => {
            span.setAttribute('app.pagina', location.pathname);
            // La URL se toma del propio span (url.full): tambien existe cuando no hubo respuesta
            // (peticion cancelada o pagina cerrada), caso en que antes el span quedaba como "GET".
            const url = urlDelSpan(span) ?? (resultado instanceof Response ? resultado.url : undefined);
            if (url) span.updateName(nombreSpan(peticion.method, url));
          },
        }),
      ],
    });
  } catch (e) {
    // La tienda nunca debe dejar de funcionar por la telemetria.
    console.warn('Trazas del navegador deshabilitadas:', e);
  }
}
