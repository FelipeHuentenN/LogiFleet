"""Punto de entrada del panel de administración de LogiFleet.

Se inicia con:  python login.py   (queda en http://localhost:8080)
(El nombre del archivo se mantiene para que los .bat de instalación sigan funcionando.)

Cada página vive en su propio archivo y se registra al importarlo con @ui.page:

    Acceso.py        /login /salir   inicio de sesión con roles, bloqueo y expiración (RF-24)
    Inicio.py        /               resumen, seguimiento de rutas y alertas (RF-18)
    Ordenes.py       /ordenes        registro, búsqueda e historial de órdenes (RF-02 a RF-06)
    Rutas.py         /rutas          planificación por zona y prioridad (RF-07, RF-08, RN-02, RN-06)
    Vehiculos.py     /vehiculos      ficha, nivel y mantenciones (RF-10 a RF-15)
    Trabajadores.py  /trabajadores   seguimiento por conductor (RF-16, RF-17)
    Clientes.py      /clientes       registro de clientes (RF-01)
    Alertas.py       /alertas        alertas de mantención, documentos y licencias (RF-14)
    Reportes.py      /reportes       indicadores por período y PDF (RF-19 a RF-23)

La lógica de negocio y el SQL están en db.py y reglas.py; el PDF en reporte_pdf.py;
el diseño común (menú, encabezado, componentes) en layout.py.
"""
import os

from nicegui import ui

import Acceso  # noqa: F401
import Alertas  # noqa: F401
import Clientes  # noqa: F401
import Inicio  # noqa: F401
import Ordenes  # noqa: F401
import Reportes  # noqa: F401
import Rutas  # noqa: F401
import Trabajadores  # noqa: F401
import Vehiculos  # noqa: F401

if __name__ in {"__main__", "__mp_main__"}:
    ui.run(
        title="LogiFleet · Administración",
        port=int(os.getenv("LOGIFLEET_PANEL_PORT", "8080")),
        language="es",
        favicon="🚚",
        # Firma la cookie de sesión (y el modo oscuro). Cámbiala en producción.
        storage_secret=os.getenv("LOGIFLEET_STORAGE_SECRET", "cambiar-esta-clave-en-produccion"),
    )
