"""Clientes (RF-01): registro con validación de RUT y consulta de sus direcciones."""
from nicegui import ui

import db
import layout

COLUMNAS = [
    {"name": "nombre", "label": "Cliente", "field": "nombre", "sortable": True, "align": "left"},
    {"name": "rut", "label": "RUT", "field": "rut", "align": "left"},
    {"name": "telefono", "label": "Teléfono", "field": "telefono", "align": "left"},
    {"name": "email", "label": "Correo", "field": "email", "align": "left"},
    {"name": "comunas", "label": "Comunas de entrega", "field": "comunas", "align": "left"},
    {"name": "ordenes", "label": "Órdenes", "field": "ordenes", "sortable": True},
    {"name": "estado", "label": "Estado", "field": "estado"},
    {"name": "editar", "label": "", "field": "id"},
]


def editar_cliente(c, al_guardar):
    nombre_partes = c["nombre"].split(" ", 1)
    with ui.dialog() as dialogo, ui.card().classes("lf-card w-[480px] max-w-full p-6 gap-3"):
        ui.label(f"Editar cliente · {c['rut']}").classes("text-xl font-bold")
        with ui.row().classes("w-full gap-3 no-wrap"):
            nombre = ui.input("Nombre", value=nombre_partes[0]).props("outlined").classes("flex-1")
            apellido = ui.input("Apellido", value=nombre_partes[1] if len(nombre_partes) > 1 else "") \
                .props("outlined").classes("flex-1")
        with ui.row().classes("w-full gap-3 no-wrap"):
            email = ui.input("Correo", value="" if c["email"] == "—" else c["email"]).props("outlined").classes("flex-1")
            telefono = ui.input("Teléfono", value="" if c["telefono"] == "—" else c["telefono"]).props("outlined") \
                .classes("flex-1")
        activo = ui.switch("Cliente activo", value=c["activo"])
        ui.label("Un cliente inactivo no puede recibir órdenes nuevas.").classes("text-xs text-gray-500")

        def guardar():
            if layout.ejecutar(lambda: db.actualizar_cliente(c["id"], nombre.value, apellido.value, email.value,
                                                             telefono.value, activo.value), "Cliente actualizado"):
                dialogo.close()
                al_guardar()

        with ui.row().classes("w-full justify-end"):
            ui.button("Cancelar", on_click=dialogo.close).props("flat no-caps")
            ui.button("Guardar", icon="save", on_click=guardar).props("unelevated no-caps")
    dialogo.open()


def nuevo_cliente(al_crear):
    comunas = layout.cargar(db.listar_comunas)
    if comunas is None:
        return
    with ui.dialog() as dialogo, ui.card().classes("lf-card w-[560px] max-w-full p-6 gap-3"):
        ui.label("Nuevo cliente").classes("text-2xl font-bold")
        rut = ui.input("RUT *", placeholder="12.345.678-5").props("outlined").classes("w-full")
        aviso_rut = ui.label().classes("text-xs -mt-2")

        def revisar_rut():
            if not rut.value:
                aviso_rut.set_text("")
                return
            try:
                rut.value = db.reglas.validar_rut(rut.value)
                aviso_rut.set_text("RUT válido")
                aviso_rut.classes(replace="text-xs -mt-2 text-positive")
            except ValueError as e:
                aviso_rut.set_text(str(e))
                aviso_rut.classes(replace="text-xs -mt-2 text-negative")

        rut.on("blur", revisar_rut)
        with ui.row().classes("w-full gap-3 no-wrap"):
            nombre = ui.input("Nombre *").props("outlined").classes("flex-1")
            apellido = ui.input("Apellido *").props("outlined").classes("flex-1")
        with ui.row().classes("w-full gap-3 no-wrap"):
            email = ui.input("Correo").props("outlined type=email").classes("flex-1")
            telefono = ui.input("Teléfono").props("outlined").classes("flex-1")
        ui.label("Dirección de entrega").classes("font-bold")
        with ui.row().classes("w-full gap-3 no-wrap"):
            calle = ui.input("Calle *").props("outlined").classes("flex-[3]")
            numero = ui.number("Número *", min=1, format="%d").props("outlined").classes("flex-1")
        with ui.row().classes("w-full gap-3 no-wrap"):
            comuna = ui.select(comunas, label="Comuna *", with_input=True).props("outlined").classes("flex-1")
            referencia = ui.input("Referencia").props("outlined maxlength=30").classes("flex-1")

        def guardar():
            if layout.ejecutar(
                lambda: db.crear_cliente(rut.value, nombre.value, apellido.value, email.value, telefono.value,
                                         calle.value, numero.value, comuna.value, referencia.value),
                "Cliente registrado",
            ):
                dialogo.close()
                al_crear()

        with ui.row().classes("w-full justify-end"):
            ui.button("Cancelar", on_click=dialogo.close).props("flat no-caps")
            ui.button("Guardar", icon="save", on_click=guardar).props("unelevated no-caps")
    dialogo.open()


@ui.page("/clientes")
def pagina_clientes():
    if not layout.acceso("/clientes"):
        return
    with layout.marco("/clientes", "Clientes", "Registro de clientes y sus direcciones de entrega"):
        clientes = layout.cargar(db.listar_clientes)
        if clientes is None:
            return
        with layout.tarjeta():
            with ui.row().classes("w-full items-center gap-3"):
                buscador = ui.input(placeholder="Buscar por nombre, RUT o comuna").props("outlined dense clearable") \
                    .classes("flex-1")
                ui.button("Nuevo cliente", icon="person_add", on_click=lambda: nuevo_cliente(recargar)) \
                    .props("unelevated no-caps")
            tabla = ui.table(columns=COLUMNAS, rows=clientes, row_key="id",
                             pagination={"rowsPerPage": 12}).classes("w-full").props("flat")
            tabla.add_slot("body-cell-estado", layout.SLOT_INSIGNIA)
            tabla.add_slot("body-cell-editar", layout.slot_boton("editar", "edit", "Editar"))
            tabla.on("editar", lambda e: editar_cliente(next(c for c in clientes if c["id"] == e.args["id"]), recargar))

        def filtrar():
            texto = (buscador.value or "").lower()
            tabla.rows = [c for c in clientes if not texto or texto in c["nombre"].lower()
                          or texto in c["rut"].lower() or texto in c["comunas"].lower()]
            tabla.update()

        def recargar():
            clientes[:] = db.listar_clientes()
            filtrar()

        buscador.on_value_change(lambda _: filtrar())
