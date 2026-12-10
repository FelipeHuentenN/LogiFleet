"""Seguridad de la app de conductores (misma lógica que el panel): sesión con token, expiración y bloqueo.

    iniciar_sesion()  guarda el usuario y un token aleatorio de 32 bytes en la
                      sesión del navegador (cookie firmada con storage_secret).
    sesion_valida()   cierra la sesión sola tras 30 minutos sin actividad.
    esta_bloqueado()  5 claves incorrectas bloquean ese correo durante 5 minutos
                      (protege contra ataques de fuerza bruta).

Los intentos fallidos se guardan en memoria del servidor: se reinician si se
reinicia el panel, lo que es suficiente para una pyme con un solo servidor.
"""
import secrets
import time

MINUTOS_INACTIVIDAD = 30
MAX_INTENTOS = 5
MINUTOS_BLOQUEO = 5

_intentos = {}   # correo -> {"fallos": n, "hasta": instante en que termina el bloqueo}


def _clave(email):
    return (email or "").strip().lower()


def esta_bloqueado(email, ahora=None):
    """Segundos que faltan para desbloquear el correo (0 si no está bloqueado)."""
    ahora = ahora or time.time()
    registro = _intentos.get(_clave(email))
    if registro and registro["hasta"] > ahora:
        return int(registro["hasta"] - ahora) + 1
    return 0


def registrar_fallo(email, ahora=None):
    """Suma un intento fallido; al quinto, bloquea el correo por 5 minutos."""
    ahora = ahora or time.time()
    registro = _intentos.setdefault(_clave(email), {"fallos": 0, "hasta": 0})
    if registro["hasta"] and registro["hasta"] <= ahora:      # terminó un bloqueo anterior
        registro.update(fallos=0, hasta=0)
    registro["fallos"] += 1
    if registro["fallos"] >= MAX_INTENTOS:
        registro.update(fallos=0, hasta=ahora + MINUTOS_BLOQUEO * 60)
    return MAX_INTENTOS - registro["fallos"] if not registro["hasta"] else 0


def limpiar_intentos(email):
    _intentos.pop(_clave(email), None)


def iniciar_sesion(almacen, usuario, ahora=None):
    """Guarda en la sesión los datos del usuario (nunca la clave) y un token de 32 bytes."""
    almacen.clear()
    almacen.update(autenticado=True, token=secrets.token_hex(32), ultimo=ahora or time.time(), **usuario)


def sesion_valida(almacen, ahora=None):
    """True si hay sesión y no pasó el tiempo de inactividad (y renueva el contador)."""
    ahora = ahora or time.time()
    if not almacen.get("autenticado") or not almacen.get("token"):
        return False
    if ahora - float(almacen.get("ultimo", 0)) > MINUTOS_INACTIVIDAD * 60:
        oscuro = almacen.get("oscuro")
        almacen.clear()
        if oscuro:
            almacen["oscuro"] = oscuro
        return False
    almacen["ultimo"] = ahora
    return True


def cerrar_sesion(almacen):
    oscuro = almacen.get("oscuro")
    almacen.clear()
    if oscuro:
        almacen["oscuro"] = oscuro
