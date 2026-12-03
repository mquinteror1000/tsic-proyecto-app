"""Reglas del catálogo: validación de productos, permisos de trabajador, salud y métricas."""
import base64
from decimal import Decimal

from conftest import token

PRODUCTO = {"nombre": "Latte", "categoria": "Cafe Caliente", "precio": "55", "inventario": 10,
            "descripcion": "Espresso con leche vaporizada"}


# ---------------------------------------------------------------- validar()
def test_producto_valido(app_mod):
    campos, errores = app_mod.validar(PRODUCTO, parcial=False)
    assert errores == {}
    assert campos["precio"] == Decimal("55.00")
    assert campos["inventario"] == 10


def test_producto_sin_nombre_ni_categoria(app_mod):
    _, errores = app_mod.validar({**PRODUCTO, "nombre": " ", "categoria": ""}, parcial=False)
    assert set(errores) == {"nombre", "categoria"}


def test_precio_fuera_de_rango(app_mod):
    for precio in ("0", "-5", "10000.01", "abc", None):
        _, errores = app_mod.validar({**PRODUCTO, "precio": precio}, parcial=False)
        assert "precio" in errores, precio


def test_inventario_invalido(app_mod):
    for inv in (-1, "diez", 100001):
        _, errores = app_mod.validar({**PRODUCTO, "inventario": inv}, parcial=False)
        assert "inventario" in errores, inv


def test_validacion_parcial_solo_revisa_lo_enviado(app_mod):
    campos, errores = app_mod.validar({"precio": "60.5"}, parcial=True)
    assert errores == {}
    assert campos == {"precio": Decimal("60.50")}


def test_imagen_tipo_no_permitido(app_mod):
    gif = "data:image/gif;base64," + base64.b64encode(b"GIF89a").decode()
    _, errores = app_mod.validar({"imagen": gif}, parcial=True)
    assert "imagen" in errores


def test_imagen_demasiado_grande(app_mod):
    grande = "data:image/png;base64," + base64.b64encode(b"0" * (app_mod.MAX_IMAGEN + 1)).decode()
    _, errores = app_mod.validar({"imagen": grande}, parcial=True)
    assert "imagen" in errores


def test_imagen_png_valida(app_mod):
    png = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n").decode()
    campos, errores = app_mod.validar({"imagen": png}, parcial=True)
    assert errores == {}
    assert campos["imagen_tipo"] == "image/png"


# ---------------------------------------------------------------- permisos
def test_admin_sin_sesion_401(cliente):
    assert cliente.get("/api/catalogo/admin/productos").status_code == 401


def test_admin_con_cliente_403(cliente):
    r = cliente.get("/api/catalogo/admin/productos", headers=token(rol="cliente"))
    assert r.status_code == 403


def test_admin_token_falsificado_401(cliente):
    falso = {"Authorization": "Bearer eyJhbGciOiJIUzI1NiJ9.eyJyb2wiOiJ0cmFiYWphZG9yIn0.firma-falsa"}
    assert cliente.get("/api/catalogo/admin/productos", headers=falso).status_code == 401


def test_crear_producto_invalido_400_sin_tocar_bd(cliente):
    r = cliente.post("/api/catalogo/admin/productos", json={"nombre": ""}, headers=token(rol="trabajador"))
    assert r.status_code == 400
    assert "campos" in r.get_json()


def test_trabajador_lista_productos(cliente, bd):
    bd([{"id": 1, "nombre": "Latte", "categoria": "Cafe", "precio": Decimal("55"), "descripcion": "",
         "inventario": 3, "activo": True, "tiene_imagen": False, "version": 1}])
    r = cliente.get("/api/catalogo/admin/productos", headers=token(rol="trabajador"))
    assert r.status_code == 200


# ---------------------------------------------------------------- salud y métricas
def test_health_ok_con_bd(cliente, bd):
    bd()
    r = cliente.get("/health")
    assert r.status_code == 200 and r.get_json()["status"] == "ok"


def test_health_500_sin_bd(cliente):
    assert cliente.get("/health").status_code == 500


def test_metrics_formato_prometheus(cliente):
    cliente.get("/api/catalogo/admin/productos")  # genera al menos una petición medida
    texto = cliente.get("/metrics").get_data(as_text=True)
    assert "http_requests_total" in texto
    assert "http_request_duration_seconds_bucket" in texto
