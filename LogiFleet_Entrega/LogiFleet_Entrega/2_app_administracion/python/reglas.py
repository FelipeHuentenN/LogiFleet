"""Reglas de negocio de LogiFleet que no necesitan la base de datos.

Son funciones puras (reciben datos y devuelven un resultado), por eso se
prueban fácilmente con PyTest y se reutilizan en varias páginas.

    - Zona de cada comuna (RF-07) y orden de visita sugerido (RN-06).
    - Nivel de mantención de un vehículo (RF-14 / RN-07).
    - Validación del RUT chileno (dígito verificador, módulo 11).
"""
from datetime import date, datetime

# ---------------------------------------------------------------------------
# Zonas (RF-07) y orden de entregas (RN-06)
# ---------------------------------------------------------------------------

# El esquema no tiene una columna "zona": se deduce de la comuna de la dirección.
# Agregar una comuna nueva es agregar una línea aquí.
ZONA_POR_COMUNA = {
    "Quilicura": "Norte",
    "Las Condes": "Oriente",
    "Santiago": "Centro",
    "Maipú": "Poniente",
    "Pudahuel": "Poniente",
    "Puente Alto": "Sur",
    "San Bernardo": "Sur",
}

# Orden de barrido de las zonas. La bodega de la empresa de prueba está en
# Quilicura (zona Norte), por eso el recorrido parte por el norte y termina en
# regiones: así el vehículo no cruza la ciudad de ida y vuelta.
ORDEN_ZONAS = ["Norte", "Poniente", "Centro", "Oriente", "Sur", "Regiones"]

ORDEN_PRIORIDAD = {"Alta": 0, "Media": 1, "Baja": 2}
PRIORIDADES = list(ORDEN_PRIORIDAD)


def zona_de(comuna):
    """Zona de una comuna. Las comunas fuera de la lista quedan en 'Regiones'."""
    return ZONA_POR_COMUNA.get(comuna, "Regiones")


def ordenar_entregas(ordenes):
    """RN-06: agrupa por zona y, dentro de cada zona, ordena por prioridad.

    Cada orden es un diccionario con 'zona', 'prioridad' y opcionalmente
    'fecha_estimada' (desempate: lo que vence antes va primero).
    Devuelve una lista nueva; no modifica la original.
    """
    def clave(o):
        zona = o.get("zona", "Regiones")
        return (
            ORDEN_ZONAS.index(zona) if zona in ORDEN_ZONAS else len(ORDEN_ZONAS),
            ORDEN_PRIORIDAD.get(o.get("prioridad"), 9),
            str(o.get("fecha_estimada") or ""),
        )
    return sorted(ordenes, key=clave)


# ---------------------------------------------------------------------------
# Nivel de mantención (RF-14 / RN-07)
# ---------------------------------------------------------------------------

KM_PELIGRO = 500          # faltan menos de 500 km  -> peligro
KM_ADVERTENCIA = 1500     # faltan entre 500 y 1.500 km -> advertencia
DIAS_ADVERTENCIA = 15     # faltan 15 días o menos -> advertencia

NIVELES = ("correcto", "advertencia", "peligro")


def nivel_mantencion(km_restantes, dias_restantes, en_mantencion=False):
    """Nivel del vehículo según lo que le falta para la próxima mantención.

    RN-07 (criterio del mockup) más la fecha, como se propuso confirmar:
      - peligro:     faltan menos de 500 km, o la fecha ya pasó.
      - advertencia: faltan 500 a 1.500 km, faltan 15 días o menos, o está en mantención.
      - correcto:    todo lo demás.
    km_restantes o dias_restantes pueden ser None si el plan no los define.
    """
    if (km_restantes is not None and km_restantes < KM_PELIGRO) or \
       (dias_restantes is not None and dias_restantes < 0):
        return "peligro"
    if en_mantencion or \
       (km_restantes is not None and km_restantes <= KM_ADVERTENCIA) or \
       (dias_restantes is not None and dias_restantes <= DIAS_ADVERTENCIA):
        return "advertencia"
    return "correcto"


def peor_nivel(niveles):
    """El nivel más grave de una lista (un vehículo puede tener varios planes)."""
    niveles = list(niveles)
    for nivel in ("peligro", "advertencia"):
        if nivel in niveles:
            return nivel
    return "correcto"


# ---------------------------------------------------------------------------
# RUT chileno
# ---------------------------------------------------------------------------

def normalizar_rut(rut):
    """'12.345.678-5' -> ('12345678', '5'). Lanza ValueError si el formato no sirve."""
    limpio = (rut or "").replace(".", "").replace(" ", "").upper()
    if "-" in limpio:
        cuerpo, dv = limpio.split("-", 1)
    else:
        cuerpo, dv = limpio[:-1], limpio[-1:]
    if not cuerpo.isdigit() or len(dv) != 1 or len(cuerpo) < 7:
        raise ValueError("El RUT debe tener el formato 12.345.678-5.")
    return cuerpo, dv


def digito_verificador(cuerpo):
    """Calcula el dígito verificador con el algoritmo módulo 11."""
    suma, factor = 0, 2
    for digito in reversed(cuerpo):
        suma += int(digito) * factor
        factor = 2 if factor == 7 else factor + 1
    resto = 11 - suma % 11
    return {11: "0", 10: "K"}.get(resto, str(resto))


def validar_rut(rut):
    """Devuelve el RUT con formato estándar ('12.345.678-5') o lanza ValueError."""
    cuerpo, dv = normalizar_rut(rut)
    if digito_verificador(cuerpo) != dv:
        raise ValueError("El RUT no es válido: el dígito verificador no coincide.")
    return f"{int(cuerpo):,}".replace(",", ".") + f"-{dv}"


# ---------------------------------------------------------------------------
# Formato y fechas (MySQL entrega datetime/date/Decimal; se aceptan también textos)
# ---------------------------------------------------------------------------

def a_fecha(valor):
    """Convierte date, datetime o texto 'YYYY-MM-DD[ HH:MM:SS]' a date (o None)."""
    if valor is None or valor == "":
        return None
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    return datetime.fromisoformat(str(valor)[:19]).date()


def a_fecha_hora(valor):
    if valor is None or valor == "":
        return None
    if isinstance(valor, datetime):
        return valor
    if isinstance(valor, date):
        return datetime(valor.year, valor.month, valor.day)
    return datetime.fromisoformat(str(valor)[:19])


def fmt_fecha(valor, con_hora=False):
    valor = a_fecha_hora(valor)
    if valor is None:
        return "—"
    return valor.strftime("%d/%m/%Y %H:%M" if con_hora else "%d/%m/%Y")


def fmt_miles(numero):
    return f"{round(float(numero or 0)):,}".replace(",", ".")


def fmt_pesos(monto):
    return "$" + fmt_miles(monto)


def fmt_km(km):
    return fmt_miles(km) + " km"


# ---------------------------------------------------------------------------
# Coordenadas aproximadas y distancia (Haversine)
# ---------------------------------------------------------------------------

# Centro aproximado de cada comuna. La base no guarda latitud y longitud, así que
# el mapa ubica cada dirección en su comuna (con un pequeño desfase para que dos
# entregas de la misma comuna no queden una encima de la otra).
COORD_COMUNA = {
    "Santiago": (-33.4489, -70.6693), "Maipú": (-33.5110, -70.7580), "Puente Alto": (-33.6117, -70.5758),
    "Las Condes": (-33.4080, -70.5670), "Pudahuel": (-33.4400, -70.7600), "San Bernardo": (-33.5920, -70.6990),
    "Quilicura": (-33.3600, -70.7300), "Valparaíso": (-33.0472, -71.6127), "Viña del Mar": (-33.0245, -71.5518),
    "Concepción": (-36.8270, -73.0503), "Rancagua": (-34.1708, -70.7444), "Talca": (-35.4264, -71.6554),
}


def coord_de(comuna, semilla=0):
    """(lat, lng) aproximada de una dirección; None si la comuna no está en la lista."""
    base = COORD_COMUNA.get(comuna)
    if base is None:
        return None
    desfase = ((semilla * 37) % 11 - 5) * 0.0025, ((semilla * 53) % 11 - 5) * 0.0025
    return base[0] + desfase[0], base[1] + desfase[1]


def haversine(a, b):
    """Distancia en km entre dos puntos (lat, lng) sobre la superficie de la Tierra."""
    from math import asin, cos, radians, sin, sqrt
    lat1, lng1, lat2, lng2 = map(radians, (*a, *b))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lng2 - lng1) / 2) ** 2
    return 2 * 6371 * asin(sqrt(h))


def distancia_recorrido(puntos):
    """Suma de tramos en línea recta (km) de una lista de puntos en orden de visita."""
    puntos = [p for p in puntos if p]
    return sum(haversine(puntos[i], puntos[i + 1]) for i in range(len(puntos) - 1))


# ---------------------------------------------------------------------------
# Validaciones de flota
# ---------------------------------------------------------------------------

def validar_patente(patente):
    """Patente chilena: 'ABCD-12' (nueva) o 'AB-1234' (antigua). Devuelve el formato con guion."""
    import re
    limpia = (patente or "").upper().replace(" ", "").replace("-", "").replace("·", "")
    if re.fullmatch(r"[A-Z]{4}\d{2}", limpia):
        return f"{limpia[:4]}-{limpia[4:]}"
    if re.fullmatch(r"[A-Z]{2}\d{4}", limpia):
        return f"{limpia[:2]}-{limpia[2:]}"
    raise ValueError("La patente debe tener el formato ABCD-12 o AB-1234.")


def a_tiempo(fecha_entrega, fecha_estimada):
    """True si se entregó a más tardar en la fecha y hora estimadas; None si no se ha entregado."""
    if fecha_entrega is None or fecha_estimada is None:
        return None
    return a_fecha_hora(fecha_entrega) <= a_fecha_hora(fecha_estimada)
