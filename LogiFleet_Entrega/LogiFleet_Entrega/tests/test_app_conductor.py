"""App de conductores: funciones nuevas y construcción de sus páginas (NiceGUI simulado)."""
import asyncio
import importlib
import sys
import time
import types
from pathlib import Path

import pytest

from test_paginas import nicegui_falso

CARPETA = Path(__file__).resolve().parents[1] / "3_app_trabajadores" / "python"
MODULOS = ["Inicio", "Mi_ruta", "Mapa", "Combustible", "login"]


# ----------------------------------------------------------------- datos
def test_estado_del_vehiculo_para_el_conductor(conductor_db):
    assert conductor_db.estado_vehiculo(2) == {"tipo": "Cambio de aceite", "km_restantes": 650,
                                               "nivel": "advertencia"}
    assert conductor_db.estado_vehiculo(5)["nivel"] == "peligro"          # GYZC-59, vencida


def test_resumen_del_conductor_y_combustible(conductor_db):
    r = conductor_db.resumen_conductor(1)
    assert r["rutas"] == 2 and r["entregadas"] >= 5 and 0 < r["efectividad"] <= 100
    c = conductor_db.resumen_combustible(2, 2)
    assert c["cargas"] == 4 and c["ultimo_odometro"] == 91245


def test_paradas_traen_comuna_para_el_mapa(conductor_db):
    assert conductor_db.listar_paradas(9)[0]["comuna"] == "Maipú"


def test_enlaces_de_navegacion():
    sys.path.insert(0, str(CARPETA))
    import geo
    sys.path.pop(0)
    assert geo.navegar_a("Los Alerces 335, Maipú").startswith("https://www.google.com/maps/dir/?api=1")
    url = geo.ruta_completa("Av. Industrial 1450, Quilicura", ["A 1, Maipú", "B 2, Pudahuel"])
    assert "origin=" in url and "waypoints=" in url
    assert geo.ruta_completa("x", []) is None


# ----------------------------------------------------------------- páginas
@pytest.fixture()
def app_conductor(base, monkeypatch):
    registro, rutas = [], {}
    falso = nicegui_falso(rutas, registro)
    falso.app.storage.user.clear()
    falso.app.storage.user.update(autenticado=True, token="x" * 64, ultimo=time.time(), usuario_id=4,
                                  conductor_id=2, empresa_id=1, nombre="Marcela Vidal")
    monkeypatch.setitem(sys.modules, "nicegui", falso)
    monkeypatch.setitem(sys.modules, "nicegui.run", types.ModuleType("run"))
    if "httpx" not in sys.modules:                       # solo para el mapa con claves (no se usa aquí)
        try:
            import httpx  # noqa: F401
        except ImportError:
            monkeypatch.setitem(sys.modules, "httpx", types.ModuleType("httpx"))
    sys.path.insert(0, str(CARPETA))
    for m in ["db", "componentes", "seguridad", "geo", "google_routes"] + MODULOS:
        sys.modules.pop(m, None)
    try:
        for m in MODULOS:
            importlib.import_module(m)
    finally:
        sys.path.pop(0)
    return rutas, registro, falso.app.storage.user


@pytest.mark.parametrize("ruta", ["/", "/mi_ruta", "/mapa", "/combustible", "/login"])
def test_paginas_del_conductor(app_conductor, ruta):
    rutas, registro, usuario = app_conductor
    usuario["autenticado"] = ruta != "/login"
    resultado = rutas[ruta]()
    if asyncio.iscoroutine(resultado):
        asyncio.run(resultado)
    usuario["autenticado"] = True
    for _ in range(2):
        pendientes, registro[:] = list(registro), []
        for callback in pendientes:
            if callback is None:
                continue
            try:
                callback()
            except TypeError as e:
                if "positional argument" not in str(e):
                    raise
                callback(types.SimpleNamespace(args={}, value=None))


def test_paginas_con_ruta_en_curso(app_conductor):
    """Jorge tiene una ruta en curso: se construyen las tarjetas de próxima parada y los botones."""
    rutas, _, usuario = app_conductor
    usuario.update(usuario_id=3, conductor_id=1, nombre="Jorge Contreras")
    rutas["/"]()
    rutas["/mi_ruta"]()
    asyncio.run(rutas["/mapa"]())
    rutas["/combustible"]()
