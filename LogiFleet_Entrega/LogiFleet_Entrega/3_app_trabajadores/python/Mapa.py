"""Página "Mapa" (/mapa): recorrido de la ruta sobre un mapa de Google.

Dos APIs de Google trabajan juntas, cada una con su propia clave:
  - Routes API (servidor, google_routes.py): calcula el recorrido, la distancia y el tiempo.
  - Maps JavaScript API (navegador, esta página): dibuja el mapa, el trazado y las paradas.

Variables de entorno:
    LOGIFLEET_GOOGLE_ROUTES_KEY  clave de servidor (Routes API)
    LOGIFLEET_GOOGLE_MAPS_KEY    clave de navegador (Maps JavaScript API),
                                 restringida por "referente HTTP" a la dirección de la app.
"""
import json
import os

from nicegui import ui

import componentes
import db
import geo
import google_routes

# Color de cada parada en el mapa según su resultado
COLOR_MARCADOR = {"Entregado": "#2E7D32", "Pendiente": "#E0913A", "Rechazado": "#C62828"}

# JavaScript que dibuja el mapa. Recibe los datos ya calculados por el servidor (variable DATOS).
SCRIPT_MAPA = """
const D = %s;
const contenedor = document.getElementById('mapa-google');
if (typeof google === 'undefined' || !google.maps) {
    contenedor.innerText = 'No se pudo cargar Google Maps. Revisa la clave LOGIFLEET_GOOGLE_MAPS_KEY y tu conexión.';
} else {
    const mapa = new google.maps.Map(contenedor, {
        center: D.puntos[0], zoom: 12, mapTypeControl: false, streetViewControl: false,
    });
    const limites = new google.maps.LatLngBounds();

    // Trazado de la ruta: Google lo entrega codificado y la librería "geometry" lo decodifica
    const camino = google.maps.geometry.encoding.decodePath(D.polyline);
    new google.maps.Polyline({path: camino, map: mapa, strokeColor: '#1F3A5F', strokeWeight: 5, strokeOpacity: 0.85});
    camino.forEach(p => limites.extend(p));

    // Punto 0 = base de la empresa; punto k = parada k (numerada y coloreada por resultado)
    D.puntos.forEach((punto, i) => {
        const info = new google.maps.InfoWindow({content: D.etiquetas[i]});
        const marcador = new google.maps.Marker({
            position: punto, map: mapa, title: D.titulos[i],
            label: {text: i === 0 ? 'B' : String(i), color: '#ffffff', fontWeight: 'bold'},
            icon: {path: google.maps.SymbolPath.CIRCLE, scale: 14, fillColor: D.colores[i],
                   fillOpacity: 1, strokeColor: '#ffffff', strokeWeight: 2},
        });
        marcador.addListener('click', () => info.open(mapa, marcador));
        limites.extend(punto);
    });
    mapa.fitBounds(limites);   // encuadra todo el recorrido
}
"""


def mapa_libre(base, paradas):
    """Mapa gratis con OpenStreetMap (sin claves): bodega, recorrido y paradas por color."""
    origen = geo.coord_de(geo.comuna_de(base)) or geo.COORD_COMUNA["Santiago"]
    puntos = [geo.coord_de(p["comuna"], p["id"]) for p in paradas]
    mapa = ui.leaflet(center=origen, zoom=10).classes("w-full rounded-xl").style("height: 380px")
    mapa.generic_layer(name="marker", args=[list(origen), {"title": f"Bodega: {base}"}])
    recorrido = [list(origen)] + [list(p) for p in puntos if p]
    if len(recorrido) > 1:
        mapa.generic_layer(name="polyline", args=[recorrido, {"color": "#1F3A5F", "weight": 5, "opacity": 0.8}])
    for p, punto in zip(paradas, puntos):
        if punto:
            mapa.generic_layer(name="circleMarker", args=[list(punto), {
                "radius": 11, "color": "#ffffff", "weight": 2, "fillOpacity": 1,
                "fillColor": COLOR_MARCADOR.get(p["resultado"], "#6b7280")}])
    km = geo.km_estimados([origen] + puntos)
    ui.label(f"≈ {round(km)} km en línea recta · ubicación aproximada por comuna · "
             "verde entregada, naranja pendiente, rojo no entregada").classes("text-xs text-gray-500")


@ui.page('/mapa')
async def pagina_mapa():
    sesion = componentes.requerir_sesion()
    if sesion is None:
        return
    componentes.encabezado("/mapa")

    # Datos desde MySQL (ver db.py)
    ruta = db.obtener_ruta_actual(sesion["conductor_id"])
    paradas = db.listar_paradas(ruta["id"]) if ruta else []
    base = db.obtener_direccion_base(sesion["empresa_id"])

    with componentes.contenedor():
        ui.label("Mapa de la ruta").classes("text-2xl font-bold")

        if ruta is None or not paradas:
            with ui.card().classes("lf-card w-full items-center p-6 gap-2"):
                ui.icon("map", size="3rem", color="grey")
                ui.label("No tienes una ruta con paradas para mostrar.").classes("text-gray-500")
            return

        clave_mapa = os.getenv("LOGIFLEET_GOOGLE_MAPS_KEY")
        resultado = None

        # 1) Con claves de Google: recorrido real con Routes API (opcional)
        if os.getenv("LOGIFLEET_GOOGLE_ROUTES_KEY") and clave_mapa:
            try:
                from nicegui import run
                resultado = await run.io_bound(google_routes.calcular_ruta, base, [p["direccion"] for p in paradas])
            except google_routes.RutaNoDisponible:
                resultado = None

        if resultado:
            with ui.row().classes("w-full gap-3 no-wrap"):
                with ui.card().classes("lf-card flex-1 p-3"):
                    ui.label("Distancia total").classes("text-xs text-gray-500")
                    ui.label(resultado["distancia"]).classes("text-xl font-bold")
                with ui.card().classes("lf-card flex-1 p-3"):
                    ui.label("Tiempo estimado").classes("text-xs text-gray-500")
                    ui.label(resultado["duracion"]).classes("text-xl font-bold")
            ui.add_head_html(
                f'<script src="https://maps.googleapis.com/maps/api/js?key={clave_mapa}&libraries=geometry"></script>')
            ui.element("div").props("id=mapa-google").classes("w-full rounded-xl").style("height: 380px")
            datos = {
                "polyline": resultado["polyline"],
                "puntos": resultado["puntos"],
                "colores": ["#1F3A5F"] + [COLOR_MARCADOR.get(p["resultado"], "#6b7280") for p in paradas],
                "titulos": ["Base"] + [f"Parada {p['secuencia']}" for p in paradas],
                "etiquetas": ["<b>Base de la empresa</b><br>" + (base or "")] + [
                    f"<b>Parada {p['secuencia']}: {p['cliente']}</b><br>{p['direccion']}<br>{p['resultado']}"
                    for p in paradas],
            }
            await ui.context.client.connected()
            # json.dumps evita que un nombre con comillas rompa el JavaScript
            ui.run_javascript(SCRIPT_MAPA % json.dumps(datos))
        else:
            # 2) Sin claves: mapa gratuito con OpenStreetMap
            mapa_libre(base, paradas)

        pendientes = [p["direccion"] for p in paradas if p["resultado"] == "Pendiente"]
        enlace = geo.ruta_completa(base, pendientes)
        if enlace:
            ui.button("Navegar las paradas pendientes en Google Maps", icon="directions",
                      on_click=lambda: ui.navigate.to(enlace, new_tab=True)).props("unelevated no-caps").classes("w-full")

        # 3) Lista de paradas con enlace para navegar con la app de Google Maps (gratis, sin clave)
        ui.label("Paradas").classes("text-lg font-bold")
        for i, p in enumerate(paradas):
            with ui.card().classes("lf-card w-full p-3 gap-1"):
                with ui.row().classes("w-full items-center justify-between no-wrap"):
                    with ui.row().classes("items-center gap-2 no-wrap"):
                        ui.badge(str(p["secuencia"])).props("rounded") \
                            .style(f"background:{COLOR_MARCADOR.get(p['resultado'], '#6b7280')}")
                        ui.label(p["cliente"]).classes("font-bold")
                    componentes.chip(p["resultado"])
                ui.label(p["direccion"]).classes("text-sm text-gray-600")
                if resultado and i < len(resultado["tramos"]):
                    t = resultado["tramos"][i]
                    ui.label(f"Tramo: {t['distancia']} · {t['duracion']}").classes("text-xs text-gray-500")
                if p["resultado"] == "Pendiente":
                    ui.button("Navegar", icon="navigation",
                              on_click=lambda d=p["direccion"]: ui.navigate.to(geo.navegar_a(d), new_tab=True)) \
                        .props("flat dense no-caps")
