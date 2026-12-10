"""Construye cada página del panel con un NiceGUI simulado y pulsa todos sus botones.

No reemplaza abrir la app en el navegador, pero detecta errores de Python
(nombres mal escritos, claves que no existen, datos que no se pueden enviar
al navegador) en todas las pantallas sin necesitar NiceGUI ni un navegador.
"""
import importlib
import json
import sys
import types
from pathlib import Path

import pytest

CARPETA = Path(__file__).resolve().parents[1] / "2_app_administracion" / "python"
PAGINAS = ["/", "/ordenes", "/rutas", "/vehiculos", "/trabajadores", "/clientes", "/alertas", "/reportes", "/login"]
MODULOS = ["Acceso", "Inicio", "Ordenes", "Rutas", "Vehiculos", "Trabajadores", "Clientes", "Alertas", "Reportes"]


class Elemento:
    """Imita cualquier elemento de NiceGUI: acepta cualquier método y guarda los callbacks."""

    def __init__(self, registro, tipo, args, kwargs):
        self._r, self._tipo = registro, tipo
        self.value = kwargs.get("value", args[1] if tipo in ("select", "toggle") and len(args) > 1 else None)
        if tipo in ("select", "toggle") and self.value is None and args and isinstance(args[0], list) and False:
            self.value = args[0][0]
        self.rows = kwargs.get("rows", [])
        self.selected = []
        self.options = args[0] if args else kwargs.get("options")
        if tipo == "echart":
            json.dumps(args[0])                     # las opciones deben poder enviarse al navegador
        if tipo == "table":
            json.dumps(kwargs.get("rows", []))
        if tipo in ("label", "badge") and args and not isinstance(args[0], str):
            raise TypeError(f"ui.{tipo} recibió {type(args[0]).__name__}, no texto")
        for clave in ("on_click", "on_select", "on_change"):
            if callable(kwargs.get(clave)):
                registro.append(kwargs[clave])

    def __getattr__(self, nombre):
        def metodo(*args, **kwargs):
            if nombre in ("on", "on_value_change") and args:
                self._r.append(args[-1] if callable(args[-1]) else None)
            if nombre == "set_options":
                self.options = args[0]
                self.value = kwargs.get("value")
            if nombre == "set_text" and args and not isinstance(args[0], str):
                raise TypeError("set_text recibió algo que no es texto")
            return self
        return metodo

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def __iter__(self):
        return iter([self, self])


# Parámetros con nombre que acepta cada elemento en NiceGUI 3 (los que usa el proyecto).
# Si una página usa uno que no existe, la prueba falla igual que fallaría la app real.
FIRMAS = {
    "label": {"text"}, "button": {"text", "on_click", "color", "icon"}, "icon": {"name", "size", "color"},
    "card": {"align_items"}, "row": {"wrap", "align_items"}, "column": {"wrap", "align_items"},
    "grid": {"rows", "columns"},
    "input": {"label", "placeholder", "value", "password", "password_toggle_button", "on_change", "autocomplete",
              "validation"},
    "number": {"label", "placeholder", "value", "min", "max", "precision", "step", "prefix", "suffix", "format",
               "on_change", "validation"},
    "select": {"options", "label", "value", "on_change", "with_input", "new_value_mode", "multiple", "clearable",
               "validation", "key_generator"},
    "toggle": {"options", "value", "on_change", "clearable"}, "checkbox": {"text", "value", "on_change"},
    "switch": {"text", "value", "on_change"},
    "table": {"rows", "columns", "column_defaults", "row_key", "title", "selection", "pagination", "on_select",
              "on_pagination_change"},
    "badge": {"text", "color", "text_color", "outline"}, "linear_progress": {"value", "size", "show_value", "color"},
    "circular_progress": {"value", "min", "max", "size", "show_value", "color"},
    "echart": {"options", "on_point_click", "enable_3d", "renderer", "theme"},
    "leaflet": {"center", "zoom", "draw_control", "options", "hide_drawn_items", "additional_resources"},
    "header": {"value", "fixed", "bordered", "elevated", "wrap", "add_scroll_padding"},
    "footer": {"value", "fixed", "bordered", "elevated", "wrap"},
    "left_drawer": {"value", "fixed", "bordered", "elevated", "top_corner", "bottom_corner"},
    "dialog": {"value"}, "timeline": {"side", "layout", "color"},
    "timeline_entry": {"body", "side", "heading", "tag", "subtitle", "title", "color", "icon", "avatar"},
    "expansion": {"text", "caption", "icon", "group", "value", "on_value_change"},
    "avatar": {"icon", "color", "text_color", "size", "font_size", "square", "rounded"},
    "element": {"tag"}, "markdown": {"content", "extras"}, "separator": set(), "space": set(),
    "timer": {"interval", "callback", "active", "once", "immediate"}, "dark_mode": {"value"},
    "content": {"content", "filename", "media_type"}, "to": {"target", "new_tab"},
}


class Fabrica:
    def __init__(self, registro, nombre):
        self._r, self._n = registro, nombre

    def __call__(self, *args, **kwargs):
        sobran = set(kwargs) - FIRMAS.get(self._n, set(kwargs))
        if sobran:
            raise TypeError(f"ui.{self._n} no acepta {sorted(sobran)}")
        return Elemento(self._r, self._n, args, kwargs)

    def __getattr__(self, nombre):
        return Fabrica(self._r, nombre)


def nicegui_falso(paginas, registro):
    ui = types.SimpleNamespace()

    def page(ruta, **_):
        def decorador(funcion):
            paginas[ruta] = funcion
            return funcion
        return decorador

    def refreshable(funcion):
        def envoltura(*a, **k):
            envoltura._args = (a, k)
            return funcion(*a, **k)
        envoltura.refresh = lambda *a, **k: funcion(*envoltura._args[0], **envoltura._args[1])
        envoltura._args = ((), {})
        return envoltura

    class _UI(types.SimpleNamespace):
        def __getattr__(self, nombre):
            return Fabrica(registro, nombre)

    ui = _UI(page=page, refreshable=refreshable, timer=lambda *a, **k: None)
    modulo = types.ModuleType("nicegui")
    modulo.ui = ui
    import time
    modulo.app = types.SimpleNamespace(storage=types.SimpleNamespace(user={
        "autenticado": True, "token": "x" * 64, "ultimo": time.time(), "usuario_id": 1,
        "nombre": "Valentina Soto", "rol": "Administrador", "rol_id": 1}))
    return modulo


@pytest.fixture()
def paginas(base, monkeypatch):
    registro, rutas = [], {}
    monkeypatch.setitem(sys.modules, "nicegui", nicegui_falso(rutas, registro))
    sys.path.insert(0, str(CARPETA))
    for m in ["db", "reglas", "layout", "reporte_pdf", "seguridad", "mapa"] + MODULOS:
        sys.modules.pop(m, None)
    try:
        for m in MODULOS:
            importlib.import_module(m)
    finally:
        sys.path.pop(0)
    return rutas, registro


@pytest.mark.parametrize("ruta", PAGINAS)
def test_cada_pagina_se_construye_y_sus_botones_funcionan(paginas, ruta):
    rutas, registro = paginas
    assert ruta in rutas
    registro.clear()
    usuario = sys.modules["nicegui"].app.storage.user
    usuario["autenticado"] = ruta != "/login"         # el login se abre sin sesión
    rutas[ruta]()
    usuario["autenticado"] = True
    pulsados = 0
    for _ in range(2):                                # segunda vuelta: botones de los diálogos abiertos
        pendientes, registro[:] = list(registro), []
        for callback in pendientes:
            if callback is None:
                continue
            try:
                callback()
            except TypeError as e:
                if "positional argument" not in str(e):  # callbacks que esperan un evento
                    raise
                callback(types.SimpleNamespace(args={"id": 1}, value=None))
            pulsados += 1
    assert pulsados > 0


def test_ordenes_abre_formulario_desde_inicio(paginas):
    rutas, _ = paginas
    rutas["/ordenes"](nueva=1)
    rutas["/vehiculos"](vehiculo=5)


def test_despachador_no_entra_a_reportes(paginas, monkeypatch):
    import layout
    rutas, _ = paginas
    monkeypatch.setitem(layout.app.storage.user, "rol", "Despachador")
    assert layout.acceso("/ordenes") is True
    assert layout.acceso("/reportes") is False


def test_sin_sesion_redirige_al_login(paginas, monkeypatch):
    import layout
    monkeypatch.setitem(layout.app.storage.user, "autenticado", False)
    assert layout.acceso("/") is False
