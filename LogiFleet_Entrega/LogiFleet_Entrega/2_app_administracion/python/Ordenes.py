"""Órdenes de despacho: registro (RF-02), búsqueda (RF-05) y trazabilidad (RF-04 / RF-06)."""
from datetime import date, timedelta

from nicegui import ui

import db
import layout
import reglas

COLUMNAS = [
    {"name": "numero", "label": "N° orden", "field": "numero", "sortable": True, "align": "left"},
    {"name": "cliente", "label": "Cliente", "field": "cliente", "sortable": True, "align": "left"},
    {"name": "comuna", "label": "Comuna", "field": "comuna", "sortable": True, "align": "left"},
    {"name": "zona", "label": "Zona", "field": "zona", "sortable": True, "align": "left"},
    {"name": "prioridad", "label": "Prioridad", "field": "prioridad", "sortable": True},
    {"name": "estado", "label": "Estado", "field": "estado", "sortable": True},
    {"name": "estimada", "label": "Entrega estimada", "field": "estimada", "align": "left"},
    {"name": "peso", "label": "Peso (kg)", "field": "peso", "sortable": True},
    {"name": "ver", "label": "", "field": "id"},
]


def ver_orden(orden_id):
    """Ficha de la orden con productos e historial de estados."""
    o = layout.cargar(db.detalle_orden, orden_id)
    if o is None:
        return
    with ui.dialog() as dialogo, ui.card().classes("lf-card w-[640px] max-w-full p-6 gap-3"):
        with ui.row().classes("w-full items-center justify-between"):
            ui.label(o["numero"]).classes("text-2xl font-bold")
            with ui.row().classes("gap-2"):
                layout.insignia(o["prioridad"])
                layout.insignia(o["estado"])
        with ui.grid(columns=2).classes("w-full gap-x-6 gap-y-1 text-sm"):
            for etiqueta, valor in [("Cliente", o["cliente"]), ("Dirección", o["direccion"]),
                                    ("Zona", o["zona"]), ("Creada", o["creada"]),
                                    ("Entrega estimada", o["estimada"]), ("Entregada", o["entregada"]),
                                    ("Peso total", f"{o['peso']:g} kg"),
                                    ("Ruta", f"N° {o['id_ruta']}" if o["id_ruta"] else "Sin asignar")]:
                ui.label(etiqueta).classes("text-gray-500")
                ui.label(valor)
        if o["observaciones"]:
            ui.label(f"Observaciones: {o['observaciones']}").classes("text-sm")
        if o["motivo"]:
            with ui.row().classes("items-center gap-2 text-negative"):
                ui.icon("report")
                ui.label(f"Motivo de rechazo: {o['motivo']}").classes("font-bold")
        ui.separator()
        ui.label("Productos").classes("font-bold")
        for p in o["productos"]:
            ui.label(f"• {p}").classes("text-sm")
        ui.separator()
        ui.label("Historial de estados").classes("font-bold")
        with ui.timeline(side="right").classes("w-full"):
            for h in o["historial"]:
                ui.timeline_entry(h["comentario"], title=h["estado"], subtitle=f"{h['fecha']} · {h['usuario']}",
                                  color=layout.COLOR_ESTADO.get(h["estado"], "grey"))
        ui.button("Cerrar", on_click=dialogo.close).props("flat no-caps").classes("self-end")
    dialogo.open()


def nueva_orden(al_crear):
    """Formulario de registro de una orden (CP-01 / CP-02)."""
    clientes = layout.cargar(db.listar_clientes)
    productos = layout.cargar(db.listar_productos)
    if clientes is None or productos is None:
        return
    activos = {c["id"]: f"{c['nombre']} · {c['rut']}" for c in clientes if c["activo"]}
    por_id = {c["id"]: c for c in clientes}
    peso_unitario = {p["id"]: p["peso"] for p in productos}
    lineas = []   # [(id_producto, cantidad)]

    with ui.dialog() as dialogo, ui.card().classes("lf-card w-[680px] max-w-full p-6 gap-4"):
        ui.label("Nueva orden de despacho").classes("text-2xl font-bold")
        cliente = ui.select(activos, label="Cliente *", with_input=True).props("outlined").classes("w-full")
        direccion = ui.select({}, label="Dirección de entrega *").props("outlined").classes("w-full")
        zona = ui.label().classes("text-sm text-gray-500 -mt-2")

        def al_cambiar_cliente():
            dirs = por_id[cliente.value]["direcciones"] if cliente.value else []
            direccion.set_options({d["id"]: d["texto"] for d in dirs},
                                  value=dirs[0]["id"] if len(dirs) == 1 else None)
            al_cambiar_direccion()

        def al_cambiar_direccion():
            dirs = por_id[cliente.value]["direcciones"] if cliente.value else []
            d = next((d for d in dirs if d["id"] == direccion.value), None)
            zona.set_text(f"Zona de reparto: {d['zona']}" if d else "")

        cliente.on_value_change(lambda _: al_cambiar_cliente())
        direccion.on_value_change(lambda _: al_cambiar_direccion())

        with ui.row().classes("w-full gap-4 items-center"):
            ui.label("Prioridad").classes("text-gray-500")
            prioridad = ui.toggle(reglas.PRIORIDADES, value="Media")
            ui.space()
            fecha = ui.input("Entrega estimada *", value=str(date.today() + timedelta(days=1))) \
                .props("outlined type=date").classes("w-48")

        ui.label("Productos").classes("font-bold")
        with ui.row().classes("w-full items-center gap-2 no-wrap"):
            producto = ui.select({p["id"]: f"{p['nombre']} ({p['peso']:g} kg)" for p in productos},
                                 label="Producto", with_input=True).props("outlined dense").classes("flex-1")
            cantidad = ui.number("Cantidad", value=1, min=1, step=1, format="%d").props("outlined dense") \
                .classes("w-28")

            def agregar():
                if not producto.value or not cantidad.value or cantidad.value < 1:
                    ui.notify("Elige un producto y una cantidad mayor a cero.", type="warning")
                    return
                lineas.append((producto.value, int(cantidad.value)))
                lista.refresh()

            ui.button(icon="add", on_click=agregar).props("round unelevated")

        @ui.refreshable
        def lista():
            if not lineas:
                ui.label("Aún no agregas productos.").classes("text-sm text-gray-500")
            nombres = {p["id"]: p["nombre"] for p in productos}
            for i, (pid, cant) in enumerate(lineas):
                with ui.row().classes("w-full items-center gap-2 text-sm"):
                    ui.label(f"{cant} × {nombres[pid]}").classes("flex-1")
                    ui.label(f"{peso_unitario[pid] * cant:g} kg").classes("text-gray-500")
                    ui.button(icon="delete", on_click=lambda i=i: (lineas.pop(i), lista.refresh())) \
                        .props("flat round dense color=negative")
            total = sum(peso_unitario[p] * c for p, c in lineas)
            ui.label(f"Peso total: {total:g} kg").classes("font-bold text-sm self-end")

        lista()
        observaciones = ui.input("Observaciones (opcional)").props("outlined maxlength=80 counter") \
            .classes("w-full")

        def guardar():
            if layout.ejecutar(
                lambda: db.crear_orden(cliente.value, direccion.value, prioridad.value, fecha.value,
                                       lineas, observaciones.value, usuario_id=layout.usuario_id()),
                lambda numero: f"Orden {numero} creada. Ya aparece en Planificar rutas.",
            ):
                dialogo.close()
                al_crear()

        with ui.row().classes("w-full justify-end gap-2"):
            ui.button("Cancelar", on_click=dialogo.close).props("flat no-caps")
            ui.button("Crear orden", icon="check", on_click=guardar).props("unelevated no-caps")
    dialogo.open()


COLUMNAS_TABLERO = [
    ("Por planificar", "inventory_2", "#607D8B", lambda o: o["estado"] == "Preparando" and not o["asignada"]),
    ("Asignada a ruta", "assignment_turned_in", "#3B6EA5", lambda o: o["estado"] == "Preparando" and o["asignada"]),
    ("En ruta", "local_shipping", "#1F3A5F", lambda o: o["estado"] == "En ruta"),
    ("Entregado", "task_alt", "#2E7D5B", lambda o: o["estado"] == "Entregado"),
    ("Rechazado", "block", "#C0392B", lambda o: o["estado"] == "Rechazado"),
]


def tablero(filas):
    """Vista Kanban: una columna por etapa del ciclo de la orden; cada tarjeta abre su ficha."""
    with ui.row().classes("w-full gap-3 no-wrap overflow-x-auto items-start"):
        for titulo, icono, color, condicion in COLUMNAS_TABLERO:
            en_columna = [o for o in filas if condicion(o)]
            with ui.column().classes("min-w-[230px] flex-1 gap-2 p-2 rounded-xl").style(f"background:{color}12"):
                with ui.row().classes("w-full items-center gap-2 no-wrap px-1"):
                    ui.icon(icono).style(f"color:{color}")
                    ui.label(titulo).classes("font-bold")
                    ui.space()
                    ui.badge(str(len(en_columna))).style(f"background:{color}")
                with ui.column().classes("w-full gap-2 max-h-[560px] overflow-y-auto"):
                    for o in en_columna:
                        with ui.card().classes("lf-card w-full p-3 gap-1 cursor-pointer hover:shadow-md") \
                                .style(f"border-top:3px solid {color}") \
                                .on("click", lambda o=o: ver_orden(o["id"])):
                            with ui.row().classes("w-full items-center justify-between no-wrap"):
                                ui.label(o["numero"]).classes("font-bold text-sm")
                                layout.insignia(o["prioridad"])
                            ui.label(o["cliente"]).classes("text-sm")
                            ui.label(f"{o['comuna']} · {o['zona']} · {o['peso']:g} kg").classes("text-xs text-gray-500")
                            if o["a_tiempo"] is not None:
                                ui.label("A tiempo" if o["a_tiempo"] else "Atrasada").classes(
                                    "text-xs font-bold " + ("text-positive" if o["a_tiempo"] else "text-negative"))
                            elif o["estado"] == "Rechazado" and o["motivo"]:
                                ui.label(o["motivo"]).classes("text-xs text-negative")
                            else:
                                ui.label(f"Entrega estimada {o['estimada']}").classes("text-xs text-gray-500")


@ui.page("/ordenes")
def pagina_ordenes(nueva: int = 0):
    if not layout.acceso("/ordenes"):
        return
    with layout.marco("/ordenes", "Órdenes de despacho", "Registro, búsqueda e historial de cada orden"):
        todas = layout.cargar(db.listar_ordenes)
        if todas is None:
            return

        with ui.row().classes("w-full gap-4"):
            for estado, icono, color in [("Preparando", "inventory_2", "#607D8B"), ("En ruta", "route", "#1F3A5F"),
                                         ("Entregado", "task_alt", "#2E7D5B"), ("Rechazado", "block", "#C0392B")]:
                layout.kpi(icono, estado, sum(o["estado"] == estado for o in todas), color=color)
            entregadas = [o for o in todas if o["estado"] == "Entregado"]
            layout.kpi("schedule", "Entregas a tiempo",
                       f"{round(100 * sum(bool(o['a_tiempo']) for o in entregadas) / len(entregadas))} %"
                       if entregadas else "—", "antes de la fecha estimada", "#2E7D5B")

        with layout.tarjeta():
            with ui.row().classes("w-full items-center gap-3"):
                buscador = ui.input(placeholder="Buscar por N° de orden o cliente") \
                    .props("outlined dense clearable").classes("flex-1 min-w-[220px]")
                with buscador.add_slot("prepend"):
                    ui.icon("search")
                f_estado = ui.select(["Todos", "Preparando", "En ruta", "Entregado", "Rechazado"], value="Todos",
                                     label="Estado").props("outlined dense").classes("w-40")
                f_zona = ui.select(["Todas"] + reglas.ORDEN_ZONAS, value="Todas", label="Zona") \
                    .props("outlined dense").classes("w-36")
                f_prioridad = ui.select(["Todas"] + reglas.PRIORIDADES, value="Todas", label="Prioridad") \
                    .props("outlined dense").classes("w-36")
                vista = ui.toggle({"tabla": "Tabla", "tablero": "Tablero"}, value="tablero")
                ui.button("Nueva orden", icon="add", on_click=lambda: nueva_orden(recargar)) \
                    .props("unelevated no-caps")

            contenedor_tablero = ui.column().classes("w-full")
            tabla = ui.table(columns=COLUMNAS, rows=todas, row_key="id",
                             pagination={"rowsPerPage": 12, "sortBy": None}).classes("w-full").props("flat")
            tabla.add_slot("body-cell-estado", layout.SLOT_INSIGNIA)
            tabla.add_slot("body-cell-prioridad", layout.SLOT_INSIGNIA)
            tabla.add_slot("body-cell-ver", layout.slot_boton("ver"))
            tabla.on("ver", lambda e: ver_orden(e.args["id"]))
            contador = ui.label().classes("text-sm text-gray-500")

        def filtrar():
            texto = (buscador.value or "").strip().lower()
            filas = [o for o in todas
                     if (not texto or texto in o["numero"].lower() or texto in o["cliente"].lower())
                     and f_estado.value in ("Todos", o["estado"])
                     and f_zona.value in ("Todas", o["zona"])
                     and f_prioridad.value in ("Todas", o["prioridad"])]
            tabla.rows = filas
            tabla.update()
            tabla.set_visibility(vista.value == "tabla")
            contenedor_tablero.clear()
            if vista.value == "tablero":
                with contenedor_tablero:
                    tablero(filas)
            contador.set_text(f"{len(filas)} de {len(todas)} órdenes")

        def recargar():
            todas[:] = db.listar_ordenes()
            filtrar()

        for control in (buscador, f_estado, f_zona, f_prioridad, vista):
            control.on_value_change(lambda _: filtrar())
        filtrar()

        if nueva:
            nueva_orden(recargar)
