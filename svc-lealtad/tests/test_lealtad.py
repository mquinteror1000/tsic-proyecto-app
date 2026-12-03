"""Reglas de cuentas y puntos: registro, sesiones JWT, freno a fuerza bruta, acreditar y canjear."""
from datetime import datetime, timedelta, timezone

import jwt
import pytest

from conftest import token

REGISTRO = {"nombre": "Ana", "apellido": "López", "usuario": "ana.lopez",
            "password": "cafe2026tsic", "nombre_vaso": "Anita"}


@pytest.fixture(autouse=True)
def sin_fallos_previos(app_mod):
    app_mod._fallos.clear()


# ---------------------------------------------------------------- registro
@pytest.mark.parametrize("cambio,campo", [
    ({"password": "corta1"}, "password"),           # menos de 8
    ({"password": "solamenteletras"}, "password"),  # sin números
    ({"password": "1234567890"}, "password"),       # sin letras
    ({"usuario": "a"}, "usuario"),
    ({"usuario": "con espacios"}, "usuario"),
    ({"nombre": ""}, "nombre"),
    ({"nombre_vaso": ""}, "nombre_vaso"),
])
def test_registro_valida_campos(cliente, cambio, campo):
    r = cliente.post("/api/auth/registro", json={**REGISTRO, **cambio})
    assert r.status_code == 400
    assert campo in r.get_json()["campos"]


def test_registro_usuario_ocupado_409(cliente, bd):
    bd([None])  # INSERT ... ON CONFLICT DO NOTHING no devolvió fila
    assert cliente.post("/api/auth/registro", json=REGISTRO).status_code == 409


def test_registro_exitoso_devuelve_token_de_cliente(cliente, bd, app_mod):
    bd([{"id": 12, "usuario": "ana.lopez", "nombre": "Ana", "apellido": "López",
         "nombre_vaso": "Anita", "rol": "cliente"}])
    r = cliente.post("/api/auth/registro", json={**REGISTRO, "usuario": "Ana.Lopez"})
    assert r.status_code == 201
    datos = r.get_json()
    assert datos["usuario"]["rol"] == "cliente"
    pago = jwt.decode(datos["token"], app_mod.JWT_SECRET, algorithms=["HS256"])
    assert pago["sub"] == "12" and pago["rol"] == "cliente"


# ---------------------------------------------------------------- sesiones
def test_token_dura_8_horas(app_mod):
    t = app_mod.emitir_token({"id": 1, "usuario": "ana", "nombre_vaso": "A", "rol": "cliente"})
    p = jwt.decode(t, app_mod.JWT_SECRET, algorithms=["HS256"])
    assert p["exp"] - p["iat"] == 8 * 3600


def test_token_vencido_no_sirve(cliente):
    vencido = datetime.now(timezone.utc) - timedelta(hours=1)
    r = cliente.get("/api/auth/yo", headers=token(exp=vencido))
    assert r.status_code == 401


def test_login_campos_vacios_400(cliente):
    assert cliente.post("/api/auth/login", json={"usuario": "", "password": ""}).status_code == 400


def test_login_incorrecto_mensaje_generico(cliente, bd):
    bd([None])  # el usuario no existe
    r = cliente.post("/api/auth/login", json={"usuario": "nadie", "password": "x1234567"})
    assert r.status_code == 401
    assert r.get_json()["error"] == "Usuario o contraseña incorrectos."


def test_freno_a_fuerza_bruta_tras_5_intentos(cliente, bd):
    for _ in range(5):
        bd([None])
        assert cliente.post("/api/auth/login", json={"usuario": "ana", "password": "malamala1"}).status_code == 401
    r = cliente.post("/api/auth/login", json={"usuario": "ana", "password": "malamala1"})
    assert r.status_code == 429


# ---------------------------------------------------------------- puntos (endpoints internos)
@pytest.mark.parametrize("cuerpo", [{}, {"usuario_id": 1}, {"usuario_id": 1, "puntos": "0"},
                                    {"usuario_id": 1, "puntos": "-3"}, {"usuario_id": "x", "puntos": "5"}])
def test_acreditar_datos_invalidos_400(cliente, cuerpo):
    assert cliente.post("/interno/lealtad/acreditar", json=cuerpo).status_code == 400


def test_acreditar_puntos(cliente, monkeypatch, app_mod):
    monkeypatch.setattr(app_mod, "_mover_puntos", lambda uid, pid, pts, c: 17.5)
    r = cliente.post("/interno/lealtad/acreditar", json={"usuario_id": 3, "puntos": "7.5", "pedido_id": 9})
    assert r.status_code == 201
    assert r.get_json() == {"puntos_acreditados": 7.5, "saldo": 17.5}


def test_canjear_sin_saldo_suficiente_409(cliente, monkeypatch, app_mod):
    monkeypatch.setattr(app_mod, "_mover_puntos", lambda uid, pid, pts, c: None)
    r = cliente.post("/interno/lealtad/canjear", json={"usuario_id": 3, "puntos": "100"})
    assert r.status_code == 409


def test_canjear_descuenta_puntos(cliente, monkeypatch, app_mod):
    movido = {}

    def mover(uid, pid, pts, concepto):
        movido["puntos"] = pts
        return 5.0

    monkeypatch.setattr(app_mod, "_mover_puntos", mover)
    r = cliente.post("/interno/lealtad/canjear", json={"usuario_id": 3, "puntos": "10"})
    assert r.status_code == 201
    assert movido["puntos"] < 0  # canjear resta del saldo
