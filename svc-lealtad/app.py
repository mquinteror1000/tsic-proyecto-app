import os
import time
import json
import logging
import psycopg2
from psycopg2.extras import RealDictCursor
from flask import Flask, jsonify, request, Response
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST, CollectorRegistry, multiprocess

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger("svc-lealtad")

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
PUNTOS_ACREDITADOS = Counter(
    "cafetsic_puntos_acreditados_total",
    "Total de puntos de lealtad acreditados",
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
        HTTP_REQUESTS.labels("svc-lealtad", request.method, request.path, response.status_code).inc()
        HTTP_LATENCY.labels("svc-lealtad", request.path).observe(latency)
        logger.info(json.dumps({
            "level": "INFO",
            "service": "svc-lealtad",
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
        return jsonify({"status": "ok", "service": "svc-lealtad"}), 200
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

@app.route("/api/lealtad/puntos/<email>", methods=["GET"])
def consultar_puntos(email):
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT cliente_email, puntos, actualizado_en FROM lealtad_saldos WHERE cliente_email = %s;", (email,))
            saldo = cur.fetchone()
            cur.execute(
                "SELECT id, pedido_id, puntos, concepto, creado_en FROM lealtad_movimientos WHERE cliente_email = %s ORDER BY creado_en DESC LIMIT 20;",
                (email,),
            )
            movimientos = cur.fetchall()
        return jsonify({
            "cliente_email": email,
            "puntos": saldo["puntos"] if saldo else 0,
            "movimientos": movimientos,
        }), 200
    finally:
        conn.close()

@app.route("/api/lealtad/acreditar", methods=["POST"])
def acreditar_puntos():
    data = request.get_json(silent=True) or {}
    email = data.get("cliente_email")
    puntos = int(data.get("puntos", 0))
    pedido_id = data.get("pedido_id")
    concepto = data.get("concepto", "Compra en Cafeteria TSIC")

    if not email or puntos <= 0:
        return jsonify({"error": "cliente_email y puntos (>0) son requeridos"}), 400

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO lealtad_saldos (cliente_email, puntos)
                VALUES (%s, %s)
                ON CONFLICT (cliente_email)
                DO UPDATE SET puntos = lealtad_saldos.puntos + EXCLUDED.puntos, actualizado_en = NOW()
                RETURNING puntos;
                """,
                (email, puntos),
            )
            nuevo_saldo = cur.fetchone()[0]
            cur.execute(
                "INSERT INTO lealtad_movimientos (cliente_email, pedido_id, puntos, concepto) VALUES (%s, %s, %s, %s);",
                (email, pedido_id, puntos, concepto),
            )
        conn.commit()
        PUNTOS_ACREDITADOS.inc(puntos)
        return jsonify({"cliente_email": email, "puntos_acreditados": puntos, "saldo_actual": nuevo_saldo}), 201
    finally:
        conn.close()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
