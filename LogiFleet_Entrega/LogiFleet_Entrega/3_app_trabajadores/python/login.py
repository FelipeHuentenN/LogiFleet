"""Punto de entrada de la app de trabajadores de LogiFleet.

Se inicia con:  python login.py   (queda en http://localhost:8081)

Contiene la pantalla de acceso (/login), el cierre de sesión (/salir) y el
arranque del servidor. Las demás páginas viven en sus propios archivos y se
registran al importarlas (igual que en la app de administración).
"""
import os

import pymysql
from nicegui import app, ui

# Cada módulo define su página con @ui.page; basta con importarlos para registrarlas.
import Combustible  # noqa: F401  -> /combustible
import Inicio  # noqa: F401       -> /
import Mapa  # noqa: F401         -> /mapa
import Mi_ruta  # noqa: F401      -> /mi_ruta
import componentes
import db
import seguridad


@ui.page('/login')
def pagina_login():
    componentes.estilos()

    # Si ya hay sesión iniciada no se muestra el formulario
    if seguridad.sesion_valida(app.storage.user):
        ui.navigate.to("/")
        return

    def ingresar():
        """Valida las credenciales y guarda la sesión del trabajador."""
        correo = (email.value or "").strip()
        if not correo or not clave.value:
            ui.notify("Ingresa tu correo y tu clave.", type="warning")
            return
        espera = seguridad.esta_bloqueado(correo)
        if espera:
            ui.notify(f"Demasiados intentos. Intenta de nuevo en {espera // 60 + 1} min.", type="negative")
            return
        try:
            trabajador = db.autenticar(correo, clave.value)
        except pymysql.MySQLError:
            ui.notify("No se pudo conectar con la base de datos.", type="negative")
            return
        if trabajador is None:
            quedan = seguridad.registrar_fallo(correo)
            ui.notify("Correo o clave incorrectos." + (f" Te quedan {quedan} intentos." if quedan else
                                                     " Correo bloqueado por 5 minutos."), type="negative")
            clave.value = ""
            return
        # Sesión: token aleatorio y solo los datos necesarios, nunca la clave
        seguridad.limpiar_intentos(correo)
        seguridad.iniciar_sesion(app.storage.user, trabajador)
        ui.navigate.to("/")

    with ui.column().classes("w-full min-h-screen items-center justify-center p-6 gap-6"):
        with ui.column().classes("items-center gap-1"):
            with ui.element("div").classes("rounded-3xl p-4").style(f"background:{componentes.AZUL}"):
                ui.icon("local_shipping", size="3rem").style(f"color:{componentes.NARANJA}")
            ui.label("LogiFleet").classes("text-3xl font-bold")
            ui.label("App de conductores").classes("text-gray-500")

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
        ui.label("Solo conductores activos. 5 claves incorrectas bloquean el acceso por 5 minutos.") \
            .classes("text-xs text-gray-500 text-center max-w-sm")


@ui.page('/salir')
def pagina_salir():
    """Cierra la sesión y vuelve al login."""
    seguridad.cerrar_sesion(app.storage.user)
    ui.navigate.to("/login")


if __name__ in {"__main__", "__mp_main__"}:
    ui.run(
        title="LogiFleet · Conductores",
        port=int(os.getenv("LOGIFLEET_PORT", "8081")),   # 8081 para no chocar con la app de administración (8080)
        language="es",
        favicon="🚚",
        # Clave con la que se firman las cookies de sesión. Cámbiala en producción.
        storage_secret=os.getenv("LOGIFLEET_STORAGE_SECRET", "cambiar-esta-clave-en-produccion"),
    )
