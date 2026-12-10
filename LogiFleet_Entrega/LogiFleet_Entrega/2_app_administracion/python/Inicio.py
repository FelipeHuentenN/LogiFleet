"""Página de inicio (RF-18): resumen de la operación que se actualiza sola cada 20 segundos."""
from datetime import date, datetime, timedelta

from nicegui import ui

import db
import layout
import mapa
import reglas
import reporte_pdf

SEGUNDOS_ACTUALIZACION = 20


def descargar_reporte():
    """'Generar reporte' (RF-23): PDF del mes anterior hasta hoy."""
    hoy = date.today()
    desde = (hoy.replace(day=1) - timedelta(days=1)).replace(day=1)
    rep = layout.cargar(db.reporte, desde, hoy)
    if rep is not None:
        ui.download.content(reporte_pdf.generar(rep), f"reporte_logifleet_{hoy:%Y%m%d}.pdf")
        ui.notify("Reporte generado", type="positive")


def grafico_ordenes(ordenes):
    estados = ["Preparando", "En ruta", "Entregado", "Rechazado"]
    colores = ["#607D8B", "#1F3A5F", "#2E7D5B", "#C0392B"]
    return ui.echart({
        "tooltip": {"trigger": "item"},
        "legend": {"bottom": 0, "textStyle": {"color": "#8A99AD"}},
        "color": colores,
        "series": [{
            "type": "pie", "radius": ["45%", "72%"], "center": ["50%", "45%"],
            "label": {"show": True, "formatter": "{c}", "color": "#8A99AD"},
            "data": [{"name": e, "value": sum(o["estado"] == e for o in ordenes)} for e in estados],
        }],
    }).classes("w-full h-64")


def grafico_flota(vehiculos):
    estados = ["Disponible", "En ruta", "En mantención"]
    niveles = [("correcto", "#2E7D5B"), ("advertencia", "#E0913A"), ("peligro", "#C0392B")]
    return ui.echart({
        "tooltip": {"trigger": "axis"},
        "legend": {"bottom": 0, "textStyle": {"color": "#8A99AD"}},
        "grid": {"left": 30, "right": 10, "top": 20, "bottom": 50},
        "xAxis": {"type": "category", "data": estados, "axisLabel": {"color": "#8A99AD"}},
        "yAxis": {"type": "value", "minInterval": 1, "axisLabel": {"color": "#8A99AD"}},
        "series": [{"name": n.capitalize(), "type": "bar", "stack": "flota", "itemStyle": {"color": c},
                    "data": [sum(v["estado"] == e and v["nivel"] == n for v in vehiculos) for e in estados]}
                   for n, c in niveles],
    }).classes("w-full h-64")


def grafico_entregas(entregas_por_dia):
    dias = [d["dia"].strftime("%d/%m") for d in entregas_por_dia]
    return ui.echart({
        "tooltip": {"trigger": "axis"},
        "legend": {"bottom": 0, "textStyle": {"color": "#8A99AD"}},
        "grid": {"left": 30, "right": 10, "top": 20, "bottom": 50},
        "xAxis": {"type": "category", "data": dias, "axisLabel": {"color": "#8A99AD"}},
        "yAxis": {"type": "value", "minInterval": 1, "axisLabel": {"color": "#8A99AD"}},
        "series": [
            {"name": "Entregadas", "type": "line", "smooth": True, "areaStyle": {"opacity": 0.15},
             "itemStyle": {"color": "#2E7D5B"}, "data": [d["Entregado"] for d in entregas_por_dia]},
            {"name": "Rechazadas", "type": "line", "smooth": True,
             "itemStyle": {"color": "#C0392B"}, "data": [d["Rechazado"] for d in entregas_por_dia]},
        ],
    }).classes("w-full h-64")


def tarjeta_ruta(r):
    with ui.card().classes("lf-card p-4 w-full gap-2"):
        with ui.row().classes("w-full items-center justify-between no-wrap"):
            with ui.row().classes("items-center gap-2 no-wrap"):
                ui.icon("person_pin_circle", size="sm", color="primary")
                ui.label(r["conductor"]).classes("font-bold")
                ui.label(f"· {r['patente']}").classes("text-gray-500")
            layout.insignia(r["estado"])
        ui.linear_progress(value=r["avance"], show_value=False, size="10px",
                           color="positive" if r["estado"] == "En curso" else "info").classes("rounded")
        detalle = f"{r['hechas']} de {r['total']} paradas · {r['entregadas']} entregadas"
        if r["rechazadas"]:
            detalle += f" · {r['rechazadas']} rechazadas"
        detalle += f" · salida {r['inicio']}" if r["estado"] == "En curso" else f" · {r['fecha']}"
        ui.label(detalle).classes("text-sm text-gray-500")
        with ui.row().classes("gap-1 items-center w-full"):
            for p in r["paradas"]:
                color = {"Entregado": "positive", "Rechazado": "negative"}.get(p["resultado"], "grey-5")
                ui.badge(str(p["n"]), color=color).props("rounded").tooltip(
                    f"{p['orden']} · {p['cliente']} · {p['comuna']} · {p['resultado']}")
            ui.space()
            ui.label(f"≈ {r['km_estimados']} km").classes("text-xs text-gray-500")
            if r["maps_url"]:
                ui.button("Google Maps", icon="directions",
                          on_click=lambda u=r["maps_url"]: ui.navigate.to(u, new_tab=True)) \
                    .props("flat dense no-caps size=sm")


@ui.page("/")
def pagina_inicio():
    if not layout.acceso("/"):
        return
    with layout.marco("/", "Inicio", "Estado de la operación en tiempo casi real"):
        with ui.row().classes("w-full items-center gap-2"):
            hora = ui.label().classes("text-sm text-gray-500")
            ui.space()
            ui.button("Nueva orden", icon="add", on_click=lambda: ui.navigate.to("/ordenes?nueva=1")) \
                .props("unelevated no-caps")
            ui.button("Planificar ruta", icon="alt_route", on_click=lambda: ui.navigate.to("/rutas")) \
                .props("outline no-caps")
            if layout.app.storage.user.get("rol") == "Administrador":
                ui.button("Generar reporte", icon="picture_as_pdf", on_click=descargar_reporte) \
                    .props("unelevated no-caps color=secondary")
        estado = {"datos": None}

        @ui.refreshable
        def superior():
            datos = layout.cargar(db.resumen_inicio)
            estado["datos"] = datos
            if datos is None:
                return
            hora.set_text(f"{datos['empresa']} · actualizado a las {datetime.now():%H:%M:%S} "
                          f"(se refresca cada {SEGUNDOS_ACTUALIZACION} s)")
            v, c, o = datos["vehiculos"], datos["conductores"], datos["ordenes"]
            criticas = sum(a["nivel"] == "peligro" for a in datos["alertas"])
            entregadas = [x for x in o if x["estado"] == "Entregado"]
            a_tiempo = (f"{round(100 * sum(bool(x['a_tiempo']) for x in entregadas) / len(entregadas))} %"
                        if entregadas else "—")

            with ui.row().classes("w-full gap-4"):
                layout.kpi("local_shipping", "Vehículos disponibles",
                           f"{sum(x['estado'] == 'Disponible' for x in v)} / {len(v)}",
                           f"{sum(x['estado'] == 'En ruta' for x in v)} en ruta · "
                           f"{sum(x['estado'] == 'En mantención' for x in v)} en taller")
                layout.kpi("badge", "Conductores en ruta", sum(x["estado"] == "En ruta" for x in c),
                           f"{sum(x['estado'] != 'Inactivo' for x in c)} activos de {len(c)}", "#2E7D5B")
                layout.kpi("route", "Órdenes en ruta", sum(x["estado"] == "En ruta" for x in o),
                           f"{len(datos['rutas'])} rutas activas", "#3B6EA5")
                layout.kpi("schedule", "Entregas a tiempo", a_tiempo,
                           f"de {len(entregadas)} entregadas", "#2E7D5B")
                layout.kpi("pending_actions", "Por planificar", datos["por_planificar"],
                           "órdenes sin ruta asignada", layout.NARANJA)
                layout.kpi("notifications_active", "Alertas críticas", criticas,
                           f"{len(datos['alertas'])} alertas en total", "#C0392B")

            with ui.row().classes("w-full gap-5 items-stretch"):
                with layout.tarjeta("Seguimiento de rutas", "my_location").classes("flex-[3] min-w-[320px]"):
                    if not datos["rutas"]:
                        ui.label("No hay rutas planificadas ni en curso.").classes("text-gray-500")
                    for r in datos["rutas"]:
                        tarjeta_ruta(r)
                with layout.tarjeta("Alertas", "notifications_active").classes("flex-[2] min-w-[300px]"):
                    if not datos["alertas"]:
                        ui.label("Sin alertas: toda la flota está al día.").classes("text-gray-500")
                    for a in datos["alertas"][:6]:
                        with ui.row().classes("items-start gap-2 no-wrap"):
                            ui.icon(layout.ICONO_NIVEL[a["nivel"]], color=layout.COLOR_ESTADO[a["nivel"]])
                            with ui.column().classes("gap-0"):
                                ui.label(f"{a['sujeto']} · {a['categoria']}").classes("font-bold text-sm")
                                ui.label(a["mensaje"]).classes("text-sm text-gray-500")
                    if len(datos["alertas"]) > 6:
                        ui.button(f"Ver las {len(datos['alertas'])} alertas", icon="arrow_forward",
                                  on_click=lambda: ui.navigate.to("/alertas")).props("flat no-caps")

        superior()

        with layout.tarjeta("Mapa de rutas en vivo", "map"):
            base = layout.cargar(db.bodega) or {"direccion": "", "coord": reglas.COORD_COMUNA["Santiago"]}
            visor = mapa.MapaRutas(base)

            @ui.refreshable
            def leyenda():
                rutas = estado["datos"]["rutas"] if estado["datos"] else []
                visor.dibujar(rutas)
                mapa.leyenda(rutas)
            leyenda()

        @ui.refreshable
        def graficos():
            datos = estado["datos"]
            if datos is None:
                return
            entregas = layout.cargar(db.reporte, date.today() - timedelta(days=60), date.today())
            with ui.row().classes("w-full gap-5"):
                with layout.tarjeta("Órdenes por estado", "donut_large").classes("flex-1 min-w-[280px]"):
                    grafico_ordenes(datos["ordenes"])
                with layout.tarjeta("Flota por estado y nivel", "bar_chart").classes("flex-1 min-w-[280px]"):
                    grafico_flota(datos["vehiculos"])
                with layout.tarjeta("Entregas por día (60 días)", "show_chart").classes("flex-1 min-w-[280px]"):
                    if entregas and entregas["entregas_por_dia"]:
                        grafico_entregas(entregas["entregas_por_dia"])
                    else:
                        ui.label("Sin entregas en los últimos 60 días.").classes("text-gray-500")
        graficos()

        def refrescar():
            superior.refresh()
            leyenda.refresh()
            graficos.refresh()
        ui.timer(SEGUNDOS_ACTUALIZACION, refrescar)
