"""Mapa de rutas con OpenStreetMap (Leaflet): gratis y sin claves.

Cada ruta activa se dibuja con un color: una línea desde la bodega por sus
paradas en orden, y un círculo por parada (verde = entregada, rojo = rechazada,
gris = pendiente). La base no guarda coordenadas, así que cada parada se ubica
en el centro aproximado de su comuna (reglas.COORD_COMUNA).
"""
from nicegui import ui

import reglas

COLORES_RUTA = ["#1F3A5F", "#E0913A", "#7B1FA2", "#00897B", "#C2185B", "#5D4037"]
COLOR_PARADA = {"Entregado": "#2E7D32", "Rechazado": "#C62828", "Pendiente": "#9E9E9E"}


class MapaRutas:
    """Mapa que se crea una vez y solo redibuja sus capas (no parpadea al refrescar)."""

    def __init__(self, base, alto="h-96"):
        self.base = base
        self.capas = []
        self.mapa = ui.leaflet(center=base["coord"], zoom=10).classes(f"w-full {alto} rounded-xl")
        self.mapa.generic_layer(name="marker", args=[list(base["coord"]), {"title": f"Bodega: {base['direccion']}"}])

    def dibujar(self, rutas):
        for capa in self.capas:
            self.mapa.remove_layer(capa)
        self.capas = []
        for i, r in enumerate(rutas):
            color = COLORES_RUTA[i % len(COLORES_RUTA)]
            puntos = [list(self.base["coord"])] + [list(p["coord"]) for p in r["paradas"] if p["coord"]]
            if len(puntos) > 1:
                self.capas.append(self.mapa.generic_layer(name="polyline", args=[puntos, {
                    "color": color, "weight": 4, "opacity": 0.75,
                    "dashArray": None if r["estado"] == "En curso" else "8 8"}]))
            for p in r["paradas"]:
                if p["coord"]:
                    self.capas.append(self.mapa.generic_layer(name="circleMarker", args=[list(p["coord"]), {
                        "radius": 9, "color": color, "weight": 3, "fillOpacity": 0.95,
                        "fillColor": COLOR_PARADA.get(p["resultado"], "#9E9E9E")}]))


def leyenda(rutas):
    """Explica colores y formas debajo del mapa."""
    with ui.row().classes("w-full items-center gap-4 text-xs text-gray-500"):
        for i, r in enumerate(rutas):
            with ui.row().classes("items-center gap-1 no-wrap"):
                ui.element("div").classes("w-4 h-1 rounded").style(f"background:{COLORES_RUTA[i % len(COLORES_RUTA)]}")
                ui.label(f"Ruta {r['id']} · {r['conductor']} · ≈ {r['km_estimados']} km")
        for texto, color in COLOR_PARADA.items():
            with ui.row().classes("items-center gap-1 no-wrap"):
                ui.element("div").classes("w-3 h-3 rounded-full").style(f"background:{color}")
                ui.label(texto)
        ui.label("Línea punteada: planificada · continua: en curso · ubicación aproximada por comuna")


def coordenada_media(rutas, base):
    puntos = [p["coord"] for r in rutas for p in r["paradas"] if p["coord"]] + [base["coord"]]
    return (sum(p[0] for p in puntos) / len(puntos), sum(p[1] for p in puntos) / len(puntos))


__all__ = ["MapaRutas", "leyenda", "coordenada_media", "reglas"]
