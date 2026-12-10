"""Cálculo de rutas con Google Routes API (computeRoutes).

Este módulo NO tiene interfaz: solo recibe direcciones y devuelve la ruta calculada.
La página que la dibuja es Mapa.py.

Configuración (variable de entorno):

    LOGIFLEET_GOOGLE_ROUTES_KEY   clave de API de servidor con "Routes API" habilitada.
                                  Nunca se envía al navegador. Se recomienda restringirla por IP.

Decisiones para mantener el costo bajo (importante en una PYME):
  - Se usa TRAFFIC_UNAWARE (sin tráfico en vivo) y NO se optimiza el orden de las paradas:
    así la consulta queda en el nivel más económico de Routes API. El orden de las paradas
    es el que ya definió el despachador en la tabla parada_ruta.
  - Solo se piden los campos necesarios (X-Goog-FieldMask). Google cobra según los campos pedidos.
  - La ruta se calcula UNA vez por visita a la página del mapa (no en Inicio ni en Mi ruta).
  - No se guarda el resultado en base de datos ni en caché: los términos de Google restringen
    almacenar contenido de Routes más allá de coordenadas por un tiempo limitado.
"""
import os

import httpx

URL_COMPUTE_ROUTES = "https://routes.googleapis.com/directions/v2:computeRoutes"

# Solo los campos que usa la app (distancia, duración, trazado y ubicación de cada tramo)
CAMPOS = ",".join([
    "routes.distanceMeters",
    "routes.duration",
    "routes.polyline.encodedPolyline",
    "routes.legs.distanceMeters",
    "routes.legs.duration",
    "routes.legs.startLocation",
    "routes.legs.endLocation",
])

# Google permite hasta 25 paradas intermedias por consulta
MAX_INTERMEDIAS = 25


class RutaNoDisponible(Exception):
    """No se pudo calcular la ruta; el mensaje está pensado para mostrarse al usuario."""


def clave_configurada():
    return bool(os.getenv("LOGIFLEET_GOOGLE_ROUTES_KEY"))


def _waypoint(direccion):
    """Un punto de la ruta como dirección de texto (Google la geocodifica por nosotros).

    Se agrega ", Chile" para evitar confusiones con calles homónimas de otros países.
    Así no hace falta guardar latitud/longitud en la base de datos.
    """
    return {"address": f"{direccion}, Chile"}


def _formato_duracion(segundos):
    """3725 -> '1 h 2 min'."""
    minutos = round(segundos / 60)
    horas, minutos = divmod(minutos, 60)
    return f"{horas} h {minutos} min" if horas else f"{minutos} min"


def _formato_distancia(metros):
    return f"{metros / 1000:.1f} km".replace(".", ",")


def calcular_ruta(base, direcciones):
    """Calcula el recorrido base -> parada 1 -> parada 2 -> ... -> última parada.

    base:        dirección de salida (la de la empresa).
    direcciones: direcciones de las paradas, en el orden de visita.

    Devuelve un diccionario:
        polyline  trazado codificado (el navegador lo decodifica)
        distancia / duracion  totales ya formateados
        puntos    lista [{lat, lng}] -> el punto 0 es la base y el punto k es la parada k
        tramos    lista con distancia y duración de cada tramo

    Lanza RutaNoDisponible si falta la clave, hay muy pocas paradas o Google responde con error.
    """
    clave = os.getenv("LOGIFLEET_GOOGLE_ROUTES_KEY")
    if not clave:
        raise RutaNoDisponible("Falta configurar LOGIFLEET_GOOGLE_ROUTES_KEY (clave de Google Routes API).")
    if not base:
        raise RutaNoDisponible("La empresa no tiene una dirección base registrada.")
    if not direcciones:
        raise RutaNoDisponible("La ruta no tiene paradas.")
    if len(direcciones) - 1 > MAX_INTERMEDIAS:
        raise RutaNoDisponible(f"Google admite hasta {MAX_INTERMEDIAS + 1} paradas por ruta.")

    cuerpo = {
        "origin": _waypoint(base),
        "destination": _waypoint(direcciones[-1]),
        "intermediates": [_waypoint(d) for d in direcciones[:-1]],
        "travelMode": "DRIVE",
        "routingPreference": "TRAFFIC_UNAWARE",   # nivel más económico (ver arriba)
        "languageCode": "es-CL",
        "regionCode": "CL",
        "units": "METRIC",
    }
    cabeceras = {"X-Goog-Api-Key": clave, "X-Goog-FieldMask": CAMPOS}

    try:
        respuesta = httpx.post(URL_COMPUTE_ROUTES, json=cuerpo, headers=cabeceras, timeout=10)
    except httpx.HTTPError:
        raise RutaNoDisponible("No se pudo conectar con Google. Revisa tu conexión a internet.")

    if respuesta.status_code != 200:
        # El mensaje de Google suele indicar la causa (API no habilitada, clave restringida, dirección no hallada)
        try:
            detalle = respuesta.json()["error"]["message"]
        except (ValueError, KeyError, TypeError):
            detalle = f"código {respuesta.status_code}"
        raise RutaNoDisponible(f"Google no pudo calcular la ruta: {detalle}")

    rutas = respuesta.json().get("routes")
    if not rutas:
        raise RutaNoDisponible("Google no encontró un recorrido para estas direcciones.")
    ruta = rutas[0]
    tramos = ruta["legs"]

    def coordenada(ubicacion):
        punto = ubicacion["latLng"]
        return {"lat": punto["latitude"], "lng": punto["longitude"]}

    # El tramo k termina en la parada k+1; el primer tramo empieza en la base
    puntos = [coordenada(tramos[0]["startLocation"])] + [coordenada(t["endLocation"]) for t in tramos]

    return {
        "polyline": ruta["polyline"]["encodedPolyline"],
        "distancia": _formato_distancia(ruta["distanceMeters"]),
        # Google entrega la duración como texto "1234s"
        "duracion": _formato_duracion(int(ruta["duration"].rstrip("s"))),
        "puntos": puntos,
        "tramos": [{
            "distancia": _formato_distancia(t.get("distanceMeters", 0)),
            "duracion": _formato_duracion(int(t.get("duration", "0s").rstrip("s"))),
        } for t in tramos],
    }


def enlace_google_maps(direccion):
    """Enlace para abrir la navegación a una dirección en la app Google Maps del teléfono.

    No usa clave ni genera costo: es un enlace público (Maps URLs).
    """
    from urllib.parse import quote
    return ("https://www.google.com/maps/dir/?api=1&travelmode=driving&destination="
            + quote(f"{direccion}, Chile"))
