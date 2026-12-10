"""Inicio y cierre de sesión del panel (RF-24): solo administradores y despachadores."""
from nicegui import app, ui

import db
import layout
import seguridad


@ui.page("/login")
def pagina_login(siguiente: str = "/"):
    ui.colors(primary=layout.AZUL, secondary=layout.NARANJA, accent=layout.NARANJA)
    ui.add_head_html(layout._CSS)
    if app.storage.user.get("oscuro"):
        ui.dark_mode().enable()
    if seguridad.sesion_valida(app.storage.user):
        ui.navigate.to("/")
        return
    destino = siguiente if siguiente.startswith("/") and not siguiente.startswith("//") else "/"

    def ingresar():
        correo = (email.value or "").strip()
        if not correo or not clave.value:
            ui.notify("Ingresa tu correo y tu clave.", type="warning")
            return
        espera = seguridad.esta_bloqueado(correo)
        if espera:
            ui.notify(f"Demasiados intentos. Intenta de nuevo en {espera // 60 + 1} min.", type="negative")
            return
        try:
            usuario = db.autenticar_panel(correo, clave.value)
        except db.pymysql.MySQLError:
            ui.notify("No se pudo conectar con la base de datos. Revisa la clave de MySQL.", type="negative")
            return
        if usuario is None:
            quedan = seguridad.registrar_fallo(correo)
            ui.notify("Correo o clave incorrectos." + (f" Te quedan {quedan} intentos." if quedan else
                                                     " Correo bloqueado por 5 minutos."), type="negative")
            clave.value = ""
            return
        seguridad.limpiar_intentos(correo)
        seguridad.iniciar_sesion(app.storage.user, usuario)
        ui.navigate.to(destino if destino in layout.PERMISOS[usuario["rol"]] else "/")

    # Mismo diseño que el inicio de sesión de la app de conductores
    with ui.column().classes("w-full min-h-screen items-center justify-center p-6 gap-6"):
        with ui.column().classes("items-center gap-1"):
            with ui.element("div").classes("rounded-3xl p-4").style(f"background:{layout.AZUL}"):
                ui.icon("local_shipping", size="3rem").style(f"color:{layout.NARANJA}")
            ui.label("LogiFleet").classes("text-3xl font-bold")
            ui.label("Panel de administración").classes("text-gray-500")

        with ui.card().classes("lf-card w-full max-w-sm p-6 gap-4"):
            email = ui.input("Correo").props("outlined type=email autofocus").classes("w-full")
            with email.add_slot("prepend"):
                ui.icon("mail")
            clave = ui.input("Clave", password=True, password_toggle_button=True).props("outlined").classes("w-full")
            with clave.add_slot("prepend"):
                ui.icon("lock")
            ui.button("Ingresar", icon="login", on_click=ingresar).props("unelevated no-caps size=lg").classes("w-full")

            # Enter en cualquiera de los campos equivale a pulsar el botón
            email.on("keydown.enter", ingresar)
            clave.on("keydown.enter", ingresar)
        ui.label("Solo administradores y despachadores. 5 claves incorrectas bloquean el acceso por 5 minutos.") \
            .classes("text-xs text-gray-500 text-center max-w-sm")


@ui.page("/salir")
def pagina_salir():
    seguridad.cerrar_sesion(app.storage.user)
    ui.navigate.to("/login")
