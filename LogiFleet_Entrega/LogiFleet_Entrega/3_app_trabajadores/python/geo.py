"""Ubicación aproximada y enlaces de navegación (gratis, sin claves).

La base no guarda latitud ni longitud: cada dirección se ubica en el centro
aproximado de su comuna (mismo criterio que el panel de administración).
"""
from math import asin, cos, radians, sin, sqrt
from urllib.parse import quote

COORD_COMUNA = {
    "Santiago": (-33.4489, -70.6693), "Maipú": (-33.5110, -70.7580), "Puente Alto": (-33.6117, -70.5758),
    "Las Condes": (-33.4080, -70.5670), "Pudahuel": (-33.4400, -70.7600), "San Bernardo": (-33.5920, -70.6990),
    "Quilicura": (-33.3600, -70.7300), "Valparaíso": (-33.0472, -71.6127), "Viña del Mar": (-33.0245, -71.5518),
    "Concepción": (-36.8270, -73.0503), "Rancagua": (-34.1708, -70.7444), "Talca": (-35.4264, -71.6554),
}


def coord_de(comuna, semilla=0):
    base = COORD_COMUNA.get(comuna)
    if base is None:
        return None
    return base[0] + ((semilla * 37) % 11 - 5) * 0.0025, base[1] + ((semilla * 53) % 11 - 5) * 0.0025


def comuna_de(direccion):
    """'Calle 123, Quilicura' -> 'Quilicura'."""
    return direccion.split(",")[-1].strip() if direccion and "," in direccion else ""


def haversine(a, b):
    lat1, lng1, lat2, lng2 = map(radians, (*a, *b))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lng2 - lng1) / 2) ** 2
    return 2 * 6371 * asin(sqrt(h))


def km_estimados(puntos):
    puntos = [p for p in puntos if p]
    return sum(haversine(puntos[i], puntos[i + 1]) for i in range(len(puntos) - 1))


def navegar_a(direccion):
    """Abre Google Maps (app o web) con la navegación hasta una dirección."""
    return f"https://www.google.com/maps/dir/?api=1&travelmode=driving&destination={quote(direccion + ', Chile')}"


def ruta_completa(origen, direcciones):
    """Enlace con toda la ruta: bodega -> paradas pendientes en orden (máx. 9 intermedias)."""
    if not direcciones:
        return None
    url = (f"https://www.google.com/maps/dir/?api=1&travelmode=driving&origin={quote((origen or '') + ', Chile')}"
           f"&destination={quote(direcciones[-1] + ', Chile')}")
    if len(direcciones) > 1:
        url += "&waypoints=" + quote("|".join(d + ", Chile" for d in direcciones[:-1][:9]))
    return url
