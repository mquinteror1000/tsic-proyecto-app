"""Pruebas unitarias sin Postgres ni Tempo: se importan la app y sus reglas de negocio con una
conexion de BD falsa. Corren en el pipeline de Tekton antes de construir la imagen."""
import os
import sys
from pathlib import Path

import pytest

# Entorno controlado ANTES de importar la app
os.environ["JWT_SECRET"] = "secreto-solo-para-pruebas-0123456789abcdef"
os.environ.pop("PROMETHEUS_MULTIPROC_DIR", None)       # metricas en memoria
os.environ.pop("OTEL_EXPORTER_OTLP_ENDPOINT", None)    # sin trazas
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app as servicio  # noqa: E402


class CursorFalso:
    """Cursor que devuelve, en orden, las filas programadas para fetchone()."""

    def __init__(self, filas):
        self.filas = list(filas)
        self.consultas = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        self.consultas.append((" ".join(sql.split()), params))

    def fetchone(self):
        return self.filas.pop(0) if self.filas else None

    def fetchall(self):
        filas, self.filas = self.filas, []
        return filas


class ConexionFalsa:
    def __init__(self, filas=()):
        self.cursor_falso = CursorFalso(filas)
        self.commits = 0

    def cursor(self, cursor_factory=None):
        return self.cursor_falso

    def commit(self):
        self.commits += 1

    def rollback(self):
        pass

    def close(self):
        pass


@pytest.fixture
def app_mod(monkeypatch):
    """El modulo de la app con el esquema ya 'listo' y sin BD real (falla si alguien la usa)."""
    monkeypatch.setattr(servicio, "asegurar_esquema", lambda: None)

    def sin_bd():
        raise RuntimeError("la prueba intento usar la BD real")

    monkeypatch.setattr(servicio, "get_db_connection", sin_bd)
    return servicio


@pytest.fixture
def cliente(app_mod):
    app_mod.app.config["TESTING"] = True
    return app_mod.app.test_client()


@pytest.fixture
def bd(monkeypatch, app_mod):
    """Instala una conexion falsa; uso: conn = bd([fila1, fila2, ...])."""
    def instalar(filas=()):
        conn = ConexionFalsa(filas)
        monkeypatch.setattr(app_mod, "get_db_connection", lambda: conn)
        return conn
    return instalar


def token(rol="cliente", sub="7", usuario="ana", **extra):
    import jwt
    from datetime import datetime, timedelta, timezone
    ahora = datetime.now(timezone.utc)
    datos = {"sub": sub, "usuario": usuario, "nombre_vaso": "Anita", "rol": rol,
             "iat": ahora, "exp": ahora + timedelta(hours=1), **extra}
    return {"Authorization": "Bearer " + jwt.encode(datos, os.environ["JWT_SECRET"], algorithm="HS256")}
