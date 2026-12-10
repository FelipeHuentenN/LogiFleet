"""Página "Mi ruta" (/mi_ruta): iniciar la ruta, registrar entregas/rechazos y finalizarla."""
from nicegui import ui

import componentes
import db
import geo

# Motivos de rechazo más comunes (un toque). "Otro" permite escribir uno propio.
MOTIVOS_RECHAZO = ["Cliente ausente", "Dirección incorrecta", "Producto no corresponde", "Producto dañado",
                   "Cliente rechaza el pedido", "Otro"]

# Chequeo del vehículo antes de salir: todos deben marcarse para iniciar la ruta
CHEQUEO = ["Luces y señalizadores funcionan", "Neumáticos en buen estado", "Documentos del vehículo a bordo",
           "Carga revisada y asegurada"]


@ui.page('/mi_ruta')
def pagina_mi_ruta():
    sesion = componentes.requerir_sesion()
    if sesion is None:
        return
    componentes.encabezado("/mi_ruta")

    # Datos desde MySQL (ver db.py)
    ruta = db.obtener_ruta_actual(sesion["conductor_id"])
    paradas = db.listar_paradas(ruta["id"]) if ruta else []
    pendientes = sum(p["resultado"] == "Pendiente" for p in paradas)
    siguiente = next((p for p in paradas if p["resultado"] == "Pendiente"), None)

    # ------------------------------------------------------------------
    # Diálogos (se crean una vez y se abren al pulsar un botón)
    # ------------------------------------------------------------------
    seleccion = {"parada": None, "motivo": None}

    # Chequeo previo e inicio de la ruta
    with ui.dialog() as dialogo_inicio, ui.card().classes("lf-card w-full max-w-sm p-5 gap-3"):
        ui.label("Antes de salir").classes("text-lg font-bold")
        ui.label("Confirma el chequeo del vehículo para iniciar la ruta.").classes("text-sm text-gray-500")
        casillas = [ui.checkbox(texto) for texto in CHEQUEO]
        if ruta:
            ui.label(f"Se registrará como km inicial el odómetro actual: {ruta['odometro']:,} km".replace(",", ".")) \
                .classes("text-xs text-gray-500")
        with ui.row().classes("w-full justify-end"):
            ui.button("Cancelar", on_click=dialogo_inicio.close).props("flat no-caps")
            ui.button("Iniciar ruta", icon="play_arrow", on_click=lambda: iniciar()).props("unelevated no-caps")

    # Rechazo con motivos rápidos
    with ui.dialog() as dialogo_rechazo, ui.card().classes("lf-card w-full max-w-sm p-5 gap-3"):
        titulo_rechazo = ui.label("No entregado").classes("text-lg font-bold")
        ui.label("¿Qué pasó?").classes("text-sm text-gray-500")

        def elegir_motivo(m):
            seleccion["motivo"] = m
            opciones_motivo.refresh()
            detalle.set_visibility(m == "Otro")

        @ui.refreshable
        def opciones_motivo():
            with ui.row().classes("w-full gap-2"):
                for m in MOTIVOS_RECHAZO:
                    elegido = seleccion["motivo"] == m
                    ui.button(m, on_click=lambda m=m: elegir_motivo(m)) \
                        .props(f"{'unelevated' if elegido else 'outline'} no-caps rounded dense "
                               f"color={'negative' if elegido else 'grey-7'}")
        opciones_motivo()
        detalle = ui.input("Describe el motivo").props("outlined maxlength=80 counter").classes("w-full")
        detalle.set_visibility(False)
        with ui.row().classes("w-full justify-end"):
            ui.button("Cancelar", on_click=dialogo_rechazo.close).props("flat no-caps")
            ui.button("Confirmar", icon="report", color="negative", on_click=lambda: confirmar_rechazo()) \
                .props("unelevated no-caps")

    # Fin de ruta con kilometraje
    with ui.dialog() as dialogo_fin, ui.card().classes("lf-card w-full max-w-sm p-5 gap-3"):
        ui.label("Finalizar ruta").classes("text-lg font-bold")
        km_inicial = int(ruta["km_inicial"] or ruta["odometro"]) if ruta else 0
        ui.label(f"Km inicial: {km_inicial:,}".replace(",", ".")).classes("text-sm text-gray-500")
        km_final = ui.number("Kilometraje final del vehículo", value=ruta["odometro"] if ruta else 0,
                             min=0, step=1, format="%.0f").props("outlined").classes("w-full")
        recorrido = ui.label().classes("text-sm")

        def mostrar_recorrido():
            if km_final.value is None:
                recorrido.set_text("")
                return
            diferencia = int(km_final.value) - km_inicial
            recorrido.set_text(f"Recorrido: {diferencia:,} km".replace(",", ".") if diferencia >= 0
                               else "El kilometraje final no puede ser menor al inicial")
            recorrido.classes(replace="text-sm " + ("text-gray-600" if diferencia >= 0 else "text-negative"))
        km_final.on_value_change(lambda _: mostrar_recorrido())
        mostrar_recorrido()
        with ui.row().classes("w-full justify-end"):
            ui.button("Cancelar", on_click=dialogo_fin.close).props("flat no-caps")
            ui.button("Finalizar", icon="flag", on_click=lambda: confirmar_fin()).props("unelevated no-caps")

    # ------------------------------------------------------------------
    # Acciones (llaman a db.py; componentes.ejecutar muestra el resultado y recarga)
    # ------------------------------------------------------------------
    def iniciar():
        if not all(c.value for c in casillas):
            ui.notify("Marca todos los puntos del chequeo antes de salir.", type="warning")
            return
        if componentes.ejecutar(lambda: db.iniciar_ruta(ruta["id"], sesion["conductor_id"], sesion["usuario_id"]),
                                "Ruta iniciada. ¡Buen viaje!"):
            dialogo_inicio.close()

    def entregar(parada):
        componentes.ejecutar(
            lambda: db.registrar_entrega(parada["id"], sesion["conductor_id"], sesion["usuario_id"], True),
            f"Entrega {parada['orden']} registrada.")

    def abrir_rechazo(parada):
        seleccion.update(parada=parada, motivo=None)
        titulo_rechazo.set_text(f"No entregado · {parada['orden']}")
        detalle.set_value("")
        detalle.set_visibility(False)
        opciones_motivo.refresh()
        dialogo_rechazo.open()

    def confirmar_rechazo():
        if seleccion["parada"] is None:
            dialogo_rechazo.close()
            return
        if not seleccion["motivo"]:
            ui.notify("Elige un motivo.", type="warning")
            return
        texto = detalle.value if seleccion["motivo"] == "Otro" else seleccion["motivo"]
        parada = seleccion["parada"]
        if componentes.ejecutar(
                lambda: db.registrar_entrega(parada["id"], sesion["conductor_id"], sesion["usuario_id"], False, texto),
                f"Rechazo de {parada['orden']} registrado."):
            dialogo_rechazo.close()

    def confirmar_fin():
        if km_final.value is None:
            ui.notify("Ingresa el kilometraje final.", type="warning")
            return
        if componentes.ejecutar(lambda: db.finalizar_ruta(ruta["id"], sesion["conductor_id"], km_final.value),
                                "Ruta finalizada. ¡Buen trabajo!"):
            dialogo_fin.close()

    # ------------------------------------------------------------------
    # Contenido de la página
    # ------------------------------------------------------------------
    with componentes.contenedor():
        ui.label("Mi ruta").classes("text-2xl font-bold")

        if ruta is None:
            with ui.card().classes("lf-card w-full items-center p-6 gap-2"):
                ui.icon("event_available", size="3rem", color="grey")
                ui.label("No tienes una ruta asignada.").classes("text-gray-500")
            return

        # Resumen de la ruta
        with ui.element("div").classes("lf-hero w-full p-5"):
            with ui.row().classes("w-full items-center justify-between no-wrap"):
                with ui.column().classes("gap-0"):
                    ui.label(f"{ruta['patente']} · {ruta['modelo']}").classes("font-bold")
                    ui.label(f"Ruta del {ruta['fecha']}" + (f" · salida {ruta['inicio']}" if ruta["inicio"] != "—" else ""))\
                        .classes("text-sm opacity-80")
                componentes.chip(ruta["estado"])
            hechas = len(paradas) - pendientes
            ui.linear_progress(value=hechas / len(paradas) if paradas else 0, show_value=False, size="10px",
                               color="orange").props("track-color=grey-8").classes("rounded mt-3")
            ui.label(f"{hechas} de {len(paradas)} paradas registradas").classes("text-xs opacity-80 mt-1")

        with ui.row().classes("w-full gap-2 no-wrap"):
            if ruta["estado"] == "Planificada":
                ui.button("Iniciar ruta", icon="play_arrow", on_click=dialogo_inicio.open) \
                    .props("unelevated no-caps size=lg").classes("flex-1")
            pendientes_dir = [p["direccion"] for p in paradas if p["resultado"] == "Pendiente"]
            enlace = geo.ruta_completa(db.obtener_direccion_base(sesion["empresa_id"]), pendientes_dir)
            if enlace:
                ui.button("Ruta en Google Maps", icon="directions",
                          on_click=lambda: ui.navigate.to(enlace, new_tab=True)).props("outline no-caps").classes("flex-1")

        # Paradas en el orden de visita
        for p in paradas:
            actual = siguiente is not None and p["id"] == siguiente["id"] and ruta["estado"] == "En curso"
            borde = {"Entregado": "#2E7D32", "Rechazado": "#C62828"}.get(p["resultado"],
                                                                         componentes.NARANJA if actual else "#BDBDBD")
            with ui.card().classes("lf-card w-full p-4 gap-2").style(f"border-left:5px solid {borde}"):
                with ui.row().classes("w-full items-center justify-between no-wrap"):
                    with ui.row().classes("items-center gap-2 no-wrap"):
                        ui.badge(str(p["secuencia"]), color="primary").props("rounded")
                        ui.label(p["orden"]).classes("font-bold")
                        if actual:
                            ui.badge("Siguiente", color="secondary").props("rounded")
                    componentes.chip(p["resultado"])

                ui.label(p["cliente"]).classes("text-lg font-bold")
                with ui.row().classes("items-center gap-1 no-wrap"):
                    ui.icon("place", color="primary")
                    ui.label(p["direccion"])
                if p["referencia"]:
                    ui.label(f"Referencia: {p['referencia']}").classes("text-sm text-gray-500")
                if p["observaciones"]:
                    ui.label(f"Nota: {p['observaciones']}").classes("text-sm text-orange-8")
                with ui.expansion(f"{len(p['productos'])} producto(s) · prioridad {p['prioridad']}", icon="inventory_2") \
                        .classes("w-full text-sm"):
                    for producto in p["productos"]:
                        ui.label(f"• {producto}").classes("text-sm")

                # Resultado ya registrado
                if p["resultado"] == "Entregado":
                    ui.label(f"Entregado a las {p['hora_entrega']}").classes("text-sm text-positive")
                elif p["resultado"] == "Rechazado":
                    ui.label(f"No entregado a las {p['hora_entrega']}: {p['motivo_rechazo'] or 'sin motivo'}") \
                        .classes("text-sm text-negative")
                else:
                    with ui.row().classes("w-full gap-2 no-wrap"):
                        ui.button("Navegar", icon="navigation",
                                  on_click=lambda d=p["direccion"]: ui.navigate.to(geo.navegar_a(d), new_tab=True)) \
                            .props("flat dense no-caps")
                        if p["telefono"]:
                            ui.button("Llamar", icon="call", on_click=lambda t=p["telefono"]: ui.navigate.to(f"tel:{t}")) \
                                .props("flat dense no-caps")

                # Botones solo si la ruta está en curso y la parada sigue pendiente
                if ruta["estado"] == "En curso" and p["resultado"] == "Pendiente":
                    with ui.row().classes("w-full gap-2 no-wrap"):
                        ui.button("Entregado", icon="check", color="positive",
                                  on_click=lambda p=p: entregar(p)).props("unelevated no-caps").classes("flex-1")
                        ui.button("No entregado", icon="close", color="negative",
                                  on_click=lambda p=p: abrir_rechazo(p)).props("outline no-caps").classes("flex-1")

        # Cierre de la ruta: solo disponible cuando no quedan paradas pendientes
        if ruta["estado"] == "En curso":
            boton_fin = ui.button("Finalizar ruta", icon="flag", on_click=dialogo_fin.open) \
                .props("unelevated no-caps size=lg").classes("w-full")
            if pendientes:
                boton_fin.disable()
                ui.label("Registra todas las paradas para poder finalizar la ruta.").classes("text-xs text-gray-500")
