"""Inicia la app en MODO DEMO: sin MySQL, con datos de ejemplo en memoria.

    python demo.py      ->  http://localhost:8081

Funciona reemplazando el módulo `db` por `db_demo` antes de cargar las páginas.
Las páginas no cambian: siguen llamando a db.obtener_ruta_actual(), db.registrar_entrega(), etc.
Para usar la base de datos real se ejecuta login.py en vez de este archivo.
"""
import os
import sys

from nicegui import ui

import db_demo

# Desde aquí, cualquier "import db" entrega la versión demo
sys.modules["db"] = db_demo

import login  # noqa: E402,F401  (registra /login, /salir y las demás páginas)

if __name__ in {"__main__", "__mp_main__"}:
    ui.run(
        title="LogiFleet · Trabajadores (DEMO)",
        port=int(os.getenv("LOGIFLEET_PORT", "8081")),
        storage_secret="demo",
        reload=False,   # sin recarga automática: así el reemplazo de db se mantiene
    )
