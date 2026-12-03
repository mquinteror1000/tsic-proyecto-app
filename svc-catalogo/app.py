"""svc-catalogo: menu de Café tsic.

- Publico: cualquiera ve el menu; solo aparecen productos activos con inventario > 0.
- Trabajadores (JWT con rol=trabajador): ven todo, agregan, modifican (imagen, titulo,
  descripcion, precio, inventario, categoria) y eliminan productos.
- Las imagenes se guardan en la BD (bytea) y se sirven con cache del navegador.
"""
import os
import re
import random
import time
import json
import base64
import logging
import threading
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

import jwt
import psycopg2
from psycopg2.extras import RealDictCursor
from flask import Flask, jsonify, request, Response
from werkzeug.exceptions import HTTPException

import telemetria
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST, CollectorRegistry, multiprocess

SERVICIO = "svc-catalogo"
logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(SERVICIO)

app = Flask(__name__)
telemetria.iniciar(app, SERVICIO)
CURSOR_DICT = telemetria.cursor_dict()  # RealDictCursor (con trazas si estan activas)
app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024

HTTP_REQUESTS = Counter("http_requests_total", "Total de peticiones HTTP", ["service", "method", "endpoint", "status"])
HTTP_LATENCY = Histogram("http_request_duration_seconds", "Latencia de peticiones HTTP en segundos", ["service", "endpoint"])

JWT_SECRET = os.getenv("JWT_SECRET", "")
MAX_IMAGEN = 1536 * 1024
TIPOS_IMAGEN = {"image/jpeg", "image/png", "image/webp"}

# Descripciones para los 20 productos iniciales (se llenan una sola vez si estan vacias).
DESCRIPCIONES = {
    "Espresso Sencillo": "Un shot intenso de café de altura, cuerpo denso y crema dorada.",
    "Espresso Doble": "Doble carga de espresso para las mañanas de examen.",
    "Americano Chico": "Espresso alargado con agua caliente. Ligero y aromático.",
    "Americano Grande": "Nuestro americano en tamaño para toda la clase.",
    "Capuchino Clasico": "Espresso, leche vaporizada y una capa generosa de espuma.",
    "Latte Vainilla": "Latte suave con jarabe de vainilla natural.",
    "Latte Caramelo": "Latte cremoso con caramelo casero.",
    "Moka Oscuro": "Espresso con chocolate amargo y leche vaporizada.",
    "Flat White": "Doble ristretto con microespuma sedosa.",
    "Chocolate Caliente UNAM": "Chocolate de mesa batido con leche, receta de la casa.",
    "Te Chai Latte": "Té negro especiado con canela, cardamomo y leche.",
    "Matcha Latte": "Té verde matcha ceremonial con leche espumada.",
    "Cold Brew": "Café infusionado en frío 18 horas. Suave y refrescante.",
    "Frappe Moka": "Café, chocolate y hielo frappé con crema batida.",
    "Frappe Caramelo": "Frappé de café con caramelo y crema batida.",
    "Tisana Frutos Rojos": "Infusión fría de frutos rojos, sin cafeína.",
    "Croissant de Mantequilla": "Hojaldre francés horneado cada mañana.",
    "Panque de Platano": "Panqué húmedo de plátano con nuez.",
    "Galleta Chispas de Chocolate": "Galleta horneada con chispas de chocolate semiamargo.",
    "Bagel de Jamon y Queso": "Bagel tostado con jamón de pierna y queso manchego.",
}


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
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS productos (
                      id SERIAL PRIMARY KEY,
                      nombre VARCHAR(100) NOT NULL,
                      categoria VARCHAR(50) NOT NULL,
                      precio NUMERIC(10,2) NOT NULL,
                      disponible BOOLEAN NOT NULL DEFAULT TRUE
                    );
                    ALTER TABLE productos ADD COLUMN IF NOT EXISTS descripcion TEXT NOT NULL DEFAULT '';
                    ALTER TABLE productos ADD COLUMN IF NOT EXISTS inventario INT NOT NULL DEFAULT 50;
                    ALTER TABLE productos ADD COLUMN IF NOT EXISTS activo BOOLEAN NOT NULL DEFAULT TRUE;
                    ALTER TABLE productos ADD COLUMN IF NOT EXISTS imagen BYTEA;
                    ALTER TABLE productos ADD COLUMN IF NOT EXISTS imagen_tipo VARCHAR(30);
                    ALTER TABLE productos ADD COLUMN IF NOT EXISTS actualizado_en TIMESTAMPTZ NOT NULL DEFAULT NOW();
                """)
                for nombre, desc in DESCRIPCIONES.items():
                    cur.execute("UPDATE productos SET descripcion = %s WHERE nombre = %s AND descripcion = ''",
                                (desc, nombre))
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


def exigir_trabajador():
    t = usuario_actual()
    if not t:
        return jsonify({"error": "Inicia sesión."}), 401
    if t.get("rol") != "trabajador":
        return jsonify({"error": "Solo para trabajadores de Café tsic."}), 403
    return None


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


@app.route("/metrics")
def metrics():
    if os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        registry = CollectorRegistry()
        multiprocess.MultiProcessCollector(registry)
        return Response(generate_latest(registry), mimetype=CONTENT_TYPE_LATEST)
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)


# ---------------------------------------------------------------- productos
COLUMNAS = """id, nombre, categoria, precio, descripcion, inventario,
              (imagen IS NOT NULL) AS tiene_imagen,
              EXTRACT(EPOCH FROM actualizado_en)::bigint AS version"""


def a_dict(r):
    d = dict(r)
    d["precio"] = float(d["precio"])
    return d


@app.route("/api/catalogo/productos", methods=["GET"])
def listar_productos():
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=CURSOR_DICT) as cur:
            cur.execute(f"""SELECT {COLUMNAS} FROM productos
                            WHERE activo AND disponible AND inventario > 0 ORDER BY categoria, nombre""")
            return jsonify([a_dict(r) for r in cur.fetchall()]), 200
    finally:
        conn.close()


@app.route("/api/catalogo/productos/<int:pid>/imagen", methods=["GET"])
def imagen_producto(pid):
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT imagen, imagen_tipo FROM productos WHERE id = %s", (pid,))
            r = cur.fetchone()
    finally:
        conn.close()
    if not r or r[0] is None:
        return jsonify({"error": "Sin imagen"}), 404
    resp = Response(bytes(r[0]), mimetype=r[1] or "image/jpeg")
    # La URL lleva ?v=<version>, asi que se puede cachear mucho tiempo.
    resp.headers["Cache-Control"] = "public, max-age=604800, immutable"
    return resp


@app.route("/api/catalogo/admin/productos", methods=["GET"])
def admin_listar():
    if (e := exigir_trabajador()): return e
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=CURSOR_DICT) as cur:
            cur.execute(f"SELECT {COLUMNAS} FROM productos WHERE activo ORDER BY categoria, nombre")
            return jsonify([a_dict(r) for r in cur.fetchall()]), 200
    finally:
        conn.close()


def validar(d, parcial):
    """Devuelve (campos_sql, errores). Con parcial=True solo valida lo que viene."""
    campos, errores = {}, {}

    def hay(k):
        return k in d or not parcial

    if hay("nombre"):
        v = str(d.get("nombre", "")).strip()
        if not 1 <= len(v) <= 100: errores["nombre"] = "El título es obligatorio (máx. 100)."
        else: campos["nombre"] = v
    if hay("categoria"):
        v = str(d.get("categoria", "")).strip()
        if not 1 <= len(v) <= 50: errores["categoria"] = "La categoría es obligatoria."
        else: campos["categoria"] = v
    if hay("descripcion"):
        v = str(d.get("descripcion", "") or "").strip()
        if len(v) > 500: errores["descripcion"] = "Máximo 500 caracteres."
        else: campos["descripcion"] = v
    if hay("precio"):
        try:
            v = Decimal(str(d.get("precio"))).quantize(Decimal("0.01"))
            if v <= 0 or v > 10000: raise InvalidOperation
            campos["precio"] = v
        except (InvalidOperation, ValueError, TypeError):
            errores["precio"] = "Precio inválido."
    if hay("inventario"):
        try:
            v = int(d.get("inventario"))
            if v < 0 or v > 100000: raise ValueError
            campos["inventario"] = v
        except (ValueError, TypeError):
            errores["inventario"] = "Inventario inválido (entero ≥ 0)."
    if "imagen" in d:
        img = d.get("imagen")
        if img is None:
            campos["imagen"], campos["imagen_tipo"] = None, None
        else:
            m = re.match(r"^data:(image/[a-z]+);base64,(.+)$", str(img), re.S)
            if not m or m.group(1) not in TIPOS_IMAGEN:
                errores["imagen"] = "La imagen debe ser JPG, PNG o WEBP."
            else:
                datos = base64.b64decode(m.group(2), validate=False)
                if len(datos) > MAX_IMAGEN: errores["imagen"] = "La imagen pesa demasiado (máx. 1.5 MB)."
                else: campos["imagen"], campos["imagen_tipo"] = psycopg2.Binary(datos), m.group(1)
    return campos, errores


@app.route("/api/catalogo/admin/productos", methods=["POST"])
def admin_crear():
    if (e := exigir_trabajador()): return e
    campos, errores = validar(request.get_json(silent=True) or {}, parcial=False)
    if errores:
        return jsonify({"error": "Revisa los datos del producto.", "campos": errores}), 400
    cols = list(campos)
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=CURSOR_DICT) as cur:
            cur.execute(f"INSERT INTO productos ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) "
                        f"RETURNING {COLUMNAS}", [campos[c] for c in cols])
            r = cur.fetchone()
        conn.commit()
        log("INFO", "producto creado", producto_id=r["id"])
        return jsonify(a_dict(r)), 201
    finally:
        conn.close()


@app.route("/api/catalogo/admin/productos/<int:pid>", methods=["PUT", "PATCH"])
def admin_modificar(pid):
    if (e := exigir_trabajador()): return e
    campos, errores = validar(request.get_json(silent=True) or {}, parcial=True)
    if errores:
        return jsonify({"error": "Revisa los datos del producto.", "campos": errores}), 400
    if not campos:
        return jsonify({"error": "Nada que modificar."}), 400
    sets = ", ".join(f"{c} = %s" for c in campos) + ", actualizado_en = NOW()"
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=CURSOR_DICT) as cur:
            cur.execute(f"UPDATE productos SET {sets} WHERE id = %s AND activo RETURNING {COLUMNAS}",
                        [*campos.values(), pid])
            r = cur.fetchone()
        conn.commit()
        if not r:
            return jsonify({"error": "Producto no encontrado."}), 404
        log("INFO", "producto modificado", producto_id=pid, campos=[c for c in campos if c != "imagen_tipo"])
        return jsonify(a_dict(r)), 200
    finally:
        conn.close()


@app.route("/api/catalogo/admin/productos/<int:pid>", methods=["DELETE"])
def admin_eliminar(pid):
    if (e := exigir_trabajador()): return e
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            # Borrado logico: los pedidos anteriores siguen apuntando al producto.
            cur.execute("UPDATE productos SET activo = FALSE, actualizado_en = NOW() WHERE id = %s AND activo", (pid,))
            n = cur.rowcount
        conn.commit()
        if not n:
            return jsonify({"error": "Producto no encontrado."}), 404
        log("INFO", "producto eliminado", producto_id=pid)
        return "", 204
    finally:
        conn.close()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
