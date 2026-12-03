"""svc-pedidos: pedidos de Café tsic.

Ciclo de vida:  recibido -> en_preparacion -> listo -> entregado
- El cliente ve "pendientes" (recibido / en preparacion) y "listos"; al entregarse pasan a
  "pedidos anteriores" con productos, total, fecha y puntos obtenidos.
- Los trabajadores mueven los pedidos en el tablero.
- Cada pedido descuenta inventario de forma atomica (si no alcanza, se rechaza).
- Pagar normal acredita 10% en puntos (svc-lealtad). "Comprar con puntos" canjea el precio.
"""
import os
import random
import time
import json
import logging
import threading
from datetime import datetime, timezone
from decimal import Decimal

import jwt
import requests
import psycopg2
from psycopg2.extras import RealDictCursor
from flask import Flask, jsonify, request, Response
from werkzeug.exceptions import HTTPException

import telemetria
from prometheus_client import (Counter, Gauge, Histogram, generate_latest, CONTENT_TYPE_LATEST,
                               CollectorRegistry, multiprocess)

SERVICIO = "svc-pedidos"
logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(SERVICIO)

app = Flask(__name__)
telemetria.iniciar(app, SERVICIO)
CURSOR_DICT = telemetria.cursor_dict()  # RealDictCursor (con trazas si estan activas)
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024

HTTP_REQUESTS = Counter("http_requests_total", "Total de peticiones HTTP", ["service", "method", "endpoint", "status"])
HTTP_LATENCY = Histogram("http_request_duration_seconds", "Latencia de peticiones HTTP en segundos", ["service", "endpoint"])
# Metrica de negocio (pedidos por minuto = rate(...)). No cambiar el nombre: la usan dashboard y alerta.
PEDIDOS_CREADOS = Counter("cafetsic_pedidos_creados_total", "Total de pedidos creados en Cafeteria TSIC")
VENTAS = Counter("cafetsic_ventas_pesos_total", "Pesos vendidos (pedidos pagados normal)")
PEDIDOS_EN_CURSO = Gauge("cafetsic_pedidos_en_curso", "Pedidos no entregados por estado", ["estado"],
                         multiprocess_mode="livemax")

LEALTAD_URL = os.getenv("LEALTAD_URL", "http://svc-lealtad-svc:5000")
JWT_SECRET = os.getenv("JWT_SECRET", "")
PORCENTAJE_PUNTOS = Decimal("0.10")
SIGUIENTE = {"recibido": "en_preparacion", "en_preparacion": "listo", "listo": "entregado"}
ACTIVOS = ("recibido", "en_preparacion", "listo")


def traza():
    """trace_id/span_id del span actual: permite saltar de un log en Loki a su traza en Tempo."""
    trace_id, span_id = telemetria.ids()
    return {"trace_id": trace_id, "span_id": span_id}


def log(level, msg, **extra):
    logger.info(json.dumps({"level": level, "service": SERVICIO, "msg": msg, **traza(), **extra}, ensure_ascii=False))


def get_db_connection():
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "postgres-svc"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("POSTGRES_DB", "cafetsic"),
        user=os.getenv("POSTGRES_USER", "cafetsic_user"),
        password=os.getenv("POSTGRES_PASSWORD", ""),
    )


def a_json(v):
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, datetime):
        return (v if v.tzinfo else v.replace(tzinfo=timezone.utc)).isoformat()
    if isinstance(v, list):
        return [a_json(x) for x in v]
    if isinstance(v, dict):
        return {k: a_json(x) for k, x in v.items()}
    return v


# ---------------------------------------------------------------- esquema
_esquema_listo = False
_esquema_lock = threading.Lock()


def asegurar_esquema():
    global _esquema_listo
    if _esquema_listo:
        return
    with _esquema_lock:
        if _esquema_listo:
            return
        conn = get_db_connection()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT pg_advisory_xact_lock(7300);")
                # Columnas de productos que este servicio necesita (svc-catalogo crea las mismas).
                cur.execute("""
                    ALTER TABLE productos ADD COLUMN IF NOT EXISTS inventario INT NOT NULL DEFAULT 50;
                    ALTER TABLE productos ADD COLUMN IF NOT EXISTS activo BOOLEAN NOT NULL DEFAULT TRUE;
                    ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS usuario_id INT;
                    ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS nombre_vaso VARCHAR(40);
                    ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS metodo_pago VARCHAR(20) NOT NULL DEFAULT 'normal';
                    ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS puntos_obtenidos NUMERIC(10,2) NOT NULL DEFAULT 0;
                    ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS puntos_usados NUMERIC(10,2) NOT NULL DEFAULT 0;
                    ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS actualizado_en TIMESTAMPTZ NOT NULL DEFAULT NOW();
                    ALTER TABLE pedidos ALTER COLUMN cliente_email DROP NOT NULL;
                    CREATE INDEX IF NOT EXISTS pedidos_usuario_idx ON pedidos (usuario_id);
                    CREATE INDEX IF NOT EXISTS pedidos_estado_idx ON pedidos (estado);
                    -- Pedidos de la version anterior (sin flujo de estados) quedan como entregados.
                    UPDATE pedidos SET estado = 'entregado' WHERE estado IN ('confirmado', 'pendiente');
                """)
                cur.execute("""SELECT data_type FROM information_schema.columns
                               WHERE table_name = 'pedidos' AND column_name = 'creado_en'""")
                if cur.fetchone()[0] == "timestamp without time zone":
                    # Se guardaba en UTC sin zona; se convierte una sola vez.
                    cur.execute("""ALTER TABLE pedidos ALTER COLUMN creado_en TYPE TIMESTAMPTZ
                                   USING creado_en AT TIME ZONE 'UTC'""")
            conn.commit()
            _esquema_listo = True
        finally:
            conn.close()


# ---------------------------------------------------------------- autenticacion
def usuario_actual():
    cab = request.headers.get("Authorization", "")
    if not cab.startswith("Bearer ") or not JWT_SECRET:
        return None
    try:
        return jwt.decode(cab[7:], JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None


def exigir(rol=None):
    t = usuario_actual()
    if not t:
        return None, (jsonify({"error": "Inicia sesión para pedir."}), 401)
    if rol and t.get("rol") != rol:
        return None, (jsonify({"error": "Solo para trabajadores de Café tsic."}), 403)
    return t, None


# ---------------------------------------------------------------- inyeccion de fallas (Demo 3)
# FALLA_5XX_PORCENTAJE (0-100) en el Deployment hace que ese % de peticiones /api/ respondan 500.
# Se enciende y apaga con un commit en el repo GitOps; 0 o ausente = apagado.
# /health y /metrics nunca fallan: el pod sigue Ready y Prometheus sigue midiendo.
class FallaInyectada(RuntimeError):
    pass


def porcentaje_falla(valor):
    try:
        return min(max(float(valor), 0.0), 100.0)
    except (TypeError, ValueError):
        return 0.0


FALLA_5XX_PORCENTAJE = porcentaje_falla(os.environ.get("FALLA_5XX_PORCENTAJE", "0"))
if FALLA_5XX_PORCENTAJE:
    log("WARNING", "inyeccion de fallas ACTIVA", porcentaje=FALLA_5XX_PORCENTAJE)


def inyectar_falla():
    if FALLA_5XX_PORCENTAJE and request.path.startswith("/api/") and random.random() * 100 < FALLA_5XX_PORCENTAJE:
        raise FallaInyectada(f"falla inyectada para la demo (FALLA_5XX_PORCENTAJE={FALLA_5XX_PORCENTAJE:g})")


# ---------------------------------------------------------------- middleware y metricas
@app.before_request
def antes():
    request.start_time = time.time()
    if request.path.startswith("/api/"):
        asegurar_esquema()
    inyectar_falla()


@app.after_request
def record_metrics(response):
    if request.path != "/metrics":
        latency = time.time() - request.start_time
        ruta = request.url_rule.rule if request.url_rule else "404"
        HTTP_REQUESTS.labels(SERVICIO, request.method, ruta, response.status_code).inc()
        HTTP_LATENCY.labels(SERVICIO, ruta).observe(latency)
        logger.info(json.dumps({
            "level": "ERROR" if response.status_code >= 500 else "INFO",
            "service": SERVICIO, "method": request.method, "path": request.path,
            "status": response.status_code, "duration_ms": round(latency * 1000, 2), **traza(),
        }))
    return response


@app.errorhandler(Exception)
def error_no_controlado(e):
    if isinstance(e, HTTPException):
        return e
    telemetria.registrar_excepcion(e)
    log("ERROR", "error no controlado", ruta=request.path, error=repr(e)[:300])
    return jsonify({"error": "Ocurrió un error en el servidor. Intenta de nuevo."}), 500


@app.route("/health")
def health():
    try:
        conn = get_db_connection()
        conn.close()
        return jsonify({"status": "ok", "service": SERVICIO}), 200
    except Exception as e:
        return jsonify({"status": "error", "detail": str(e)}), 500


def actualizar_gauge():
    try:
        conn = get_db_connection()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT estado, COUNT(*) FROM pedidos WHERE estado = ANY(%s) GROUP BY estado", (list(ACTIVOS),))
                conteo = dict(cur.fetchall())
        finally:
            conn.close()
        for e in ACTIVOS:
            PEDIDOS_EN_CURSO.labels(e).set(conteo.get(e, 0))
    except Exception:
        pass


@app.route("/metrics")
def metrics():
    actualizar_gauge()
    if os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        registry = CollectorRegistry()
        multiprocess.MultiProcessCollector(registry)
        return Response(generate_latest(registry), mimetype=CONTENT_TYPE_LATEST)
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)


# ---------------------------------------------------------------- utilidades
def descontar_inventario(cur, producto_id, cantidad):
    """Descuenta inventario solo si alcanza. Devuelve (nombre, precio) o lanza ValueError."""
    cur.execute(
        """UPDATE productos SET inventario = inventario - %s
           WHERE id = %s AND activo AND disponible AND inventario >= %s
           RETURNING nombre, precio""", (cantidad, producto_id, cantidad))
    r = cur.fetchone()
    if r:
        return r["nombre"], r["precio"]
    cur.execute("SELECT nombre, inventario FROM productos WHERE id = %s AND activo", (producto_id,))
    p = cur.fetchone()
    if not p:
        raise ValueError("Uno de los productos ya no está en el menú.")
    if p["inventario"] <= 0:
        raise ValueError(f"Se agotó «{p['nombre']}».")
    raise ValueError(f"Solo quedan {p['inventario']} de «{p['nombre']}».")


def lealtad(ruta, cuerpo):
    return requests.post(f"{LEALTAD_URL}/interno/lealtad/{ruta}", json=cuerpo, timeout=4)


SQL_PEDIDOS = """
    SELECT p.id, p.estado, p.total, p.metodo_pago, p.puntos_obtenidos, p.puntos_usados,
           p.nombre_vaso, p.creado_en, p.actualizado_en,
           COALESCE(json_agg(json_build_object('producto_id', i.producto_id, 'nombre', pr.nombre,
                    'cantidad', i.cantidad, 'precio_unitario', i.precio_unitario) ORDER BY i.id)
                    FILTER (WHERE i.id IS NOT NULL), '[]') AS items
    FROM pedidos p
    LEFT JOIN pedido_items i ON i.pedido_id = p.id
    LEFT JOIN productos pr ON pr.id = i.producto_id
"""


# ---------------------------------------------------------------- endpoints de clientes
@app.route("/api/pedidos", methods=["POST"])
def crear_pedido():
    t, err = exigir()
    if err: return err
    d = request.get_json(silent=True) or {}
    cantidades = {}
    try:
        for it in d.get("items", []):
            pid, c = int(it["producto_id"]), int(it.get("cantidad", 1))
            if not 1 <= c <= 20: raise ValueError
            cantidades[pid] = cantidades.get(pid, 0) + c
    except (KeyError, ValueError, TypeError):
        return jsonify({"error": "Los productos del carrito no son válidos."}), 400
    if not cantidades or len(cantidades) > 30:
        return jsonify({"error": "Tu carrito está vacío."}), 400

    uid = int(t["sub"])
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=CURSOR_DICT) as cur:
            total, detalle = Decimal("0"), []
            try:
                for pid, c in sorted(cantidades.items()):  # orden fijo: evita interbloqueos
                    _, precio = descontar_inventario(cur, pid, c)
                    total += precio * c
                    detalle.append((pid, c, precio))
            except ValueError as e:
                conn.rollback()
                return jsonify({"error": str(e)}), 409
            cur.execute(
                """INSERT INTO pedidos (cliente_email, usuario_id, nombre_vaso, total, estado, metodo_pago)
                   VALUES (%s, %s, %s, %s, 'recibido', 'normal') RETURNING id""",
                (t.get("usuario"), uid, t.get("nombre_vaso"), total))
            pedido_id = cur.fetchone()["id"]
            for pid, c, precio in detalle:
                cur.execute("INSERT INTO pedido_items (pedido_id, producto_id, cantidad, precio_unitario) VALUES (%s,%s,%s,%s)",
                            (pedido_id, pid, c, precio))
        conn.commit()
        PEDIDOS_CREADOS.inc()
        VENTAS.inc(float(total))

        puntos = (total * PORCENTAJE_PUNTOS).quantize(Decimal("0.01"))
        obtenidos = Decimal("0")
        if puntos > 0:
            try:
                r = lealtad("acreditar", {"usuario_id": uid, "pedido_id": pedido_id, "puntos": str(puntos),
                                          "concepto": f"10% del pedido #{pedido_id}"})
                if r.status_code == 201:
                    obtenidos = puntos
                    with conn.cursor() as cur:
                        cur.execute("UPDATE pedidos SET puntos_obtenidos = %s WHERE id = %s", (puntos, pedido_id))
                    conn.commit()
            except Exception as e:
                telemetria.registrar_excepcion(e)
                log("ERROR", "no se pudieron acreditar puntos (svc-lealtad)", pedido_id=pedido_id, detalle=str(e))
        log("INFO", "pedido creado", pedido_id=pedido_id, total=float(total), metodo="normal")
        return jsonify({"pedido_id": pedido_id, "total": float(total), "puntos_obtenidos": float(obtenidos),
                        "estado": "recibido"}), 201
    finally:
        conn.close()


@app.route("/api/pedidos/con-puntos", methods=["POST"])
def comprar_con_puntos():
    t, err = exigir()
    if err: return err
    d = request.get_json(silent=True) or {}
    try:
        pid = int(d["producto_id"])
    except (KeyError, ValueError, TypeError):
        return jsonify({"error": "Producto inválido."}), 400

    uid = int(t["sub"])
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=CURSOR_DICT) as cur:
            try:
                nombre, precio = descontar_inventario(cur, pid, 1)
            except ValueError as e:
                conn.rollback()
                return jsonify({"error": str(e)}), 409
            cur.execute(
                """INSERT INTO pedidos (cliente_email, usuario_id, nombre_vaso, total, estado, metodo_pago, puntos_usados)
                   VALUES (%s, %s, %s, %s, 'recibido', 'puntos', %s) RETURNING id""",
                (t.get("usuario"), uid, t.get("nombre_vaso"), precio, precio))
            pedido_id = cur.fetchone()["id"]
            cur.execute("INSERT INTO pedido_items (pedido_id, producto_id, cantidad, precio_unitario) VALUES (%s,%s,1,%s)",
                        (pedido_id, pid, precio))
            # El canje se hace antes del COMMIT: si no alcanzan los puntos, nada se guarda.
            try:
                r = lealtad("canjear", {"usuario_id": uid, "pedido_id": pedido_id, "puntos": str(precio),
                                        "concepto": f"Canje: {nombre} (pedido #{pedido_id})"})
            except Exception as e:
                conn.rollback()
                telemetria.registrar_excepcion(e)
                log("ERROR", "svc-lealtad no responde", detalle=str(e))
                return jsonify({"error": "El servicio de puntos no responde, intenta de nuevo."}), 503
            if r.status_code != 201:
                conn.rollback()
                return jsonify({"error": r.json().get("error", "No se pudieron canjear los puntos.")}), r.status_code
        try:
            conn.commit()
        except Exception:
            lealtad("acreditar", {"usuario_id": uid, "pedido_id": pedido_id, "puntos": str(precio),
                                  "concepto": f"Reembolso canje pedido #{pedido_id}"})
            raise
        PEDIDOS_CREADOS.inc()
        log("INFO", "pedido creado", pedido_id=pedido_id, total=float(precio), metodo="puntos")
        return jsonify({"pedido_id": pedido_id, "total": float(precio), "puntos_usados": float(precio),
                        "saldo": r.json().get("saldo"), "estado": "recibido"}), 201
    finally:
        conn.close()


@app.route("/api/pedidos/mios", methods=["GET"])
def mis_pedidos():
    t, err = exigir()
    if err: return err
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=CURSOR_DICT) as cur:
            cur.execute(SQL_PEDIDOS + " WHERE p.usuario_id = %s AND p.estado = ANY(%s) GROUP BY p.id ORDER BY p.creado_en",
                        (int(t["sub"]), list(ACTIVOS)))
            activos = cur.fetchall()
            cur.execute(SQL_PEDIDOS + " WHERE p.usuario_id = %s AND p.estado = 'entregado' GROUP BY p.id "
                        "ORDER BY p.creado_en DESC LIMIT 30", (int(t["sub"]),))
            anteriores = cur.fetchall()
        return jsonify(a_json({"activos": activos, "anteriores": anteriores})), 200
    finally:
        conn.close()


# ---------------------------------------------------------------- endpoints de trabajadores
@app.route("/api/pedidos/tablero", methods=["GET"])
def tablero():
    _, err = exigir("trabajador")
    if err: return err
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=CURSOR_DICT) as cur:
            cur.execute(SQL_PEDIDOS + " WHERE p.estado = ANY(%s) GROUP BY p.id ORDER BY p.creado_en", (list(ACTIVOS),))
            pedidos = cur.fetchall()
            cur.execute("""
                SELECT COUNT(*) AS pedidos_hoy,
                       COALESCE(SUM(total) FILTER (WHERE metodo_pago = 'normal'), 0) AS ventas_hoy,
                       COUNT(*) FILTER (WHERE estado = 'entregado') AS entregados_hoy
                FROM pedidos
                WHERE (creado_en AT TIME ZONE 'America/Mexico_City')::date = (NOW() AT TIME ZONE 'America/Mexico_City')::date
            """)
            resumen = cur.fetchone()
        return jsonify(a_json({"pedidos": pedidos, "resumen": resumen})), 200
    finally:
        conn.close()


@app.route("/api/pedidos/<int:pedido_id>/estado", methods=["PATCH"])
def cambiar_estado(pedido_id):
    _, err = exigir("trabajador")
    if err: return err
    nuevo = (request.get_json(silent=True) or {}).get("estado")
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=CURSOR_DICT) as cur:
            cur.execute("SELECT estado FROM pedidos WHERE id = %s FOR UPDATE", (pedido_id,))
            p = cur.fetchone()
            if not p:
                return jsonify({"error": "Pedido no encontrado."}), 404
            if SIGUIENTE.get(p["estado"]) != nuevo:
                return jsonify({"error": f"No se puede pasar de «{p['estado']}» a «{nuevo}»."}), 409
            cur.execute("UPDATE pedidos SET estado = %s, actualizado_en = NOW() WHERE id = %s", (nuevo, pedido_id))
        conn.commit()
        log("INFO", "estado de pedido", pedido_id=pedido_id, de=p["estado"], a=nuevo)
        return jsonify({"id": pedido_id, "estado": nuevo}), 200
    finally:
        conn.close()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
