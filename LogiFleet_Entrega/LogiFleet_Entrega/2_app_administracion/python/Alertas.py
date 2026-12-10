"""Alertas (RF-14 / RN-04): mantenciones, documentos y licencias, calculadas en vivo."""
from nicegui import ui

import db
import layout

ICONO_CATEGORIA = {"Mantención": "build", "Documento": "description", "Licencia": "badge"}


@ui.page("/alertas")
def pagina_alertas():
    if not layout.acceso("/alertas"):
        return
    with layout.marco("/alertas", "Alertas", "Se recalculan con los datos actuales cada vez que abres la página"):
        alertas = layout.cargar(db.listar_alertas)
        if alertas is None:
            return
        with ui.row().classes("w-full gap-4"):
            layout.kpi("error", "Críticas", sum(a["nivel"] == "peligro" for a in alertas), color="#C0392B")
            layout.kpi("warning", "Advertencias", sum(a["nivel"] == "advertencia" for a in alertas),
                       color=layout.NARANJA)
            for cat in ICONO_CATEGORIA:
                layout.kpi(ICONO_CATEGORIA[cat], cat, sum(a["categoria"] == cat for a in alertas))

        filtro = ui.toggle(["Todas", "Críticas", "Advertencias"], value="Todas")

        @ui.refreshable
        def lista():
            elegidas = [a for a in alertas if filtro.value == "Todas"
                        or (filtro.value == "Críticas") == (a["nivel"] == "peligro")]
            with layout.tarjeta():
                if not elegidas:
                    ui.label("No hay alertas en esta categoría.").classes("text-gray-500")
                for a in elegidas:
                    with ui.row().classes("w-full items-center gap-4 py-2 no-wrap"):
                        ui.icon(ICONO_CATEGORIA[a["categoria"]], size="md", color=layout.COLOR_ESTADO[a["nivel"]])
                        with ui.column().classes("gap-0 flex-1"):
                            ui.label(f"{a['sujeto']} · {a['categoria']}").classes("font-bold")
                            ui.label(a["mensaje"]).classes("text-sm text-gray-500")
                        layout.nivel(a["nivel"])
                        if a["id_vehiculo"]:
                            ui.button("Ver vehículo", icon="arrow_forward",
                                      on_click=lambda a=a: ui.navigate.to(f"/vehiculos?vehiculo={a['id_vehiculo']}")) \
                                .props("flat dense no-caps")
                        else:
                            ui.button("Ver conductor", icon="arrow_forward",
                                      on_click=lambda: ui.navigate.to("/trabajadores")).props("flat dense no-caps")
                    ui.separator()
        lista()
        filtro.on_value_change(lambda _: lista.refresh())
        with ui.expansion("¿Cómo se calcula el nivel?", icon="help").classes("w-full"):
            ui.markdown(
                "- **Peligro**: faltan menos de 500 km para la mantención, la fecha ya pasó, "
                "o un documento o licencia está vencido.\n"
                "- **Advertencia**: faltan entre 500 y 1.500 km, faltan 15 días o menos, o un documento o "
                "licencia vence en los próximos 30 días.\n"
                "- Al registrar una mantención, su plan se reinicia y la alerta desaparece."
            )
