"""Trazas distribuidas con OpenTelemetry (mismo archivo en los 3 microservicios).

- Se activa solo si existe OTEL_EXPORTER_OTLP_ENDPOINT (p. ej. http://tempo:4318).
  Cambiar de Tempo a Jaeger u otro backend OTLP = cambiar ese endpoint, no el codigo.
- Interruptor de emergencia: OTEL_SDK_DISABLED=true (en el manifiesto de GitOps).
- Si algo falla al iniciar, el servicio sigue funcionando sin trazas (nunca se cae por esto).
- Se inicia al importar app.py, es decir dentro de cada worker de gunicorn (sin --preload),
  asi el hilo exportador no se pierde con el fork.
- Instrumenta Flask (peticiones entrantes), psycopg2 (consultas a la BD) y requests
  (llamadas a otros microservicios, propagando el encabezado traceparent).
"""
import json
import logging
import os

_activa = False


def iniciar(app, servicio):
    global _activa
    log = logging.getLogger(servicio)
    if os.getenv("OTEL_SDK_DISABLED", "").lower() == "true" or not os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
        log.info(json.dumps({"level": "INFO", "service": servicio, "msg": "trazas desactivadas"}))
        return False
    try:
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.instrumentation.flask import FlaskInstrumentor
        from opentelemetry.instrumentation.psycopg2 import Psycopg2Instrumentor
        from opentelemetry.instrumentation.requests import RequestsInstrumentor
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        proveedor = TracerProvider(resource=Resource.create({
            "service.name": os.getenv("OTEL_SERVICE_NAME", servicio),
            "service.namespace": "cafetsic",
            "deployment.environment": os.getenv("ENTORNO", "produccion"),
        }))
        # Exportacion en segundo plano: si Tempo no responde se descartan spans, no se bloquea.
        proveedor.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(timeout=5), max_queue_size=2048))
        trace.set_tracer_provider(proveedor)

        FlaskInstrumentor().instrument_app(app, excluded_urls="health,metrics")
        Psycopg2Instrumentor().instrument(skip_dep_check=True)
        RequestsInstrumentor().instrument()
        _activa = True
        log.info(json.dumps({"level": "INFO", "service": servicio, "msg": "trazas activas",
                             "endpoint": os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")}))
    except Exception as e:  # nunca tumbar el servicio por la telemetria
        log.warning(json.dumps({"level": "WARN", "service": servicio, "msg": "no se pudieron activar las trazas",
                                "detalle": repr(e)}))
    return _activa


def ids():
    """(trace_id, span_id) del span actual en hexadecimal, o (None, None)."""
    if not _activa:
        return None, None
    try:
        from opentelemetry import trace
        ctx = trace.get_current_span().get_span_context()
        if ctx.is_valid:
            return format(ctx.trace_id, "032x"), format(ctx.span_id, "016x")
    except Exception:
        pass
    return None, None


def registrar_excepcion(e):
    """Marca el span actual con la excepcion (aparece en rojo en Tempo)."""
    if not _activa:
        return
    try:
        from opentelemetry import trace
        from opentelemetry.trace import Status, StatusCode
        span = trace.get_current_span()
        span.record_exception(e)
        span.set_status(Status(StatusCode.ERROR, str(e)))
    except Exception:
        pass


def cursor_dict():
    """RealDictCursor con trazas. La instrumentacion de psycopg2 solo traza los cursores que
    crea la conexion; si el codigo pasa cursor_factory=RealDictCursor a conn.cursor(), esas
    consultas quedaban fuera de la traza. Sin trazas activas devuelve RealDictCursor normal."""
    from psycopg2.extras import RealDictCursor
    if not _activa:
        return RealDictCursor
    try:
        import psycopg2
        from opentelemetry import trace
        from opentelemetry.instrumentation.dbapi import DatabaseApiIntegration
        from opentelemetry.instrumentation.psycopg2 import Psycopg2Instrumentor, _new_cursor_factory
        db_api = DatabaseApiIntegration(
            "opentelemetry.instrumentation.psycopg2",
            Psycopg2Instrumentor._DATABASE_SYSTEM,
            connection_attributes=Psycopg2Instrumentor._CONNECTION_ATTRIBUTES,
            tracer_provider=trace.get_tracer_provider(),
            connect_module=psycopg2,
        )
        base = _new_cursor_factory(db_api=db_api, base_factory=RealDictCursor)

        class CursorDictTrazado(base):
            # La fabrica sola no conoce la conexion: sin esto sus spans no llevan db.name/host
            # y Tempo dibujaba Postgres dos veces en el mapa ("cafetsic" y "postgresql").
            def execute(self, *args, **kwargs):
                if not db_api.database:
                    db_api.get_connection_attributes(self.connection)
                return super().execute(*args, **kwargs)

        return CursorDictTrazado
    except Exception:
        return RealDictCursor
