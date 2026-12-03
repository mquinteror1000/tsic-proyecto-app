"""svc-lealtad: cuentas de usuario (registro / inicio de sesion) y puntos de lealtad.

Reglas de negocio (especificaciones/reglas-de-negocio):
- Para pedir hay que registrarse: nombre, apellido, usuario, contrasena y "nombre en tu vaso".
- Los trabajadores (alicia, miguel, martin) ya existen; su contrasena viene de un Secret.
- Se acredita el 10% de cada compra en puntos; 1 punto = 1 peso.

Seguridad:
- Las contrasenas se guardan con hash (werkzeug scrypt/pbkdf2), nunca en texto plano ni en logs.
- La sesion es un JWT firmado (HS256) con JWT_SECRET (Secret de Kubernetes) y caduca en 8 horas.
- Los endpoints /interno/* no se publican en el Ingress: solo los llama svc-pedidos dentro del cluster.
"""
import os
import re
import random
import time
import json
import logging
import threading
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import jwt
import psycopg2
from psycopg2.extras import RealDictCursor
from flask import Flask, jsonify, request, Response, g
from werkzeug.exceptions import HTTPException

import telemetria
from werkzeug.security import generate_password_hash, check_password_hash
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST, CollectorRegistry, multiprocess

SERVICIO = "svc-lealtad"
logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(SERVICIO)

app = Flask(__name__)
telemetria.iniciar(app, SERVICIO)
CURSOR_DICT = telemetria.cursor_dict()  # RealDictCursor (con trazas si estan activas)
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024

HTTP_REQUESTS = Counter("http_requests_total", "Total de peticiones HTTP", ["service", "method", "endpoint", "status"])
HTTP_LATENCY = Histogram("http_request_duration_seconds", "Latencia de peticiones HTTP en segundos", ["service", "endpoint"])
PUNTOS_ACREDITADOS = Counter("cafetsic_puntos_acreditados_total", "Total de puntos de lealtad acreditados")
PUNTOS_CANJEADOS = Counter("cafetsic_puntos_canjeados_total", "Total de puntos de lealtad canjeados")
USUARIOS_REGISTRADOS = Counter("cafetsic_usuarios_registrados_total", "Usuarios registrados")

JWT_SECRET = os.getenv("JWT_SECRET", "")
JWT_HORAS = 8
TRABAJADORES = [
    ("alicia", "Alicia Aislinn", "González Nava"),
    ("miguel", "Miguel Alberto", "Bazán Silva"),
    ("martin", "Martin", "Quintero Rubio"),
]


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


def a_json(valor):
    if isinstance(valor, Decimal):
        return float(valor)
    if isinstance(valor, datetime):
        if valor.tzinfo is None:
            valor = valor.replace(tzinfo=timezone.utc)
        return valor.isoformat()
    return valor


def fila(d):
    return {k: a_json(v) for k, v in d.items()} if d else d


# ---------------------------------------------------------------- esquema
_esquema_listo = False
_esquema_lock = threading.Lock()


def asegurar_esquema():
    """Crea/actualiza las tablas de este servicio. Idempotente; un advisory lock evita carreras
    entre los workers de gunicorn y las replicas."""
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
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS usuarios (
                      id SERIAL PRIMARY KEY,
                      usuario VARCHAR(40) NOT NULL UNIQUE,
                      nombre VARCHAR(80) NOT NULL,
                      apellido VARCHAR(80) NOT NULL,
                      nombre_vaso VARCHAR(40) NOT NULL,
                      password_hash VARCHAR(255) NOT NULL,
                      rol VARCHAR(20) NOT NULL DEFAULT 'cliente' CHECK (rol IN ('cliente','trabajador')),
                      creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
                    );
                    CREATE TABLE IF NOT EXISTS puntos_saldos (
                      usuario_id INT PRIMARY KEY REFERENCES usuarios(id) ON DELETE CASCADE,
                      puntos NUMERIC(10,2) NOT NULL DEFAULT 0 CHECK (puntos >= 0),
                      actualizado_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
                    );
                    CREATE TABLE IF NOT EXISTS puntos_movimientos (
                      id SERIAL PRIMARY KEY,
                      usuario_id INT NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
                      pedido_id INT,
                      puntos NUMERIC(10,2) NOT NULL,
                      concepto VARCHAR(150) NOT NULL,
                      creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
                    );
                """)
                pw = os.getenv("TRABAJADORES_PASSWORD")
                if pw:
                    for usuario, nombre, apellido in TRABAJADORES:
                        cur.execute(
                            """INSERT INTO usuarios (usuario, nombre, apellido, nombre_vaso, password_hash, rol)
                               VALUES (%s,%s,%s,%s,%s,'trabajador') ON CONFLICT (usuario) DO NOTHING""",
                            (usuario, nombre, apellido, nombre.split()[0], generate_password_hash(pw)),
                        )
                else:
                    log("WARN", "TRABAJADORES_PASSWORD no definido: no se crean cuentas de trabajadores")
            conn.commit()
            _esquema_listo = True
        finally:
            conn.close()


# ---------------------------------------------------------------- autenticacion
def emitir_token(u):
    ahora = datetime.now(timezone.utc)
    return jwt.encode(
        {"sub": str(u["id"]), "usuario": u["usuario"], "nombre_vaso": u["nombre_vaso"], "rol": u["rol"],
         "iat": ahora, "exp": ahora + timedelta(hours=JWT_HORAS)},
        JWT_SECRET, algorithm="HS256",
    )


def usuario_actual():
    cab = request.headers.get("Authorization", "")
    if not cab.startswith("Bearer ") or not JWT_SECRET:
        return None
    try:
        return jwt.decode(cab[7:], JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None


def publico_usuario(u, puntos=0):
    return {"id": u["id"], "usuario": u["usuario"], "nombre": u["nombre"], "apellido": u["apellido"],
            "nombre_vaso": u["nombre_vaso"], "rol": u["rol"], "puntos": float(puntos or 0)}


# Freno basico a la fuerza bruta: 5 intentos fallidos por usuario en 5 minutos (por proceso).
_fallos = {}


def bloqueado(usuario):
    ahora = time.time()
    intentos = [t for t in _fallos.get(usuario, []) if ahora - t < 300]
    _fallos[usuario] = intentos
    return len(intentos) >= 5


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
    if request.path.startswith(("/api/", "/interno/")):
        asegurar_esquema()
    inyectar_falla()


@app.after_request
def record_metrics(response):
    if request.path != "/metrics":
        latency = time.time() - request.start_time
        HTTP_REQUESTS.labels(SERVICIO, request.method, request.url_rule.rule if request.url_rule else "404",
                             response.status_code).inc()
        HTTP_LATENCY.labels(SERVICIO, request.url_rule.rule if request.url_rule else "404").observe(latency)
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


@app.route("/metrics")
def metrics():
    # gunicorn corre varios workers: con PROMETHEUS_MULTIPROC_DIR se suman las metricas de todos.
    if os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        registry = CollectorRegistry()
        multiprocess.MultiProcessCollector(registry)
        return Response(generate_latest(registry), mimetype=CONTENT_TYPE_LATEST)
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)


# ---------------------------------------------------------------- cuentas
USUARIO_RE = re.compile(r"^[a-zA-Z0-9._-]{3,40}$")


@app.route("/api/auth/registro", methods=["POST"])
def registro():
    d = request.get_json(silent=True) or {}
    nombre = str(d.get("nombre", "")).strip()
    apellido = str(d.get("apellido", "")).strip()
    usuario = str(d.get("usuario", "")).strip().lower()
    password = str(d.get("password", ""))
    nombre_vaso = str(d.get("nombre_vaso", "")).strip()

    errores = {}
    if not 1 <= len(nombre) <= 80: errores["nombre"] = "Escribe tu nombre."
    if not 1 <= len(apellido) <= 80: errores["apellido"] = "Escribe tu apellido."
    if not USUARIO_RE.match(usuario): errores["usuario"] = "De 3 a 40 caracteres: letras, números, punto, guion."
    if len(password) < 8 or len(password) > 128 or not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        errores["password"] = "Mínimo 8 caracteres, con letras y números."
    if not 1 <= len(nombre_vaso) <= 40: errores["nombre_vaso"] = "¿Qué nombre escribimos en tu vaso?"
    if errores:
        return jsonify({"error": "Revisa los datos del formulario.", "campos": errores}), 400

    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=CURSOR_DICT) as cur:
            cur.execute(
                """INSERT INTO usuarios (usuario, nombre, apellido, nombre_vaso, password_hash)
                   VALUES (%s,%s,%s,%s,%s) ON CONFLICT (usuario) DO NOTHING
                   RETURNING id, usuario, nombre, apellido, nombre_vaso, rol""",
                (usuario, nombre, apellido, nombre_vaso, generate_password_hash(password)),
            )
            u = cur.fetchone()
            if not u:
                return jsonify({"error": "Ese nombre de usuario ya está ocupado.",
                                "campos": {"usuario": "Ya está ocupado, prueba otro."}}), 409
            cur.execute("INSERT INTO puntos_saldos (usuario_id) VALUES (%s) ON CONFLICT DO NOTHING", (u["id"],))
        conn.commit()
        USUARIOS_REGISTRADOS.inc()
        log("INFO", "usuario registrado", usuario_id=u["id"])
        return jsonify({"token": emitir_token(u), "usuario": publico_usuario(u)}), 201
    finally:
        conn.close()


@app.route("/api/auth/login", methods=["POST"])
def login():
    d = request.get_json(silent=True) or {}
    usuario = str(d.get("usuario", "")).strip().lower()
    password = str(d.get("password", ""))
    if not usuario or not password:
        return jsonify({"error": "Escribe tu usuario y contraseña."}), 400
    if bloqueado(usuario):
        return jsonify({"error": "Demasiados intentos. Espera unos minutos."}), 429

    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=CURSOR_DICT) as cur:
            cur.execute(
                """SELECT u.*, COALESCE(s.puntos,0) AS puntos FROM usuarios u
                   LEFT JOIN puntos_saldos s ON s.usuario_id = u.id WHERE u.usuario = %s""", (usuario,))
            u = cur.fetchone()
    finally:
        conn.close()
    # Mismo mensaje si el usuario no existe o la contrasena es incorrecta (no revelar cuentas).
    if not u or not check_password_hash(u["password_hash"], password):
        _fallos.setdefault(usuario, []).append(time.time())
        return jsonify({"error": "Usuario o contraseña incorrectos."}), 401
    _fallos.pop(usuario, None)
    return jsonify({"token": emitir_token(u), "usuario": publico_usuario(u, u["puntos"])}), 200


@app.route("/api/auth/yo", methods=["GET"])
def yo():
    t = usuario_actual()
    if not t:
        return jsonify({"error": "Inicia sesión."}), 401
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=CURSOR_DICT) as cur:
            cur.execute(
                """SELECT u.*, COALESCE(s.puntos,0) AS puntos FROM usuarios u
                   LEFT JOIN puntos_saldos s ON s.usuario_id = u.id WHERE u.id = %s""", (int(t["sub"]),))
            u = cur.fetchone()
    finally:
        conn.close()
    if not u:
        return jsonify({"error": "La cuenta ya no existe."}), 401
    return jsonify(publico_usuario(u, u["puntos"])), 200


# ---------------------------------------------------------------- puntos
@app.route("/api/lealtad/mis-puntos", methods=["GET"])
def mis_puntos():
    t = usuario_actual()
    if not t:
        return jsonify({"error": "Inicia sesión."}), 401
    uid = int(t["sub"])
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=CURSOR_DICT) as cur:
            cur.execute("SELECT puntos FROM puntos_saldos WHERE usuario_id = %s", (uid,))
            s = cur.fetchone()
            cur.execute("""SELECT id, pedido_id, puntos, concepto, creado_en FROM puntos_movimientos
                           WHERE usuario_id = %s ORDER BY creado_en DESC LIMIT 30""", (uid,))
            movs = [fila(m) for m in cur.fetchall()]
        return jsonify({"puntos": float(s["puntos"]) if s else 0.0, "movimientos": movs}), 200
    finally:
        conn.close()


def _mover_puntos(usuario_id, pedido_id, puntos, concepto):
    """puntos > 0 acredita, puntos < 0 canjea. Devuelve el saldo nuevo o None si no alcanza."""
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO puntos_saldos (usuario_id) VALUES (%s) ON CONFLICT DO NOTHING", (usuario_id,))
            cur.execute(
                """UPDATE puntos_saldos SET puntos = puntos + %s, actualizado_en = NOW()
                   WHERE usuario_id = %s AND puntos + %s >= 0 RETURNING puntos""",
                (puntos, usuario_id, puntos))
            r = cur.fetchone()
            if not r:
                conn.rollback()
                return None
            cur.execute("INSERT INTO puntos_movimientos (usuario_id, pedido_id, puntos, concepto) VALUES (%s,%s,%s,%s)",
                        (usuario_id, pedido_id, puntos, concepto))
        conn.commit()
        return float(r[0])
    finally:
        conn.close()


@app.route("/interno/lealtad/acreditar", methods=["POST"])
def acreditar():
    d = request.get_json(silent=True) or {}
    try:
        uid, puntos = int(d["usuario_id"]), Decimal(str(d["puntos"])).quantize(Decimal("0.01"))
    except Exception:
        return jsonify({"error": "usuario_id y puntos son requeridos"}), 400
    if puntos <= 0:
        return jsonify({"error": "puntos debe ser > 0"}), 400
    saldo = _mover_puntos(uid, d.get("pedido_id"), puntos, d.get("concepto", "Compra en Café tsic"))
    PUNTOS_ACREDITADOS.inc(float(puntos))
    return jsonify({"puntos_acreditados": float(puntos), "saldo": saldo}), 201


@app.route("/interno/lealtad/canjear", methods=["POST"])
def canjear():
    d = request.get_json(silent=True) or {}
    try:
        uid, puntos = int(d["usuario_id"]), Decimal(str(d["puntos"])).quantize(Decimal("0.01"))
    except Exception:
        return jsonify({"error": "usuario_id y puntos son requeridos"}), 400
    if puntos <= 0:
        return jsonify({"error": "puntos debe ser > 0"}), 400
    saldo = _mover_puntos(uid, d.get("pedido_id"), -puntos, d.get("concepto", "Canje de puntos"))
    if saldo is None:
        return jsonify({"error": "No tienes puntos suficientes."}), 409
    PUNTOS_CANJEADOS.inc(float(puntos))
    return jsonify({"puntos_canjeados": float(puntos), "saldo": saldo}), 201


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
