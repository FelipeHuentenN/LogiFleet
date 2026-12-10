"""Versión DEMO de db.py: mismos nombres de función, pero con datos de ejemplo en memoria.

Sirve para ver y probar la app sin instalar MySQL. Los datos se reinician cada vez que
se detiene la app. No se usa en la versión real (ahí manda db.py).

Se activa ejecutando  python demo.py  (ver demo.py).
"""
from datetime import datetime

# Mismas utilidades de formato que db.py (no abren ninguna conexión)
from db import formato_fecha, formato_hora, formato_km, formato_pesos  # noqa: F401

CLAVE_DEMO = "logifleet123"
BASE = "Av. Industrial 1450, Quilicura"

# ---------------------------------------------------------------------------
# Datos de ejemplo (copiados de los scripts SQL del proyecto)
# ---------------------------------------------------------------------------

TRABAJADORES = {
    "jorge.contreras@losaromos.example.com": {
        "usuario_id": 3, "conductor_id": 1, "empresa_id": 1, "nombre": "Jorge Contreras"},
    "marcela.vidal@losaromos.example.com": {
        "usuario_id": 4, "conductor_id": 2, "empresa_id": 1, "nombre": "Marcela Vidal"},
}

# Una ruta vigente por conductor
RUTAS = {
    1: {"id": 3, "estado": "En curso", "fecha": "27/10/2026", "inicio": "07:50", "km_inicial": 64180,
        "vehiculo_id": 1, "patente": "LKPR-37", "modelo": "Hyundai Porter", "odometro": 64210},
    2: {"id": 9, "estado": "Planificada", "fecha": "28/10/2026", "inicio": "—", "km_inicial": None,
        "vehiculo_id": 2, "patente": "PBXD-81", "modelo": "Foton Aumark", "odometro": 91350},
}


def _parada(id_, sec, orden, prioridad, cliente, tel, direccion, ref, productos, resultado="Pendiente", hora="—"):
    return {"id": id_, "secuencia": sec, "resultado": resultado, "hora_entrega": hora, "orden": orden,
            "prioridad": prioridad, "motivo_rechazo": None, "observaciones": None, "cliente": cliente,
            "telefono": tel, "direccion": direccion, "comuna": direccion.split(",")[-1].strip(),
            "referencia": ref, "productos": productos}


PARADAS = {
    3: [
        _parada(6, 1, "OD-2026-0006", "Media", "Paula Guzmán", "+56955503306",
                "Av. Libertador Bernardo O'Higgins 1200, Santiago", None,
                ["4 × Arroz grado 1 saco 25 kg", "8 × Fideos caja 20x400 g"], "Entregado", "09:35"),
        _parada(7, 2, "OD-2026-0007", "Media", "Camila Rojas", "+56955503301",
                "Calle Larga 645, Quilicura", None, ["10 × Detergente líquido bidón 5 L"]),
        _parada(8, 3, "OD-2026-0008", "Alta", "Matías Soto", "+56955503302",
                "Av. Portales 1840, San Bernardo", "Esq. calle Eyzaguirre",
                ["5 × Aceite vegetal caja 12x900 ml", "3 × Azúcar saco 25 kg"]),
    ],
    9: [
        _parada(17, 1, "OD-2026-0017", "Media", "Fernanda Muñoz", None,
                "Los Alerces 335, Maipú", None, ["2 × Arroz grado 1 saco 25 kg"]),
        _parada(18, 2, "OD-2026-0018", "Baja", "Javiera Tapia", "+56955503318",
                "San Pablo 8120, Pudahuel", "Portón azul", ["6 × Agua mineral pack 6x1,5 L"]),
    ],
}

CARGAS = {
    1: [{"fecha": "24/10/2026 18:10", "litros": "40 L", "costo": "$42.960", "odometro": "64.130 km", "patente": "LKPR-37"},
        {"fecha": "09/10/2026 17:45", "litros": "41,2 L", "costo": "$44.002", "odometro": "63.526 km", "patente": "LKPR-37"}],
    2: [{"fecha": "25/10/2026 17:40", "litros": "58,4 L", "costo": "$62.722", "odometro": "91.245 km", "patente": "PBXD-81"}],
}
# Último odómetro registrado por vehículo (para validar que no retroceda)
ULTIMO_ODOMETRO = {1: 64130, 2: 91245}


# ---------------------------------------------------------------------------
# Mismas funciones que db.py
# ---------------------------------------------------------------------------

def autenticar(email, clave):
    """En el demo basta con un correo de ejemplo y la clave logifleet123."""
    trabajador = TRABAJADORES.get(email.strip().lower())
    return dict(trabajador) if trabajador and clave == CLAVE_DEMO else None


def obtener_ruta_actual(conductor_id):
    ruta = RUTAS.get(conductor_id)
    return dict(ruta) if ruta and ruta["estado"] in ("En curso", "Planificada") else None


def listar_paradas(ruta_id):
    return [dict(p) for p in PARADAS.get(ruta_id, [])]


def listar_cargas(conductor_id, limite=10):
    return CARGAS.get(conductor_id, [])[:limite]


def obtener_direccion_base(empresa_id):
    return BASE


def iniciar_ruta(ruta_id, conductor_id, usuario_id):
    ruta = RUTAS.get(conductor_id)
    if ruta is None or ruta["id"] != ruta_id:
        raise ValueError("La ruta no existe o no está asignada a ti.")
    if ruta["estado"] != "Planificada":
        raise ValueError("Solo se puede iniciar una ruta planificada.")
    ruta.update(estado="En curso", inicio=datetime.now().strftime("%H:%M"), km_inicial=ruta["odometro"])


def registrar_entrega(parada_id, conductor_id, usuario_id, entregado, motivo=None):
    motivo = (motivo or "").strip()
    if not entregado and not motivo:
        raise ValueError("Indica el motivo del rechazo.")
    ruta = RUTAS.get(conductor_id)
    parada = next((p for p in PARADAS.get(ruta["id"], []) if p["id"] == parada_id), None) if ruta else None
    if parada is None:
        raise ValueError("La parada no existe o no es de tu ruta.")
    if ruta["estado"] != "En curso":
        raise ValueError("Primero debes iniciar la ruta.")
    if parada["resultado"] != "Pendiente":
        raise ValueError("Esta parada ya fue registrada.")
    parada["resultado"] = "Entregado" if entregado else "Rechazado"
    parada["hora_entrega"] = datetime.now().strftime("%H:%M")
    parada["motivo_rechazo"] = None if entregado else motivo[:80]


def finalizar_ruta(ruta_id, conductor_id, km_final):
    ruta = RUTAS.get(conductor_id)
    if ruta is None or ruta["id"] != ruta_id:
        raise ValueError("La ruta no existe o no está asignada a ti.")
    if ruta["estado"] != "En curso":
        raise ValueError("Solo se puede finalizar una ruta en curso.")
    if any(p["resultado"] == "Pendiente" for p in PARADAS[ruta_id]):
        raise ValueError("Aún tienes paradas pendientes.")
    if int(km_final) < ruta["km_inicial"]:
        raise ValueError(f"El kilometraje final no puede ser menor al inicial ({ruta['km_inicial']}).")
    ruta["estado"] = "Finalizada"   # deja de ser la ruta vigente


def registrar_carga(conductor_id, vehiculo_id, litros, precio_litro, odometro):
    litros, precio_litro, odometro = float(litros), float(precio_litro), float(odometro)
    if litros <= 0 or precio_litro <= 0:
        raise ValueError("Los litros y el precio por litro deben ser mayores a cero.")
    if odometro < ULTIMO_ODOMETRO[vehiculo_id]:
        raise ValueError(f"El odómetro no puede ser menor al de la última carga ({ULTIMO_ODOMETRO[vehiculo_id]} km).")
    ULTIMO_ODOMETRO[vehiculo_id] = odometro
    patente = next(r["patente"] for r in RUTAS.values() if r["vehiculo_id"] == vehiculo_id)
    CARGAS.setdefault(conductor_id, []).insert(0, {
        "fecha": formato_fecha(datetime.now(), con_hora=True),
        "litros": f"{litros:g}".replace(".", ",") + " L",
        "costo": formato_pesos(litros * precio_litro),
        "odometro": formato_km(odometro),
        "patente": patente,
    })



def estado_vehiculo(vehiculo_id):
    return {1: {"tipo": "Cambio de aceite", "km_restantes": 5590, "nivel": "correcto"},
            2: {"tipo": "Cambio de aceite", "km_restantes": 650, "nivel": "advertencia"}}.get(
        vehiculo_id, {"tipo": "Sin plan", "km_restantes": None, "nivel": "correcto"})


def resumen_conductor(conductor_id):
    return {1: {"rutas": 2, "km": 155, "entregadas": 5, "efectividad": 83},
            2: {"rutas": 0, "km": 0, "entregadas": 0, "efectividad": None}}.get(conductor_id)


def resumen_combustible(conductor_id, vehiculo_id=None):
    cargas = CARGAS.get(conductor_id, [])
    litros = sum(float(c["litros"].replace(" L", "").replace(",", ".")) for c in cargas)
    costo = sum(float(c["costo"].replace("$", "").replace(".", "")) for c in cargas)
    return {"cargas": len(cargas), "litros": litros, "costo": costo,
            "ultimo_odometro": ULTIMO_ODOMETRO.get(vehiculo_id)}
