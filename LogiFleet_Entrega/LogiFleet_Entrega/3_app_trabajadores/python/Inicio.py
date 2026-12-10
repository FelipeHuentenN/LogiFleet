"""Página de inicio del trabajador (/): su ruta, la próxima parada, su vehículo y su historial."""
from datetime import datetime

from nicegui import ui

import componentes
import db
import geo

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]


def saludo():
    hora = datetime.now().hour
    return "Buenos días" if hora < 12 else "Buenas tardes" if hora < 20 else "Buenas noches"


@ui.page('/')
def pagina_inicio():
    # Sin sesión se redirige a /login
    sesion = componentes.requerir_sesion()
    if sesion is None:
        return
    componentes.encabezado("/")

    @ui.refreshable
    def contenido():
        # Datos desde MySQL (ver db.py)
        ruta = db.obtener_ruta_actual(sesion["conductor_id"])
        paradas = db.listar_paradas(ruta["id"]) if ruta else []
        historial = db.resumen_conductor(sesion["conductor_id"])
        hoy = datetime.now()

        with ui.column().classes("gap-0"):
            ui.label(f"{saludo()}, {sesion['nombre'].split()[0]}").classes("text-2xl font-bold")
            ui.label(f"{DIAS[hoy.weekday()].capitalize()} {hoy.day} de {MESES[hoy.month - 1]}").classes("text-gray-500")

        # Sin ruta asignada: se avisa y se muestra solo el historial
        if ruta is None:
            with ui.card().classes("lf-card w-full items-center p-6 gap-2"):
                ui.icon("event_available", size="3rem", color="grey")
                ui.label("No tienes una ruta asignada").classes("text-lg font-bold")
                ui.label("Cuando tu despachador te asigne una, aparecerá aquí sola.").classes("text-gray-500 text-center")
        else:
            total = len(paradas)
            hechas = sum(p["resultado"] != "Pendiente" for p in paradas)
            entregadas = sum(p["resultado"] == "Entregado" for p in paradas)
            rechazadas = sum(p["resultado"] == "Rechazado" for p in paradas)

            # Tarjeta principal: avance de la ruta
            with ui.element("div").classes("lf-hero w-full p-5"):
                with ui.row().classes("w-full items-center no-wrap gap-4"):
                    with ui.column().classes("flex-1 gap-1"):
                        ui.label(f"Ruta del {ruta['fecha']}").classes("text-sm opacity-80")
                        ui.label(ruta["estado"]).classes("text-2xl font-bold")
                        ui.label(f"{ruta['patente']} · {ruta['modelo']}").classes("text-sm opacity-80")
                        if ruta["estado"] == "En curso":
                            ui.label(f"Salida {ruta['inicio']} · km inicial {ruta['km_inicial']:,}".replace(",", "."))\
                                .classes("text-xs opacity-70")
                    with ui.element("div").classes("relative"):
                        ui.circular_progress(value=hechas, max=max(total, 1), show_value=False, size="88px",
                                             color="orange").props("thickness=0.18 track-color=grey-8")
                        ui.label(f"{hechas}/{total}").classes(
                            "absolute inset-0 flex items-center justify-center text-white font-bold text-lg")
                with ui.row().classes("w-full justify-between mt-3 text-center"):
                    for valor, texto in [(entregadas, "Entregadas"), (total - hechas, "Pendientes"),
                                         (rechazadas, "No entregadas")]:
                        with ui.column().classes("gap-0 items-center"):
                            ui.label(str(valor)).classes("text-xl font-bold")
                            ui.label(texto).classes("text-xs opacity-80")

            # Próxima parada con navegación y llamada
            siguiente = next((p for p in paradas if p["resultado"] == "Pendiente"), None)
            if ruta["estado"] == "Planificada":
                with ui.card().classes("lf-card w-full p-4 gap-2"):
                    ui.label("Tu ruta está lista").classes("font-bold")
                    ui.label(f"{total} entregas. Haz el chequeo del vehículo e iníciala desde Mi ruta.") \
                        .classes("text-sm text-gray-500")
                    ui.button("Ir a iniciar la ruta", icon="play_arrow",
                              on_click=lambda: ui.navigate.to("/mi_ruta")).props("unelevated no-caps").classes("w-full")
            elif siguiente:
                with ui.card().classes("lf-card w-full p-4 gap-2"):
                    with ui.row().classes("w-full items-center justify-between"):
                        ui.label(f"Próxima parada · {siguiente['secuencia']} de {total}").classes("text-sm text-gray-500")
                        componentes.chip(siguiente["prioridad"])
                    ui.label(siguiente["cliente"]).classes("text-xl font-bold")
                    with ui.row().classes("items-center gap-1 no-wrap"):
                        ui.icon("place", color="primary")
                        ui.label(siguiente["direccion"])
                    if siguiente["referencia"]:
                        ui.label(f"Referencia: {siguiente['referencia']}").classes("text-sm text-gray-500")
                    with ui.row().classes("w-full gap-2 no-wrap"):
                        ui.button("Navegar", icon="navigation",
                                  on_click=lambda d=siguiente["direccion"]: ui.navigate.to(geo.navegar_a(d), new_tab=True)) \
                            .props("unelevated no-caps").classes("flex-1")
                        if siguiente["telefono"]:
                            ui.button("Llamar", icon="call",
                                      on_click=lambda t=siguiente["telefono"]: ui.navigate.to(f"tel:{t}")) \
                                .props("outline no-caps").classes("flex-1")
                        ui.button("Registrar", icon="checklist",
                                  on_click=lambda: ui.navigate.to("/mi_ruta")).props("outline no-caps").classes("flex-1")
            elif ruta["estado"] == "En curso":
                with ui.card().classes("lf-card w-full p-4 gap-2"):
                    ui.label("¡Todas las paradas registradas!").classes("font-bold text-positive")
                    ui.button("Finalizar la ruta", icon="flag",
                              on_click=lambda: ui.navigate.to("/mi_ruta")).props("unelevated no-caps").classes("w-full")

            # Estado del vehículo
            vehiculo = db.estado_vehiculo(ruta["vehiculo_id"])
            with ui.card().classes("lf-card w-full p-4"):
                with ui.row().classes("w-full items-center gap-3 no-wrap"):
                    ui.icon("build_circle", size="lg", color=componentes.COLOR_QUASAR[vehiculo["nivel"]])
                    with ui.column().classes("gap-0 flex-1"):
                        ui.label(f"Vehículo {ruta['patente']}").classes("font-bold")
                        if vehiculo["km_restantes"] is None:
                            ui.label("Sin plan de mantención").classes("text-sm text-gray-500")
                        elif vehiculo["km_restantes"] < 0:
                            ui.label(f"{vehiculo['tipo']} vencida: avisa a tu despachador").classes("text-sm text-negative")
                        else:
                            ui.label(f"{vehiculo['tipo']} en {vehiculo['km_restantes']:,} km".replace(",", ".")) \
                                .classes("text-sm text-gray-500")
                    componentes.chip(vehiculo["nivel"].capitalize(), componentes.COLOR_QUASAR[vehiculo["nivel"]])

        # Historial del conductor
        with ui.card().classes("lf-card w-full p-4 gap-2"):
            ui.label("Mi desempeño").classes("font-bold")
            with ui.row().classes("w-full justify-between text-center"):
                efectividad = f"{historial['efectividad']} %" if historial["efectividad"] is not None else "—"
                for valor, texto in [(historial["rutas"], "Rutas"), (historial["entregadas"], "Entregas"),
                                     (efectividad, "Efectividad"), (f"{historial['km']:,}".replace(",", "."), "Km")]:
                    with ui.column().classes("gap-0 items-center"):
                        ui.label(str(valor)).classes("text-xl font-bold")
                        ui.label(texto).classes("text-xs text-gray-500")

    with componentes.contenedor():
        contenido()
    # Si el despachador asigna una ruta nueva, aparece sola
    ui.timer(30, contenido.refresh)
