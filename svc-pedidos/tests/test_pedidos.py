"""Reglas de pedidos: carrito válido, 10% en puntos, inventario, flujo de estados y permisos."""
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from conftest import token


# ---------------------------------------------------------------- utilidades
def test_a_json_convierte_tipos(app_mod):
    v = app_mod.a_json({"total": Decimal("75.50"), "items": [Decimal("1")],
                        "creado": datetime(2026, 12, 3, 8, 0)})
    assert v["total"] == 75.5 and v["items"] == [1.0]
    assert v["creado"].endswith("+00:00")


def test_flujo_de_estados():
    import app
    assert app.SIGUIENTE == {"recibido": "en_preparacion", "en_preparacion": "listo", "listo": "entregado"}
    assert "entregado" not in app.SIGUIENTE  # un pedido entregado ya no avanza


# ---------------------------------------------------------------- crear pedido
def test_pedido_sin_sesion_401(cliente):
    assert cliente.post("/api/pedidos", json={"items": [{"producto_id": 1}]}).status_code == 401


@pytest.mark.parametrize("cuerpo", [
    {},
    {"items": []},
    {"items": [{"producto_id": 1, "cantidad": 0}]},
    {"items": [{"producto_id": 1, "cantidad": 21}]},
    {"items": [{"cantidad": 1}]},
    {"items": [{"producto_id": "x"}]},
])
def test_carrito_invalido_400(cliente, cuerpo):
    assert cliente.post("/api/pedidos", json=cuerpo, headers=token()).status_code == 400


def test_pedido_otorga_10_por_ciento_en_puntos(cliente, bd, monkeypatch, app_mod):
    """2 × $35 = $70 → 7 puntos (1 punto = $1, 10% de la compra)."""
    conn = bd([{"nombre": "Bagel", "precio": Decimal("35.00")},  # UPDATE inventario ... RETURNING
               {"id": 501}])                                      # INSERT pedido RETURNING id
    enviados = {}

    class Resp:
        status_code = 201

    def lealtad_falsa(ruta, cuerpo):
        enviados[ruta] = cuerpo
        return Resp()

    monkeypatch.setattr(app_mod, "lealtad", lealtad_falsa)
    r = cliente.post("/api/pedidos", json={"items": [{"producto_id": 20, "cantidad": 2}]}, headers=token(sub="7"))
    assert r.status_code == 201
    datos = r.get_json()
    assert datos == {"pedido_id": 501, "total": 70.0, "puntos_obtenidos": 7.0, "estado": "recibido"}
    assert enviados["acreditar"]["usuario_id"] == 7
    assert Decimal(enviados["acreditar"]["puntos"]) == Decimal("7.00")
    assert conn.commits >= 1


def test_pedido_sin_inventario_409(cliente, bd):
    bd([None,                                        # UPDATE no encontró inventario suficiente
        {"nombre": "Latte", "inventario": 1}])       # SELECT inventario actual
    r = cliente.post("/api/pedidos", json={"items": [{"producto_id": 1, "cantidad": 3}]}, headers=token())
    assert r.status_code == 409
    assert "Solo quedan 1" in r.get_json()["error"]


def test_pedido_si_lealtad_falla_igual_se_guarda(cliente, bd, monkeypatch, app_mod):
    bd([{"nombre": "Latte", "precio": Decimal("55.00")}, {"id": 9}])

    def lealtad_caida(ruta, cuerpo):
        raise ConnectionError("svc-lealtad no responde")

    monkeypatch.setattr(app_mod, "lealtad", lealtad_caida)
    r = cliente.post("/api/pedidos", json={"items": [{"producto_id": 1, "cantidad": 1}]}, headers=token())
    assert r.status_code == 201
    assert r.get_json()["puntos_obtenidos"] == 0.0


# ---------------------------------------------------------------- estados (trabajador)
def test_cambiar_estado_requiere_trabajador(cliente):
    r = cliente.patch("/api/pedidos/1/estado", json={"estado": "en_preparacion"}, headers=token(rol="cliente"))
    assert r.status_code == 403


def test_no_se_puede_saltar_estados(cliente, bd):
    bd([{"estado": "recibido"}])
    r = cliente.patch("/api/pedidos/1/estado", json={"estado": "entregado"}, headers=token(rol="trabajador"))
    assert r.status_code == 409


def test_avanza_al_siguiente_estado(cliente, bd):
    conn = bd([{"estado": "en_preparacion"}])
    r = cliente.patch("/api/pedidos/1/estado", json={"estado": "listo"}, headers=token(rol="trabajador"))
    assert r.status_code == 200 and r.get_json()["estado"] == "listo"
    assert conn.commits == 1


def test_tablero_solo_trabajadores(cliente):
    assert cliente.get("/api/pedidos/tablero", headers=token(rol="cliente")).status_code == 403


# ---------------------------------------------------------------- métricas
def test_metrica_de_negocio_expuesta(cliente):
    texto = cliente.get("/metrics").get_data(as_text=True)
    assert "cafetsic_pedidos_creados_total" in texto
    assert "cafetsic_ventas_pesos_total" in texto
