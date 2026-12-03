"""Inyeccion de fallas de la Demo 3: FALLA_5XX_PORCENTAJE apagada no cambia nada; al 100% toda
peticion /api/ responde 500 (con log ERROR y metrica), pero /health y /metrics siguen sanos."""
import pytest


@pytest.mark.parametrize("valor,esperado", [("0", 0.0), ("50", 50.0), ("150", 100.0), ("-3", 0.0),
                                            ("abc", 0.0), (None, 0.0), ("12.5", 12.5)])
def test_porcentaje_falla_se_acota(app_mod, valor, esperado):
    assert app_mod.porcentaje_falla(valor) == esperado


def test_apagada_por_defecto(app_mod):
    assert app_mod.FALLA_5XX_PORCENTAJE == 0.0


def test_sin_falla_la_api_responde_normal(cliente):
    assert cliente.get("/api/ruta-que-no-existe").status_code == 404


def test_falla_al_100_por_ciento_da_500(cliente, app_mod, monkeypatch, caplog):
    monkeypatch.setattr(app_mod, "FALLA_5XX_PORCENTAJE", 100.0)
    r = cliente.get("/api/ruta-que-no-existe")
    assert r.status_code == 500
    assert "error" in r.get_json()
    assert any('"level": "ERROR"' in m and "falla inyectada" in m for m in caplog.messages)


def test_falla_no_toca_health_ni_metrics(cliente, app_mod, monkeypatch, bd):
    monkeypatch.setattr(app_mod, "FALLA_5XX_PORCENTAJE", 100.0)
    bd()
    assert cliente.get("/health").status_code == 200
    cliente.get("/api/ruta-que-no-existe")
    texto = cliente.get("/metrics").get_data(as_text=True)
    assert 'status="500"' in texto
