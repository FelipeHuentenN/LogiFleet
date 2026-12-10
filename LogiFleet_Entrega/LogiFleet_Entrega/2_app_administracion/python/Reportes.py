"""Reportes (RF-19 a RF-23 / CP-09): indicadores filtrados por período y exportación a PDF."""
from datetime import date, timedelta

from nicegui import ui

import db
import layout
import reglas
import reporte_pdf


def periodo(nombre):
    hoy = date.today()
    inicio_mes = hoy.replace(day=1)
    return {
        "Este mes": (inicio_mes, hoy),
        "Mes anterior": ((inicio_mes - timedelta(days=1)).replace(day=1), inicio_mes - timedelta(days=1)),
        "Últimos 90 días": (hoy - timedelta(days=90), hoy),
    }[nombre]


@ui.page("/reportes")
def pagina_reportes():
    if not layout.acceso("/reportes"):
        return
    with layout.marco("/reportes", "Reportes", "Despachos, costos y mantenimiento por período"):
        hoy = date.today()
        desde_inicial = (hoy.replace(day=1) - timedelta(days=1)).replace(day=1)
        with layout.tarjeta():
            with ui.row().classes("w-full items-center gap-3"):
                desde = ui.input("Desde", value=str(desde_inicial)).props("outlined dense type=date")
                hasta = ui.input("Hasta", value=str(hoy)).props("outlined dense type=date")
                for nombre in ("Este mes", "Mes anterior", "Últimos 90 días"):
                    ui.button(nombre, on_click=lambda n=nombre: usar_periodo(n)).props("outline dense no-caps")
                ui.space()
                ui.button("Descargar PDF", icon="picture_as_pdf", on_click=lambda: descargar()) \
                    .props("unelevated no-caps color=secondary")

        @ui.refreshable
        def contenido():
            try:
                rep = db.reporte(desde.value, hasta.value)
            except ValueError as e:
                ui.label(str(e)).classes("text-negative")
                return
            except db.pymysql.MySQLError:
                ui.label("No se pudo conectar con la base de datos.").classes("text-negative")
                return
            tasa = f"{rep['tasa_entrega']} %" if rep["tasa_entrega"] is not None else "—"
            with ui.row().classes("w-full gap-4"):
                layout.kpi("receipt_long", "Órdenes del período", rep["ordenes"],
                           f"{rep['por_estado']['Entregado']} entregadas · {rep['por_estado']['Rechazado']} rechazadas")
                layout.kpi("verified", "Tasa de entrega", tasa, "entregadas / cerradas", "#2E7D5B")
                layout.kpi("schedule", "Entregas a tiempo",
                           f"{rep['a_tiempo']} %" if rep["a_tiempo"] is not None else "—",
                           "antes de la fecha estimada", "#2E7D5B")
                layout.kpi("route", "Km recorridos", reglas.fmt_km(rep["km_recorridos"]),
                           f"{rep['rutas_finalizadas']} rutas · " + (
                               f"{reglas.fmt_pesos(rep['costo_promedio_ruta'])} por ruta"
                               if rep["costo_promedio_ruta"] else "sin costo de ruta"), "#3B6EA5")
                layout.kpi("payments", "Costo total", reglas.fmt_pesos(rep["costo_total"]),
                           f"{reglas.fmt_pesos(rep['costo_por_km'])} por km" if rep["costo_por_km"] else "",
                           layout.NARANJA)

            with ui.row().classes("w-full gap-5"):
                with layout.tarjeta("Entregas por día", "stacked_bar_chart").classes("flex-[3] min-w-[340px]"):
                    dias = rep["entregas_por_dia"]
                    ui.echart({
                        "tooltip": {"trigger": "axis"}, "legend": {"bottom": 0, "textStyle": {"color": "#8A99AD"}},
                        "grid": {"left": 30, "right": 10, "top": 20, "bottom": 50},
                        "xAxis": {"type": "category", "data": [d["dia"].strftime("%d/%m") for d in dias],
                                  "axisLabel": {"color": "#8A99AD"}},
                        "yAxis": {"type": "value", "minInterval": 1, "axisLabel": {"color": "#8A99AD"}},
                        "series": [
                            {"name": "Entregadas", "type": "bar", "stack": "e", "itemStyle": {"color": "#2E7D5B"},
                             "data": [d["Entregado"] for d in dias]},
                            {"name": "Rechazadas", "type": "bar", "stack": "e", "itemStyle": {"color": "#C0392B"},
                             "data": [d["Rechazado"] for d in dias]},
                        ],
                    }).classes("w-full h-72")
                with layout.tarjeta("Costos por vehículo", "local_shipping").classes("flex-[2] min-w-[300px]"):
                    costos = rep["costo_por_vehiculo"]
                    ui.echart({
                        "tooltip": {"trigger": "axis"}, "legend": {"bottom": 0, "textStyle": {"color": "#8A99AD"}},
                        "grid": {"left": 60, "right": 10, "top": 20, "bottom": 50},
                        "xAxis": {"type": "category", "data": [c["patente"] for c in costos],
                                  "axisLabel": {"color": "#8A99AD"}},
                        "yAxis": {"type": "value", "axisLabel": {"color": "#8A99AD"}},
                        "series": [
                            {"name": "Combustible", "type": "bar", "stack": "c", "itemStyle": {"color": "#1F3A5F"},
                             "data": [round(c["combustible"]) for c in costos]},
                            {"name": "Mantención", "type": "bar", "stack": "c", "itemStyle": {"color": "#E0913A"},
                             "data": [round(c["mantencion"]) for c in costos]},
                        ],
                    }).classes("w-full h-72")

            with ui.row().classes("w-full gap-5 items-start"):
                with layout.tarjeta("Motivos de rechazo", "report").classes("flex-1 min-w-[300px]"):
                    if not rep["motivos_rechazo"]:
                        ui.label("Sin rechazos en el período.").classes("text-gray-500")
                    for motivo, n in rep["motivos_rechazo"]:
                        with ui.row().classes("w-full justify-between text-sm"):
                            ui.label(motivo)
                            ui.label(str(n)).classes("font-bold")
                with layout.tarjeta("Mantenciones próximas", "build").classes("flex-1 min-w-[300px]"):
                    if not rep["mantenciones_proximas"]:
                        ui.label("Todos los vehículos están al día.").classes("text-gray-500")
                    for v in rep["mantenciones_proximas"]:
                        km = v["km_restantes"]
                        with ui.row().classes("w-full items-center gap-2 text-sm no-wrap"):
                            ui.icon(layout.ICONO_NIVEL[v["nivel"]], color=layout.COLOR_ESTADO[v["nivel"]])
                            ui.label(f"{v['patente']} · {v['proxima_tipo']}").classes("flex-1")
                            ui.label("—" if km is None else (f"vencida ({reglas.fmt_km(-km)})" if km < 0
                                                             else reglas.fmt_km(km))).classes("text-gray-500")

        def usar_periodo(nombre):
            d, h = periodo(nombre)
            desde.value, hasta.value = str(d), str(h)
            contenido.refresh()

        def descargar():
            try:
                rep = db.reporte(desde.value, hasta.value)
            except ValueError as e:
                ui.notify(str(e), type="warning")
                return
            ui.download.content(reporte_pdf.generar(rep), f"reporte_logifleet_{desde.value}_{hasta.value}.pdf")

        contenido()
        desde.on_value_change(lambda _: contenido.refresh())
        hasta.on_value_change(lambda _: contenido.refresh())
