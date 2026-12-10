"""Trabajadores (RF-16 / RF-17): ficha de cada conductor con el avance de su ruta y su historial."""
from datetime import date, timedelta

from nicegui import ui

import db
import layout
import reglas


def ficha(c):
    with ui.card().classes("lf-card p-5 w-[360px] max-w-full gap-3"):
        with ui.row().classes("w-full items-center gap-3 no-wrap"):
            iniciales = "".join(p[0] for p in c["nombre"].split()[:2])
            with ui.avatar(color="primary", text_color="white"):
                ui.label(iniciales).classes("text-base font-bold")
            with ui.column().classes("gap-0 flex-1"):
                ui.label(c["nombre"]).classes("font-bold text-lg")
                ui.label(f"{c['telefono']} · {c['email']}").classes("text-xs text-gray-500")
            layout.insignia(c["estado"])

        with ui.row().classes("items-center gap-2 text-sm"):
            ui.icon("badge", color="negative" if c["licencia_vencida"] else "primary")
            ui.label(f"Licencia {c['licencia']} · vence {c['licencia_vence']}")
            if c["licencia_vencida"]:
                ui.badge("Vencida", color="negative")

        ui.separator()
        with ui.row().classes("w-full items-center justify-between"):
            ui.label(f"Ruta {c['ruta_estado'].lower()} · {c['patente']}").classes("text-sm font-bold")
            ui.label(c["ruta_fecha"]).classes("text-xs text-gray-500")
        if c["total"]:
            hechas = c["entregados"] + len(c["rechazados"])
            ui.linear_progress(value=hechas / c["total"], show_value=False, size="10px", color="positive") \
                .classes("rounded")
        with ui.row().classes("w-full justify-between text-center"):
            for etiqueta, valor, color in [("Paquetes", c["total"], ""), ("Entregados", c["entregados"], "text-positive"),
                                           ("Pendientes", c["pendientes"], "text-orange"),
                                           ("No entregados", len(c["rechazados"]), "text-negative")]:
                with ui.column().classes("gap-0 items-center"):
                    ui.label(str(valor)).classes(f"text-xl font-bold {color}")
                    ui.label(etiqueta).classes("text-xs text-gray-500")
        for motivo in c["rechazados"]:
            ui.label(f"• {motivo}").classes("text-xs text-negative")

        ui.separator()
        with ui.row().classes("w-full justify-between text-sm"):
            ui.label(f"{c['rutas_finalizadas']} rutas finalizadas")
            ui.label(reglas.fmt_km(c["km_recorridos"]))
            ui.label(f"Efectividad {c['efectividad']} %" if c["efectividad"] is not None else "Sin historial")


def nuevo_conductor():
    with ui.dialog() as dialogo, ui.card().classes("lf-card w-[520px] max-w-full p-6 gap-3"):
        ui.label("Nuevo conductor").classes("text-xl font-bold")
        with ui.row().classes("w-full gap-3 no-wrap"):
            nombre = ui.input("Nombre *").props("outlined").classes("flex-1")
            apellido = ui.input("Apellido *").props("outlined").classes("flex-1")
        with ui.row().classes("w-full gap-3 no-wrap"):
            email = ui.input("Correo (usuario) *").props("outlined type=email").classes("flex-1")
            telefono = ui.input("Teléfono *", placeholder="+569...").props("outlined").classes("flex-1")
        with ui.row().classes("w-full gap-3 no-wrap"):
            clase = ui.select(["A1", "A2", "A3", "A4", "A5", "B"], value="A4", label="Licencia").props("outlined") \
                .classes("flex-1")
            vence = ui.input("Vence *", value=str(date.today() + timedelta(days=365 * 3))) \
                .props("outlined type=date").classes("flex-1")
        clave = ui.input("Clave inicial * (mínimo 8 caracteres)", password=True, password_toggle_button=True) \
            .props("outlined").classes("w-full")
        ui.label("La clave se guarda como hash SHA-256. Con ese correo y clave el conductor entra a la app del celular.") \
            .classes("text-xs text-gray-500")

        def guardar():
            if layout.ejecutar(lambda: db.crear_conductor(nombre.value, apellido.value, email.value, telefono.value,
                                                          clase.value, vence.value, clave.value),
                               lambda e: f"Conductor creado. Ya puede entrar a la app con {e}"):
                dialogo.close()
                ui.navigate.reload()

        with ui.row().classes("w-full justify-end"):
            ui.button("Cancelar", on_click=dialogo.close).props("flat no-caps")
            ui.button("Guardar", icon="save", on_click=guardar).props("unelevated no-caps")
    dialogo.open()


@ui.page("/trabajadores")
def pagina_trabajadores():
    if not layout.acceso("/trabajadores"):
        return
    with layout.marco("/trabajadores", "Trabajadores", "Seguimiento del recorrido y resultados de cada conductor"):
        conductores = layout.cargar(db.listar_conductores)
        if conductores is None:
            return
        with ui.row().classes("w-full gap-4"):
            layout.kpi("groups", "Conductores", len(conductores))
            layout.kpi("route", "En ruta", sum(c["estado"] == "En ruta" for c in conductores), color="#2E7D5B")
            layout.kpi("event_available", "Disponibles", sum(c["estado"] == "Disponible" for c in conductores),
                       color="#3B6EA5")
            layout.kpi("gpp_bad", "Licencias vencidas", sum(c["licencia_vencida"] for c in conductores),
                       color="#C0392B")

        with ui.row().classes("w-full items-center gap-3"):
            buscador = ui.input(placeholder="Buscar por nombre o patente").props("outlined dense clearable") \
                .classes("w-full max-w-md")
            ui.space()
            ui.button("Nuevo conductor", icon="person_add", on_click=nuevo_conductor).props("unelevated no-caps")

        @ui.refreshable
        def tarjetas():
            texto = (buscador.value or "").lower()
            with ui.row().classes("w-full gap-5"):
                for c in conductores:
                    if not texto or texto in c["nombre"].lower() or texto in c["patente"].lower():
                        ficha(c)
        tarjetas()
        buscador.on_value_change(lambda _: tarjetas.refresh())
        ui.label("La efectividad es el porcentaje de paradas entregadas sobre las registradas en todas sus rutas.") \
            .classes("text-xs text-gray-500")
