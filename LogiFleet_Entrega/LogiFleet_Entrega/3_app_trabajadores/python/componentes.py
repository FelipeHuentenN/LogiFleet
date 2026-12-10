"""Piezas de interfaz compartidas por todas las páginas de la app de trabajadores.

Diseño de app móvil: encabezado con la marca, barra de navegación inferior
(como una app nativa), modo oscuro y los mismos colores que el panel.
"""
import pymysql
from nicegui import app, ui

import seguridad

AZUL = "#1F3A5F"
NARANJA = "#E0913A"

NAVEGACION = [("/", "home", "Inicio"), ("/mi_ruta", "route", "Mi ruta"), ("/mapa", "map", "Mapa"),
              ("/combustible", "local_gas_station", "Combustible")]

_CSS = f"""
<meta name="theme-color" content="{AZUL}">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<style>
  body.body--light {{ background: #F4F6FA; }}
  .lf-card {{ border-radius: 16px; box-shadow: 0 1px 3px rgba(16,24,40,.08); }}
  .lf-hero {{ border-radius: 20px; color: white; background: linear-gradient(135deg, {AZUL}, #0F2139); }}
  .lf-nav {{ background: white !important; }}
  .body--dark .lf-nav {{ background: #1d1d1d !important; }}
  .lf-nav .q-btn {{ flex: 1; border-radius: 12px; }}
  .lf-nav .activo {{ color: {NARANJA} !important; }}
  .lf-chip {{ border-radius: 999px; padding: 2px 10px; font-size: 12px; font-weight: 700; }}
</style>
"""

# Color de Quasar por estado (insignias)
COLOR_QUASAR = {
    "En curso": "positive", "Planificada": "info", "Finalizada": "grey",
    "Entregado": "positive", "Pendiente": "orange", "Rechazado": "negative",
    "Alta": "negative", "Media": "warning", "Baja": "grey",
    "correcto": "positive", "advertencia": "warning", "peligro": "negative",
}
# Compatibilidad con el código anterior (clases de texto)
COLOR_ESTADO = {
    "En curso": "text-green-600", "Planificada": "text-blue-600", "Finalizada": "text-gray-500",
    "Entregado": "text-green-600", "Pendiente": "text-orange-500", "Rechazado": "text-red-500",
}


def requerir_sesion():
    """Datos del trabajador logueado, o None (y redirige a /login).

    Usa seguridad.py: la sesión tiene un token de 32 bytes y se cierra sola tras
    30 minutos sin actividad.
    """
    if not seguridad.sesion_valida(app.storage.user):
        ui.navigate.to("/login")
        return None
    return app.storage.user


def estilos():
    ui.colors(primary=AZUL, secondary=NARANJA, accent=NARANJA)
    ui.add_head_html(_CSS)
    oscuro = ui.dark_mode()
    if app.storage.user.get("oscuro"):
        oscuro.enable()
    return oscuro


def encabezado(activa="/"):
    """Barra superior con la marca y barra inferior de navegación (estilo app móvil)."""
    oscuro = estilos()

    def alternar():
        oscuro.toggle()
        app.storage.user["oscuro"] = bool(oscuro.value)

    with ui.header(elevated=False).classes("items-center gap-2 px-4 py-2").style(f"background:{AZUL}"):
        ui.icon("local_shipping", size="sm").style(f"color:{NARANJA}")
        ui.label("LogiFleet").classes("text-lg font-bold")
        ui.space()
        ui.label(app.storage.user.get("nombre", "").split(" ")[0]).classes("text-sm opacity-80")
        ui.button(icon="dark_mode", on_click=alternar).props("flat round dense color=white")
        ui.button(icon="logout", on_click=lambda: ui.navigate.to("/salir")).props("flat round dense color=white")

    with ui.footer(elevated=True).classes("lf-nav px-1 py-1"):
        with ui.row().classes("w-full max-w-xl mx-auto no-wrap gap-1"):
            for destino, icono, texto in NAVEGACION:
                boton = ui.button(texto, icon=icono, on_click=lambda d=destino: ui.navigate.to(d)) \
                    .props("flat stack no-caps size=sm color=grey-7")
                if destino == activa:
                    boton.classes("activo")


def contenedor():
    """Columna central angosta: se ve bien en el teléfono y centrada en el computador."""
    return ui.column().classes("w-full max-w-xl mx-auto p-4 gap-4 pb-24")


def chip(texto, color=None):
    return ui.badge(texto, color=color or COLOR_QUASAR.get(texto, "grey")).props("rounded").classes("px-2 py-1")


def ejecutar(accion, mensaje_exito, recargar=True):
    """Ejecuta una acción de db.py y avisa el resultado al trabajador.

    - ValueError: regla de negocio incumplida (el mensaje ya está en español).
    - MySQLError: problema de conexión o de la base de datos.
    Devuelve True si la acción se realizó.
    """
    try:
        accion()
    except ValueError as error:
        ui.notify(str(error), type="warning", position="top", multi_line=True)
        return False
    except pymysql.MySQLError:
        ui.notify("No se pudo conectar con la base de datos. Intenta nuevamente.", type="negative", position="top")
        return False
    ui.notify(mensaje_exito, type="positive", position="top")
    if recargar:
        # Pequeña pausa para que el trabajador alcance a leer el aviso antes de refrescar los datos
        ui.timer(1.0, ui.navigate.reload, once=True)
    return True
