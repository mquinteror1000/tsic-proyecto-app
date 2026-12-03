import os
import time
import json
import logging
import requests
import psycopg2
from psycopg2.extras import RealDictCursor
from flask import Flask, jsonify, request, Response
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST, CollectorRegistry, multiprocess

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger("svc-pedidos")

app = Flask(__name__)

HTTP_REQUESTS = Counter(
    "http_requests_total",
    "Total de peticiones HTTP",
    ["service", "method", "endpoint", "status"],
)
HTTP_LATENCY = Histogram(
    "http_request_duration_seconds",
    "Latencia de peticiones HTTP en segundos",
    ["service", "endpoint"],
)
PEDIDOS_CREADOS = Counter(
    "cafetsic_pedidos_creados_total",
    "Total de pedidos confirmados en Cafeteria TSIC",
)

LEALTAD_URL = os.getenv("LEALTAD_URL", "http://svc-lealtad-svc:5000")

def get_db_connection():
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "postgres-svc"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("POSTGRES_DB", "cafetsic"),
        user=os.getenv("POSTGRES_USER", "cafetsic_user"),
        password=os.getenv("POSTGRES_PASSWORD", ""),
    )

@app.before_request
def start_timer():
    request.start_time = time.time()

@app.after_request
def record_metrics(response):
    if request.path != "/metrics":
        latency = time.time() - request.start_time
        HTTP_REQUESTS.labels("svc-pedidos", request.method, request.path, response.status_code).inc()
        HTTP_LATENCY.labels("svc-pedidos", request.path).observe(latency)
        logger.info(json.dumps({
            "level": "INFO",
            "service": "svc-pedidos",
            "method": request.method,
            "path": request.path,
            "status": response.status_code,
            "duration_ms": round(latency * 1000, 2),
        }))
    return response

@app.route("/health")
def health():
    try:
        conn = get_db_connection()
        conn.close()
        return jsonify({"status": "ok", "service": "svc-pedidos"}), 200
    except Exception as e:
        return jsonify({"status": "error", "detail": str(e)}), 500

@app.route("/metrics")
def metrics():
    # gunicorn corre varios workers: con PROMETHEUS_MULTIPROC_DIR cada worker escribe sus
    # metricas en archivos compartidos y aqui se suman. Sin esto, cada scrape leia los
    # contadores de un solo worker y rate()/increase() daban valores erraticos.
    if os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        registry = CollectorRegistry()
        multiprocess.MultiProcessCollector(registry)
        return Response(generate_latest(registry), mimetype=CONTENT_TYPE_LATEST)
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)

@app.route("/api/pedidos", methods=["GET"])
def listar_pedidos():
    email = request.args.get("cliente_email")
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            if email:
                cur.execute(
                    "SELECT id, cliente_email, total::float, estado, creado_en FROM pedidos WHERE cliente_email = %s ORDER BY creado_en DESC LIMIT 20;",
                    (email,),
                )
            else:
                cur.execute(
                    "SELECT id, cliente_email, total::float, estado, creado_en FROM pedidos ORDER BY creado_en DESC LIMIT 20;"
                )
            rows = cur.fetchall()
        return jsonify(rows), 200
    finally:
        conn.close()

@app.route("/api/pedidos", methods=["POST"])
def crear_pedido():
    data = request.get_json(silent=True) or {}
    email = data.get("cliente_email")
    items = data.get("items", [])

    if not email or not items:
        return jsonify({"error": "cliente_email e items son requeridos"}), 400

    conn = get_db_connection()
    try:
        total = 0.0
        detalles = []
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            for item in items:
                prod_id = item.get("producto_id")
                cantidad = int(item.get("cantidad", 1))
                cur.execute("SELECT id, precio::float FROM productos WHERE id = %s AND disponible = TRUE;", (prod_id,))
                prod = cur.fetchone()
                if not prod:
                    return jsonify({"error": f"Producto {prod_id} no disponible"}), 400
                total += prod["precio"] * cantidad
                detalles.append((prod_id, cantidad, prod["precio"]))

            cur.execute(
                "INSERT INTO pedidos (cliente_email, total, estado) VALUES (%s, %s, 'confirmado') RETURNING id;",
                (email, total),
            )
            pedido_id = cur.fetchone()["id"]

            for prod_id, cantidad, precio_unit in detalles:
                cur.execute(
                    "INSERT INTO pedido_items (pedido_id, producto_id, cantidad, precio_unitario) VALUES (%s, %s, %s, %s);",
                    (pedido_id, prod_id, cantidad, precio_unit),
                )
        conn.commit()
        PEDIDOS_CREADOS.inc()

        puntos = max(1, int(total // 10))
        lealtad_ok = False
        try:
            r = requests.post(
                f"{LEALTAD_URL}/api/lealtad/acreditar",
                json={
                    "cliente_email": email,
                    "pedido_id": pedido_id,
                    "puntos": puntos,
                    "concepto": f"Pedido #{pedido_id}",
                },
                timeout=3,
            )
            lealtad_ok = r.status_code == 201
        except Exception as e:
            logger.warning(json.dumps({"level": "WARN", "service": "svc-pedidos", "msg": f"No se pudo acreditar lealtad: {e}"}))

        return jsonify({
            "pedido_id": pedido_id,
            "cliente_email": email,
            "total": round(total, 2),
            "puntos_otorgados": puntos if lealtad_ok else 0,
            "estado": "confirmado",
        }), 201
    finally:
        conn.close()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
