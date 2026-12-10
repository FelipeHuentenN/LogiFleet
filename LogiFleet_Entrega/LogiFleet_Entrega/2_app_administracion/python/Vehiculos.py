"""Flota y mantenimiento: ficha del vehículo (RF-15), nivel (RF-14 / RN-07),
historial y registro de mantenciones (RF-12 / RN-05) y paso a taller."""
from datetime import date

from nicegui import ui

import db
import layout
import reglas

COLUMNAS_HISTORIAL = [
    {"name": "fecha", "label": "Fecha", "field": "fecha", "align": "left"},
    {"name": "tipo", "label": "Tipo", "field": "tipo", "align": "left"},
    {"name": "clasificacion", "label": "Clase", "field": "clasificacion", "align": "left"},
    {"name": "km", "label": "Kilometraje", "field": "km"},
    {"name": "costo", "label": "Costo", "field": "costo"},
    {"name": "taller", "label": "Taller", "field": "taller", "align": "left"},
]


def dato(icono, titulo, valor, color="primary"):
    with ui.card().classes("lf-card p-3 gap-1").props("flat bordered"):
        ui.icon(icono, color=color)
        ui.label(titulo).classes("text-xs text-gray-500")
        ui.label(valor).classes("font-bold")


def registrar_mantencion(v, al_guardar):
    tipos = layout.cargar(db.tipos_mantencion)
    if tipos is None:
        return
    with ui.dialog() as dialogo, ui.card().classes("lf-card w-[520px] max-w-full p-6 gap-3"):
        ui.label(f"Registrar mantención · {v['patente']}").classes("text-xl font-bold")
        tipo = ui.select(tipos, label="Tipo *", value=next(iter(tipos))).props("outlined").classes("w-full")
        clase = ui.toggle(["Preventiva", "Correctiva"], value="Preventiva")
        with ui.row().classes("w-full gap-3 no-wrap"):
            fecha = ui.input("Fecha *", value=str(date.today())).props("outlined type=date").classes("flex-1")
            km = ui.number("Kilometraje *", value=v["km"], min=0, format="%d").props("outlined").classes("flex-1")
        with ui.row().classes("w-full gap-3 no-wrap"):
            costo = ui.number("Costo ($) *", value=0, min=0, format="%d").props("outlined").classes("flex-1")
            taller = ui.input("Taller").props("outlined maxlength=20").classes("flex-1")
        detalle = ui.input("Descripción").props("outlined maxlength=30").classes("w-full")
        liberar = ui.checkbox("Dejar el vehículo Disponible al terminar", value=v["estado"] == "En mantención")
        ui.label("Al guardar se reinicia el plan de ese tipo de mantención: la próxima alerta se calcula "
                  "desde este kilometraje y esta fecha.").classes("text-xs text-gray-500")

        def guardar():
            if layout.ejecutar(
                lambda: db.registrar_mantencion(v["id"], tipo.value, clase.value, fecha.value, km.value,
                                                costo.value, taller.value, detalle.value, liberar.value),
                "Mantención registrada en el historial del vehículo",
            ):
                dialogo.close()
                al_guardar()

        with ui.row().classes("w-full justify-end"):
            ui.button("Cancelar", on_click=dialogo.close).props("flat no-caps")
            ui.button("Guardar", icon="save", on_click=guardar).props("unelevated no-caps")
    dialogo.open()


def nuevo_vehiculo(al_crear):
    tipos = layout.cargar(db.tipos_vehiculo)
    if tipos is None:
        return
    with ui.dialog() as dialogo, ui.card().classes("lf-card w-[520px] max-w-full p-6 gap-3"):
        ui.label("Nuevo vehículo").classes("text-xl font-bold")
        with ui.row().classes("w-full gap-3 no-wrap"):
            patente = ui.input("Patente *", placeholder="ABCD-12").props("outlined").classes("flex-1")
            tipo = ui.select(tipos, label="Tipo *", value=next(iter(tipos))).props("outlined").classes("flex-1")
        with ui.row().classes("w-full gap-3 no-wrap"):
            marca = ui.input("Marca *").props("outlined maxlength=30").classes("flex-1")
            modelo = ui.input("Modelo *").props("outlined maxlength=20").classes("flex-1")
        with ui.row().classes("w-full gap-3 no-wrap"):
            anio = ui.number("Año *", value=date.today().year, format="%d").props("outlined").classes("flex-1")
            capacidad = ui.number("Capacidad (kg) *", value=1000, min=1, format="%d").props("outlined").classes("flex-1")
        with ui.row().classes("w-full gap-3 no-wrap"):
            combustible = ui.select(["Diésel", "Bencina", "Eléctrico"], value="Diésel", label="Combustible") \
                .props("outlined").classes("flex-1")
            km = ui.number("Kilometraje actual *", value=0, min=0, format="%d").props("outlined").classes("flex-1")
        ui.label("Se le crea un plan de cambio de aceite cada 10.000 km o 180 días para que entre a las alertas.") \
            .classes("text-xs text-gray-500")

        def guardar():
            if layout.ejecutar(lambda: db.crear_vehiculo(patente.value, marca.value, modelo.value, anio.value,
                                                         capacidad.value, combustible.value, km.value, tipo.value),
                               lambda p: f"Vehículo {p} registrado"):
                dialogo.close()
                al_crear()

        with ui.row().classes("w-full justify-end"):
            ui.button("Cancelar", on_click=dialogo.close).props("flat no-caps")
            ui.button("Guardar", icon="save", on_click=guardar).props("unelevated no-caps")
    dialogo.open()


def editar_vehiculo(v, al_guardar):
    """CP-07: el kilometraje nunca puede quedar menor al actual."""
    partes = v["modelo"].rsplit(" ", 1)[0].split(" ", 1)
    with ui.dialog() as dialogo, ui.card().classes("lf-card w-[480px] max-w-full p-6 gap-3"):
        ui.label(f"Editar {v['patente']}").classes("text-xl font-bold")
        with ui.row().classes("w-full gap-3 no-wrap"):
            marca = ui.input("Marca", value=partes[0]).props("outlined").classes("flex-1")
            modelo = ui.input("Modelo", value=partes[1] if len(partes) > 1 else "").props("outlined").classes("flex-1")
        with ui.row().classes("w-full gap-3 no-wrap"):
            capacidad = ui.number("Capacidad (kg)", value=v["capacidad_kg"], min=1, format="%d").props("outlined") \
                .classes("flex-1")
            km = ui.number("Kilometraje", value=v["km"], min=0, format="%d").props("outlined").classes("flex-1")

        def guardar():
            if layout.ejecutar(lambda: db.actualizar_vehiculo(v["id"], marca.value, modelo.value, capacidad.value,
                                                              km.value), "Ficha actualizada"):
                dialogo.close()
                al_guardar()

        with ui.row().classes("w-full justify-end"):
            ui.button("Cancelar", on_click=dialogo.close).props("flat no-caps")
            ui.button("Guardar", icon="save", on_click=guardar).props("unelevated no-caps")
    dialogo.open()


@ui.page("/vehiculos")
def pagina_vehiculos(vehiculo: int = 0):
    if not layout.acceso("/vehiculos"):
        return
    with layout.marco("/vehiculos", "Vehículos", "Flota, nivel de mantención, documentos y costos"):
        estado = {"lista": layout.cargar(db.listar_vehiculos), "elegido": vehiculo or None}
        if estado["lista"] is None:
            return
        if not estado["elegido"] and estado["lista"]:
            estado["elegido"] = estado["lista"][0]["id"]

        with ui.row().classes("w-full gap-5 items-start"):
            with layout.tarjeta("Flota", "local_shipping").classes("w-[340px] max-w-full"):
                ui.button("Nuevo vehículo", icon="add", on_click=lambda: nuevo_vehiculo(recargar)) \
                    .props("unelevated no-caps").classes("w-full")
                buscador = ui.input(placeholder="Buscar patente o modelo").props("outlined dense clearable") \
                    .classes("w-full")
                filtro = ui.select(["Todos", "Disponible", "En ruta", "En mantención"], value="Todos",
                                   label="Estado").props("outlined dense").classes("w-full")

                @ui.refreshable
                def lista():
                    texto = (buscador.value or "").lower()
                    for v in estado["lista"]:
                        if texto and texto not in v["patente"].lower() and texto not in v["modelo"].lower():
                            continue
                        if filtro.value not in ("Todos", v["estado"]):
                            continue
                        elegido = v["id"] == estado["elegido"]
                        with ui.row().classes("w-full items-center gap-3 p-2 rounded-lg cursor-pointer no-wrap "
                                              + ("bg-orange-1" if elegido else "hover:bg-gray-100")) \
                                .on("click", lambda v=v: elegir(v["id"])):
                            ui.icon(layout.ICONO_NIVEL[v["nivel"]], size="sm", color=layout.COLOR_ESTADO[v["nivel"]])
                            with ui.column().classes("gap-0 flex-1"):
                                ui.label(v["patente"]).classes("font-bold")
                                ui.label(v["modelo"]).classes("text-xs text-gray-500")
                            layout.insignia(v["estado"])
                lista()
                buscador.on_value_change(lambda _: lista.refresh())
                filtro.on_value_change(lambda _: lista.refresh())

            with ui.column().classes("flex-1 min-w-[340px] gap-5"):
                @ui.refreshable
                def ficha():
                    v = next((x for x in estado["lista"] if x["id"] == estado["elegido"]), None)
                    if v is None:
                        ui.label("Selecciona un vehículo.").classes("text-gray-500")
                        return
                    with layout.tarjeta():
                        with ui.row().classes("w-full items-center gap-4"):
                            with ui.element("div").classes("rounded-2xl p-4").style("background:#1F3A5F14"):
                                ui.icon("local_shipping", size="xl", color="primary")
                            with ui.column().classes("gap-0 flex-1"):
                                ui.label(v["patente"]).classes("text-3xl font-bold")
                                ui.label(f"{v['modelo']} · {v['tipo']} · {v['combustible']} · "
                                         f"{reglas.fmt_miles(v['capacidad_kg'])} kg").classes("text-gray-500")
                                ui.label(f"Último conductor: {v['conductor']}").classes("text-sm")
                            with ui.column().classes("items-end gap-1"):
                                layout.insignia(v["estado"])
                                layout.nivel(v["nivel"])
                        with ui.grid(columns="repeat(auto-fit, minmax(150px, 1fr))").classes("w-full gap-3"):
                            dato("speed", "Kilometraje", reglas.fmt_km(v["km"]))
                            km_r = v["km_restantes"]
                            dato("build", f"Próxima: {v['proxima_tipo']}",
                                 "—" if km_r is None else (f"Vencida hace {reglas.fmt_km(-km_r)}" if km_r < 0
                                                           else f"en {reglas.fmt_km(km_r)}"),
                                 layout.COLOR_ESTADO[v["nivel"]])
                            dato("event", "Próxima por fecha", v["proxima_fecha"], layout.COLOR_ESTADO[v["nivel"]])
                            dato("local_gas_station", "Rendimiento", v["rendimiento_txt"])
                            dato("payments", "Gasto combustible", reglas.fmt_pesos(v["gasto_combustible"]))
                            dato("handyman", f"Mantenciones ({v['mantenciones']})",
                                 reglas.fmt_pesos(v["gasto_mantencion"]))
                        with ui.row().classes("gap-2"):
                            ui.button("Registrar mantención", icon="build",
                                      on_click=lambda: registrar_mantencion(v, recargar)).props("unelevated no-caps")
                            ui.button("Editar ficha", icon="edit",
                                      on_click=lambda: editar_vehiculo(v, recargar)).props("outline no-caps")
                            if v["estado"] == "Disponible":
                                ui.button("Enviar a taller", icon="garage",
                                          on_click=lambda: cambiar(v, "En mantención")) \
                                    .props("outline no-caps color=warning")
                            elif v["estado"] == "En mantención":
                                ui.button("Volver a servicio", icon="check_circle",
                                          on_click=lambda: cambiar(v, "Disponible")) \
                                    .props("outline no-caps color=positive")

                    with ui.row().classes("w-full gap-5 items-start"):
                        with layout.tarjeta("Documentos", "description").classes("flex-1 min-w-[260px]"):
                            for d in v["documentos"]:
                                color = "negative" if d["dias"] < 0 else "warning" if d["dias"] <= 30 else "positive"
                                texto = (f"venció hace {-d['dias']} días" if d["dias"] < 0
                                         else f"vence en {d['dias']} días")
                                with ui.row().classes("w-full items-center gap-2 no-wrap"):
                                    ui.icon("circle", size="xs", color=color)
                                    ui.label(d["documento"]).classes("flex-1 text-sm")
                                    ui.label(texto).classes("text-xs text-gray-500")
                        with layout.tarjeta("Historial de mantenciones", "history").classes("flex-[2] min-w-[340px]"):
                            historial = layout.cargar(db.historial_mantenciones, v["id"]) or []
                            ui.table(columns=COLUMNAS_HISTORIAL, rows=historial, row_key="id",
                                     pagination={"rowsPerPage": 5}).classes("w-full").props("flat dense")
                ficha()

        def elegir(id_vehiculo):
            estado["elegido"] = id_vehiculo
            lista.refresh()
            ficha.refresh()

        def recargar():
            estado["lista"] = layout.cargar(db.listar_vehiculos) or estado["lista"]
            lista.refresh()
            ficha.refresh()

        def cambiar(v, nuevo):
            layout.ejecutar(lambda: db.cambiar_estado_vehiculo(v["id"], nuevo),
                            f"{v['patente']} ahora está {nuevo}", recargar)
