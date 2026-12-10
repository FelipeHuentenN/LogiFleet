"""Planificación de rutas (RF-03, RF-07, RF-08, RN-02, RN-06) y seguimiento de las rutas activas.

Flujo: el despachador elige la fecha, marca las órdenes, elige un vehículo y un
conductor disponibles y crea la ruta. La ruta aparece en el celular del conductor.
"""
from datetime import date, timedelta

from nicegui import ui

import db
import layout
import mapa
import reglas

COLUMNAS = [
    {"name": "sugerido", "label": "Orden sugerido", "field": "sugerido", "sortable": True},
    {"name": "numero", "label": "N° orden", "field": "numero", "align": "left"},
    {"name": "cliente", "label": "Cliente", "field": "cliente", "align": "left"},
    {"name": "comuna", "label": "Comuna", "field": "comuna", "align": "left"},
    {"name": "zona", "label": "Zona", "field": "zona", "sortable": True, "align": "left"},
    {"name": "prioridad", "label": "Prioridad", "field": "prioridad", "sortable": True},
    {"name": "estimada", "label": "Entrega estimada", "field": "estimada", "align": "left"},
    {"name": "peso", "label": "Peso (kg)", "field": "peso", "sortable": True},
]


@ui.page("/rutas")
def pagina_rutas():
    if not layout.acceso("/rutas"):
        return
    with layout.marco("/rutas", "Planificar rutas",
                      "Agrupa por zona, ordena por prioridad y asigna vehículo y conductor disponibles"):
        estado = {"ordenes": [], "vehiculos": [], "conductores": []}
        base = layout.cargar(db.bodega) or {"direccion": "", "coord": reglas.COORD_COMUNA["Santiago"]}

        with ui.row().classes("w-full gap-5 items-start"):
            # ---------------- columna izquierda: órdenes por planificar
            with layout.tarjeta("1. Órdenes por planificar", "inventory_2").classes("flex-[3] min-w-[340px]"):
                ui.label("Ya vienen en el orden sugerido: primero por zona (de norte a sur, partiendo de la "
                         "bodega) y dentro de cada zona por prioridad.").classes("text-sm text-gray-500")
                tabla = ui.table(columns=COLUMNAS, rows=[], row_key="id", selection="multiple",
                                 pagination={"rowsPerPage": 10}, on_select=lambda _: resumen.refresh()).classes("w-full").props("flat")
                tabla.add_slot("body-cell-prioridad", layout.SLOT_INSIGNIA)
                ui.label("Vista previa del recorrido").classes("text-sm font-bold")
                vista_previa = mapa.MapaRutas(base, alto="h-64")
                with ui.row().classes("gap-2"):
                    ui.button("Seleccionar todas", icon="done_all",
                              on_click=lambda: (setattr(tabla, "selected", list(tabla.rows)), tabla.update(),
                                                resumen.refresh())).props("flat no-caps")
                    ui.button("Limpiar", icon="clear",
                              on_click=lambda: (setattr(tabla, "selected", []), tabla.update(), resumen.refresh())) \
                        .props("flat no-caps")

            # ---------------- columna derecha: recursos y resumen
            with layout.tarjeta("2. Recursos", "local_shipping").classes("flex-[2] min-w-[320px]"):
                fecha = ui.input("Fecha de la ruta", value=str(date.today() + timedelta(days=1))) \
                    .props("outlined type=date").classes("w-full")
                vehiculo = ui.select({}, label="Vehículo").props("outlined").classes("w-full")
                conductor = ui.select({}, label="Conductor").props("outlined").classes("w-full")
                no_disponibles = ui.column().classes("gap-0 w-full")

                ui.separator()
                ui.label("3. Resumen").classes("text-lg font-bold")

                @ui.refreshable
                def resumen():
                    elegidas = reglas.ordenar_entregas(tabla.selected or [])
                    v = next((x for x in estado["vehiculos"] if x["id"] == vehiculo.value), None)
                    peso = sum(o["peso"] for o in elegidas)
                    ui.label(f"{len(elegidas)} órdenes · {reglas.fmt_miles(peso)} kg").classes("font-bold")
                    if v:
                        uso = peso / v["capacidad_kg"] if v["capacidad_kg"] else 0
                        color = "negative" if uso > 1 else "warning" if uso > 0.85 else "positive"
                        ui.linear_progress(value=min(uso, 1), show_value=False, size="12px", color=color) \
                            .classes("rounded")
                        ui.label(f"Carga {round(uso * 100)} % de la capacidad de {v['patente']} "
                                 f"({reglas.fmt_miles(v['capacidad_kg'])} kg)").classes("text-sm text-gray-500")
                    if elegidas:
                        km = reglas.distancia_recorrido([base["coord"]] + [o["coord"] for o in elegidas])
                        ui.label(f"Distancia estimada ≈ {round(km)} km en línea recta (Haversine) desde la bodega") \
                            .classes("text-sm text-gray-500")
                        ui.label("Secuencia de visita").classes("text-sm font-bold mt-2")
                        with ui.column().classes("gap-1 w-full"):
                            for i, o in enumerate(elegidas, start=1):
                                with ui.row().classes("items-center gap-2 no-wrap text-sm"):
                                    ui.badge(str(i), color="primary").props("rounded")
                                    ui.label(f"{o['numero']} · {o['comuna']} ({o['zona']})").classes("flex-1")
                                    layout.insignia(o["prioridad"])
                    vista_previa.dibujar([{
                        "id": "nueva", "estado": "Planificada", "conductor": "", "km_estimados": 0,
                        "paradas": [{"coord": o["coord"], "resultado": "Pendiente"} for o in elegidas]}])

                resumen()
                ui.button("Crear ruta", icon="add_road", on_click=lambda: crear()) \
                    .props("unelevated no-caps size=lg").classes("w-full")

        with layout.tarjeta("Rutas planificadas y en curso", "my_location"):
            @ui.refreshable
            def activas():
                rutas = layout.cargar(db.rutas_activas)
                if not rutas:
                    ui.label("No hay rutas activas.").classes("text-gray-500")
                    return
                with ui.row().classes("w-full gap-4"):
                    for r in rutas:
                        with ui.card().classes("lf-card p-4 w-[320px] gap-2"):
                            with ui.row().classes("w-full items-center justify-between"):
                                ui.label(f"Ruta {r['id']} · {r['fecha']}").classes("font-bold")
                                layout.insignia(r["estado"])
                            ui.label(f"{r['conductor']} · {r['patente']}").classes("text-sm")
                            ui.linear_progress(value=r["avance"], show_value=False, size="8px",
                                               color="positive").classes("rounded")
                            ui.label(f"{r['hechas']} de {r['total']} paradas registradas · ≈ {r['km_estimados']} km") \
                                .classes("text-xs text-gray-500")
                            if r["maps_url"]:
                                ui.button("Abrir ruta en Google Maps", icon="directions",
                                          on_click=lambda u=r["maps_url"]: ui.navigate.to(u, new_tab=True)) \
                                    .props("flat dense no-caps")
                            if r["estado"] == "Planificada":
                                ui.button("Cancelar ruta", icon="cancel",
                                          on_click=lambda r=r: confirmar_cancelacion(r)) \
                                    .props("flat dense no-caps color=negative")
            activas()

        # ---------------- lógica de la página
        def cargar_recursos():
            recursos = layout.cargar(db.recursos_para, fecha.value)
            if recursos is None:
                return
            estado["vehiculos"], estado["conductores"] = recursos
            vehiculo.set_options({v["id"]: f"{v['patente']} · {v['tipo']} · {reglas.fmt_miles(v['capacidad_kg'])} kg"
                                  for v in estado["vehiculos"] if v["disponible"]}, value=None)
            conductor.set_options({c["id"]: f"{c['nombre']} · licencia {c['licencia']}"
                                   for c in estado["conductores"] if c["disponible"]}, value=None)
            no_disponibles.clear()
            with no_disponibles:
                bloqueados = [(v["patente"], v["motivo"]) for v in estado["vehiculos"] if not v["disponible"]] + \
                             [(c["nombre"], c["motivo"]) for c in estado["conductores"] if not c["disponible"]]
                if bloqueados:
                    ui.label("No disponibles ese día:").classes("text-xs font-bold text-gray-500")
                for nombre, motivo in bloqueados:
                    ui.label(f"• {nombre}: {motivo}").classes("text-xs text-gray-500")
            resumen.refresh()

        def cargar_ordenes():
            ordenes = layout.cargar(db.ordenes_por_planificar) or []
            for i, o in enumerate(ordenes, start=1):
                o["sugerido"] = i
            tabla.rows = ordenes
            tabla.selected = []
            tabla.update()
            resumen.refresh()

        def crear():
            ids = [o["id"] for o in reglas.ordenar_entregas(tabla.selected or [])]
            if layout.ejecutar(
                lambda: db.crear_ruta(fecha.value, vehiculo.value, conductor.value, ids, usuario_id=layout.usuario_id()),
                lambda id_ruta: f"Ruta {id_ruta} creada. Ya aparece en el celular del conductor.",
            ):
                cargar_ordenes()
                cargar_recursos()
                activas.refresh()

        def confirmar_cancelacion(ruta):
            with ui.dialog() as d, ui.card().classes("lf-card p-6"):
                ui.label(f"¿Cancelar la ruta {ruta['id']} de {ruta['conductor']}?").classes("text-lg font-bold")
                ui.label("Sus órdenes volverán a quedar por planificar.").classes("text-gray-500")
                with ui.row().classes("w-full justify-end"):
                    ui.button("No", on_click=d.close).props("flat no-caps")

                    def si():
                        if layout.ejecutar(lambda: db.cancelar_ruta(ruta["id"]), "Ruta cancelada"):
                            d.close()
                            cargar_ordenes()
                            cargar_recursos()
                            activas.refresh()
                    ui.button("Sí, cancelar", on_click=si).props("unelevated no-caps color=negative")
            d.open()

        vehiculo.on_value_change(lambda _: resumen.refresh())
        fecha.on_value_change(lambda _: cargar_recursos())
        cargar_ordenes()
        cargar_recursos()
