import os
import time
import json
import logging
import psycopg2
from psycopg2.extras import RealDictCursor
from flask import Flask, jsonify, request, Response
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST, CollectorRegistry, multiprocess

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger("svc-catalogo")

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
        HTTP_REQUESTS.labels("svc-catalogo", request.method, request.path, response.status_code).inc()
        HTTP_LATENCY.labels("svc-catalogo", request.path).observe(latency)
        logger.info(json.dumps({
            "level": "INFO",
            "service": "svc-catalogo",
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
        return jsonify({"status": "ok", "service": "svc-catalogo"}), 200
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

@app.route("/api/catalogo/productos", methods=["GET"])
def listar_productos():
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT id, nombre, categoria, precio::float, disponible FROM productos ORDER BY id;")
            rows = cur.fetchall()
        return jsonify(rows), 200
    finally:
        conn.close()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
