"""Página "Combustible" (/combustible): registrar cargas y ver las últimas del trabajador."""
from nicegui import ui

import componentes
import db


@ui.page('/combustible')
def pagina_combustible():
    sesion = componentes.requerir_sesion()
    if sesion is None:
        return
    componentes.encabezado("/combustible")

    # Datos desde MySQL (ver db.py). La carga se asocia al vehículo de la ruta vigente.
    ruta = db.obtener_ruta_actual(sesion["conductor_id"])
    cargas = db.listar_cargas(sesion["conductor_id"])
    resumen = db.resumen_combustible(sesion["conductor_id"], ruta["vehiculo_id"] if ruta else None)

    def actualizar_calculos():
        """Costo total y rendimiento estimado mientras el trabajador escribe."""
        total = (litros.value or 0) * (precio.value or 0)
        costo.set_text(db.formato_pesos(total))
        ultimo = resumen["ultimo_odometro"]
        if ultimo is not None and litros.value and odometro.value and odometro.value > ultimo:
            km_l = (odometro.value - ultimo) / litros.value
            rendimiento.set_text(f"{km_l:.1f} km/L".replace(".", ","))
            consejo.set_text(f"{int(odometro.value - ultimo):,} km desde la última carga".replace(",", "."))
        else:
            rendimiento.set_text("—")
            consejo.set_text("Se calcula con el odómetro de la carga anterior")

    def guardar():
        if not (litros.value and precio.value and odometro.value):
            ui.notify("Completa litros, precio y odómetro.", type="warning")
            return
        componentes.ejecutar(
            lambda: db.registrar_carga(sesion["conductor_id"], ruta["vehiculo_id"],
                                       litros.value, precio.value, odometro.value),
            "Carga de combustible registrada.")

    with componentes.contenedor():
        ui.label("Combustible").classes("text-2xl font-bold")

        # Resumen de las cargas del conductor
        with ui.element("div").classes("lf-hero w-full p-5"):
            ui.label("Mis cargas registradas").classes("text-sm opacity-80")
            with ui.row().classes("w-full justify-between mt-2 text-center"):
                for valor, texto in [(str(resumen["cargas"]), "Cargas"),
                                     (f"{resumen['litros']:,.0f} L".replace(",", "."), "Litros"),
                                     (db.formato_pesos(resumen["costo"]), "Gastado")]:
                    with ui.column().classes("gap-0 items-center"):
                        ui.label(valor).classes("text-xl font-bold")
                        ui.label(texto).classes("text-xs opacity-80")

        # Formulario de registro (solo si tiene vehículo asignado)
        with ui.card().classes("lf-card w-full p-5 gap-3"):
            if ruta is None:
                ui.label("Necesitas una ruta asignada para registrar combustible.").classes("text-gray-500")
            else:
                with ui.row().classes("items-center gap-2"):
                    ui.icon("local_shipping", color="primary")
                    ui.label(f"{ruta['patente']} · {ruta['modelo']}").classes("font-bold")
                with ui.row().classes("w-full gap-3 no-wrap"):
                    litros = ui.number("Litros", min=0, step=0.1, format="%.1f").props("outlined").classes("flex-1")
                    precio = ui.number("Precio por litro ($)", min=0, step=1, format="%.0f").props("outlined") \
                        .classes("flex-1")
                odometro = ui.number("Odómetro actual (km)", value=ruta["odometro"], min=0, step=1,
                                     format="%.0f").props("outlined").classes("w-full")
                with ui.row().classes("w-full gap-3 no-wrap"):
                    with ui.card().classes("flex-1 p-3 gap-0").props("flat bordered"):
                        ui.label("Costo total").classes("text-xs text-gray-500")
                        costo = ui.label("$0").classes("text-xl font-bold")
                    with ui.card().classes("flex-1 p-3 gap-0").props("flat bordered"):
                        ui.label("Rendimiento estimado").classes("text-xs text-gray-500")
                        rendimiento = ui.label("—").classes("text-xl font-bold text-positive")
                consejo = ui.label().classes("text-xs text-gray-500")
                for campo in (litros, precio, odometro):
                    campo.on_value_change(lambda _: actualizar_calculos())
                actualizar_calculos()
                ui.button("Registrar carga", icon="local_gas_station", on_click=guardar) \
                    .props("unelevated no-caps size=lg").classes("w-full")
                ui.label("El odómetro no puede ser menor al de la última carga del vehículo.") \
                    .classes("text-xs text-gray-500")

        # Historial de las últimas cargas
        ui.label("Mis últimas cargas").classes("text-lg font-bold")
        if not cargas:
            ui.label("Aún no has registrado cargas.").classes("text-gray-500")
        for c in cargas:
            with ui.card().classes("lf-card w-full p-3"):
                with ui.row().classes("w-full items-center gap-3 no-wrap"):
                    with ui.element("div").classes("rounded-xl p-2").style("background:#E0913A22"):
                        ui.icon("local_gas_station").style("color:#E0913A")
                    with ui.column().classes("gap-0 flex-1"):
                        ui.label(f"{c['litros']} · {c['costo']}").classes("font-bold")
                        ui.label(f"{c['fecha']} · {c['odometro']}").classes("text-xs text-gray-500")
                    ui.label(c["patente"]).classes("text-sm text-gray-500")
