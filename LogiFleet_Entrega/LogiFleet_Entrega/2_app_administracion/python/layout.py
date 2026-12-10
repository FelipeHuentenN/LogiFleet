"""Diseño común del panel de administración.

Todas las páginas usan `marco()`: encabezado, menú lateral, modo oscuro y la
columna de contenido. Así el diseño se cambia en un solo lugar.
Aquí también están los componentes que se repiten (tarjetas de indicador,
insignias de estado) y `ejecutar()`, que muestra el resultado de una acción.
"""
from contextlib import contextmanager
from datetime import datetime

import pymysql
from nicegui import app, ui

import db
import seguridad

AZUL = "#1F3A5F"
NARANJA = "#E0913A"

MENU = [
    ("/", "dashboard", "Inicio"),
    ("/ordenes", "receipt_long", "Órdenes"),
    ("/rutas", "alt_route", "Planificar rutas"),
    ("/vehiculos", "local_shipping", "Vehículos"),
    ("/trabajadores", "badge", "Trabajadores"),
    ("/clientes", "storefront", "Clientes"),
    ("/alertas", "notifications_active", "Alertas"),
    ("/reportes", "insights", "Reportes"),
]

# Qué páginas ve cada rol (RF-24). El administrador ve todo.
PERMISOS = {
    "Administrador": {m[0] for m in MENU},
    "Despachador": {"/", "/ordenes", "/rutas", "/clientes", "/alertas"},
}

_SONIDO = """(() => { try {
  const c = new (window.AudioContext || window.webkitAudioContext)();
  [0, 0.16].forEach((t, i) => { const o = c.createOscillator(), g = c.createGain();
    o.frequency.value = i ? 1175 : 880; o.connect(g); g.connect(c.destination);
    g.gain.setValueAtTime(0.12, c.currentTime + t); o.start(c.currentTime + t); o.stop(c.currentTime + t + 0.14); });
} catch (e) {} })()"""


def acceso(ruta):
    """Primera línea de cada página: exige sesión vigente y que el rol tenga permiso.

        @ui.page('/ordenes')
        def pagina():
            if not layout.acceso('/ordenes'):
                return
    """
    if not seguridad.sesion_valida(app.storage.user):
        ui.navigate.to(f"/login?siguiente={ruta}")
        return False
    if ruta not in PERMISOS.get(app.storage.user.get("rol"), set()):
        ui.notify("Tu rol no tiene acceso a esa página.", type="warning")
        ui.navigate.to("/")
        return False
    return True


def usuario_id():
    return app.storage.user.get("usuario_id", db.USUARIO_ID)


def avisos_en_vivo():
    """Cada 5 s revisa si un conductor registró algo y lo avisa con sonido (en todas las páginas)."""
    try:
        estado = {"ultimo": db.ultimo_evento()}
    except pymysql.MySQLError:
        return

    def revisar():
        try:
            nuevos = db.novedades(estado["ultimo"])
        except pymysql.MySQLError:
            return
        if not nuevos:
            return
        estado["ultimo"] = max(n["id"] for n in nuevos)
        # Al iniciar una ruta salen varias órdenes a la vez: se agrupan en un solo aviso
        salidas = [n for n in nuevos if n["estado"] == "En ruta"]
        if salidas:
            quien = salidas[0]["mensaje"].split(" salió")[0]
            ui.notify(f"{quien} inició su ruta con {len(salidas)} entrega(s)", type="info", position="top-right",
                      icon="local_shipping", timeout=8000)
        for n in nuevos:
            if n["estado"] != "En ruta":
                ui.notify(n["mensaje"], position="top-right", timeout=8000,
                          type="positive" if n["estado"] == "Entregado" else "negative",
                          icon="task_alt" if n["estado"] == "Entregado" else "report")
        ui.run_javascript(_SONIDO)

    ui.timer(5, revisar)

# Colores de Quasar para cada estado (se usan en insignias y tablas)
COLOR_ESTADO = {
    "Disponible": "positive", "En ruta": "primary", "En mantención": "warning", "Inactivo": "grey",
    "Preparando": "blue-grey", "Entregado": "positive", "Rechazado": "negative",
    "Planificada": "info", "En curso": "primary", "Finalizada": "grey", "Cancelada": "grey",
    "Pendiente": "orange", "Alta": "negative", "Media": "warning", "Baja": "grey",
    "Activo": "positive", "correcto": "positive", "advertencia": "warning", "peligro": "negative",
}
ICONO_NIVEL = {"correcto": "check_circle", "advertencia": "warning", "peligro": "error"}

_CSS = f"""
<style>
  body.body--light {{ background: #F4F6FA; }}
  .lf-card {{ border-radius: 14px; box-shadow: 0 1px 3px rgba(16,24,40,.08); }}
  .lf-kpi .valor {{ font-size: 1.9rem; font-weight: 700; line-height: 1.1; }}
  .lf-menu .q-btn {{ justify-content: flex-start; border-radius: 10px; }}
  .lf-menu .activo {{ background: rgba(224,145,58,.16); color: {NARANJA}; }}
  .q-table th {{ font-weight: 700; }}
</style>
"""


@contextmanager
def marco(ruta, titulo, subtitulo=""):
    """Estructura de cada página. Uso:

        with layout.marco('/ordenes', 'Órdenes', 'Registro y seguimiento'):
            ...contenido...
    """
    ui.colors(primary=AZUL, secondary=NARANJA, accent=NARANJA)
    ui.add_head_html(_CSS)
    oscuro = ui.dark_mode()
    if app.storage.user.get("oscuro"):
        oscuro.enable()

    def alternar_modo():
        oscuro.toggle()
        app.storage.user["oscuro"] = bool(oscuro.value)

    with ui.header(elevated=False).classes("items-center gap-3 px-4 py-2").style(f"background:{AZUL}"):
        ui.button(icon="menu", on_click=lambda: menu.toggle()).props("flat round color=white dense")
        ui.icon("local_shipping", size="md").style(f"color:{NARANJA}")
        ui.label("LogiFleet").classes("text-xl font-bold tracking-wide")
        ui.label("Panel de administración").classes("text-sm opacity-70 gt-sm")
        ui.space()
        ui.label(datetime.now().strftime("%d/%m/%Y")).classes("text-sm opacity-80 gt-xs")
        ui.button(icon="dark_mode", on_click=alternar_modo).props("flat round color=white dense") \
            .tooltip("Modo claro / oscuro")
        with ui.row().classes("items-center gap-2 no-wrap gt-xs"):
            ui.icon("account_circle", size="sm")
            with ui.column().classes("gap-0"):
                ui.label(app.storage.user.get("nombre", "")).classes("text-sm font-bold leading-tight")
                ui.label(app.storage.user.get("rol", "")).classes("text-xs opacity-70 leading-tight")
        ui.button(icon="logout", on_click=lambda: ui.navigate.to("/salir")).props("flat round color=white dense") \
            .tooltip("Cerrar sesión")

    with ui.left_drawer(value=True, bordered=True).props("width=230").classes("p-3 lf-menu") as menu:
        try:
            criticas = sum(a["nivel"] == "peligro" for a in db.listar_alertas())
        except Exception:
            criticas = 0
        permitidas = PERMISOS.get(app.storage.user.get("rol"), set())
        for destino, icono, texto in MENU:
            if destino not in permitidas:
                continue
            boton = ui.button(texto, icon=icono, on_click=lambda d=destino: ui.navigate.to(d)) \
                .props("flat no-caps align=left").classes("w-full text-base")
            if destino == ruta:
                boton.classes("activo")
            if destino == "/alertas" and criticas:
                with boton:
                    ui.badge(str(criticas), color="negative").props("floating")
        ui.space()
        ui.separator().classes("my-3")
        ui.label("LogiFleet · Proyecto APT").classes("text-xs text-gray-500 px-2")

    with ui.column().classes("w-full max-w-[1400px] mx-auto p-4 md:p-6 gap-5"):
        with ui.column().classes("gap-0"):
            ui.label(titulo).classes("text-3xl font-bold")
            if subtitulo:
                ui.label(subtitulo).classes("text-gray-500")
        avisos_en_vivo()
        yield


def cargar(funcion, *args, **kwargs):
    """Llama a db.* y, si la base no responde, muestra un aviso en vez de una pantalla de error."""
    try:
        return funcion(*args, **kwargs)
    except pymysql.MySQLError:
        with ui.card().classes("lf-card w-full items-center p-8"):
            ui.icon("cloud_off", size="xl", color="negative")
            ui.label("No se pudo conectar con la base de datos").classes("text-lg font-bold")
            ui.label("Revisa que el servicio MySQL esté iniciado y que la clave sea correcta.") \
                .classes("text-gray-500")
        return None


def ejecutar(accion, mensaje_exito, despues=None):
    """Ejecuta una escritura de db.py y avisa el resultado.

    ValueError = regla de negocio incumplida (el mensaje ya viene en español).
    Devuelve True si se realizó.
    """
    try:
        resultado = accion()
    except ValueError as error:
        ui.notify(str(error), type="warning", position="top", multi_line=True)
        return False
    except pymysql.MySQLError:
        ui.notify("No se pudo guardar: la base de datos no responde.", type="negative", position="top")
        return False
    texto = mensaje_exito(resultado) if callable(mensaje_exito) else mensaje_exito
    ui.notify(texto, type="positive", position="top")
    if despues:
        despues()
    return True


# ---------------------------------------------------------------- componentes

def kpi(icono, titulo, valor, detalle="", color=AZUL):
    with ui.card().classes("lf-card lf-kpi p-4 flex-1 min-w-[170px]"):
        with ui.row().classes("items-center gap-3 no-wrap"):
            with ui.element("div").classes("rounded-xl p-2").style(f"background:{color}1A"):
                ui.icon(icono, size="md").style(f"color:{color}")
            with ui.column().classes("gap-0"):
                ui.label(titulo).classes("text-sm text-gray-500")
                ui.label(str(valor)).classes("valor")
                if detalle:
                    ui.label(detalle).classes("text-xs text-gray-500")


def insignia(texto):
    return ui.badge(texto, color=COLOR_ESTADO.get(texto, "grey")).props("rounded").classes("px-2 py-1")


def nivel(nivel_texto):
    with ui.row().classes("items-center gap-1 no-wrap"):
        ui.icon(ICONO_NIVEL.get(nivel_texto, "help"), color=COLOR_ESTADO.get(nivel_texto, "grey"))
        ui.label(nivel_texto.capitalize())


def tarjeta(titulo=None, icono=None):
    """Tarjeta con título; se usa como `with layout.tarjeta('Título'):`."""
    card = ui.card().classes("lf-card p-5 w-full gap-3")
    with card:
        if titulo:
            with ui.row().classes("items-center gap-2"):
                if icono:
                    ui.icon(icono, color="primary")
                ui.label(titulo).classes("text-lg font-bold")
    return card


# Plantilla de celda para ui.table: muestra el valor como insignia de color
SLOT_INSIGNIA = r"""
<q-td :props="props">
  <q-badge rounded class="q-px-sm q-py-xs" :label="props.value"
    :color="{'Disponible':'positive','En ruta':'primary','En mantención':'warning','Inactivo':'grey',
             'Preparando':'blue-grey','Entregado':'positive','Rechazado':'negative','Planificada':'info',
             'En curso':'primary','Finalizada':'grey','Cancelada':'grey','Pendiente':'orange',
             'Alta':'negative','Media':'warning','Baja':'grey','Activo':'positive'}[props.value] || 'grey'" />
</q-td>
"""


def slot_boton(evento, icono="visibility", texto="Ver"):
    """Celda con un botón que emite `evento` con la fila completa (se escucha con table.on)."""
    return f"""
<q-td :props="props">
  <q-btn flat dense no-caps color="primary" icon="{icono}" label="{texto}"
         @click="$parent.$emit('{evento}', props.row)" />
</q-td>
"""
