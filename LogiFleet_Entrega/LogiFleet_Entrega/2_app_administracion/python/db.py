"""Acceso a la base de datos MySQL para el PANEL DE ADMINISTRACIÓN de LogiFleet.

Es la capa de lógica de negocio y de datos: las páginas nunca escriben SQL,
solo llaman a estas funciones. Usa el esquema de 1_base_de_datos tal como está.

Conexión por variables de entorno (las mismas de la app de trabajadores):
    LOGIFLEET_DB_HOST, LOGIFLEET_DB_PORT, LOGIFLEET_DB_USER,
    LOGIFLEET_DB_PASSWORD, LOGIFLEET_DB_NAME
    LOGIFLEET_EMPRESA_ID   empresa que administra el panel (por defecto 1)
    LOGIFLEET_USUARIO_ID   usuario que firma los cambios en el historial
                           (por defecto 2, el despachador de la empresa 1)

Organización:
    1. Conexión, transacciones e IDs
    2. Vehículos, mantenciones y alertas
    3. Conductores
    4. Clientes y productos
    5. Órdenes de despacho
    6. Planificación de rutas y seguimiento
    7. Reportes e indicadores

Las funciones de escritura validan las reglas de negocio y lanzan ValueError
con un mensaje en español listo para mostrarse en pantalla.
"""
import hashlib
import hmac
import os
from urllib.parse import quote
from contextlib import contextmanager
from datetime import date, datetime, timedelta

import pymysql
from pymysql.cursors import DictCursor

import reglas
from reglas import a_fecha, a_fecha_hora, fmt_fecha, fmt_km, fmt_pesos

EMPRESA_ID = int(os.getenv("LOGIFLEET_EMPRESA_ID", "1"))
USUARIO_ID = int(os.getenv("LOGIFLEET_USUARIO_ID", "2"))

DIAS_AVISO_DOCUMENTO = 30   # documentos y licencias: aviso 30 días antes de vencer


# ---------------------------------------------------------------------------
# 1. Conexión, transacciones e IDs
# ---------------------------------------------------------------------------

def conectar():
    return pymysql.connect(
        host=os.getenv("LOGIFLEET_DB_HOST", "localhost"),
        port=int(os.getenv("LOGIFLEET_DB_PORT", "3306")),
        user=os.getenv("LOGIFLEET_DB_USER", "root"),
        password=os.getenv("LOGIFLEET_DB_PASSWORD", ""),
        database=os.getenv("LOGIFLEET_DB_NAME", "logifleet_db"),
        charset="utf8mb4",
        cursorclass=DictCursor,
    )


def consultar(sql, params=()):
    """Ejecuta un SELECT y devuelve una lista de diccionarios."""
    conexion = conectar()
    try:
        with conexion.cursor() as cursor:
            cursor.execute(sql, params)
            return list(cursor.fetchall())
    finally:
        conexion.close()


@contextmanager
def transaccion():
    """Cursor dentro de una transacción: COMMIT si todo sale bien, ROLLBACK si algo falla."""
    conexion = conectar()
    try:
        with conexion.cursor() as cursor:
            yield cursor
        conexion.commit()
    except Exception:
        conexion.rollback()
        raise
    finally:
        conexion.close()


# El esquema no usa AUTO_INCREMENT: el siguiente ID se calcula con MAX + 1.
# Solo se aceptan estas tablas porque su nombre va dentro del SQL (evita inyección).
_TABLAS_CON_ID = {
    "orden_despacho": "id_orden_desp",
    "detalle_orden": "id_detalle_orden",
    "historial_estado_orden": "id_historial_orden",
    "ruta": "id_ruta",
    "parada_ruta": "id_parada",
    "mantencion": "id_mantencion",
    "cliente": "id_cliente",
    "direccion": "id_direccion",
    "vehiculo": "id_vehiculo",
    "plan_mantencion": "id_plan_mant",
    "usuario": "id_usuario",
    "conductor": "id_conductor",
}


def siguiente_id(cursor, tabla):
    columna = _TABLAS_CON_ID[tabla]
    cursor.execute(f"SELECT COALESCE(MAX({columna}), 0) + 1 AS siguiente FROM {tabla} FOR UPDATE")
    return int(cursor.fetchone()["siguiente"])


def _id_por_nombre(cursor, tabla, col_id, col_nombre, nombre):
    cursor.execute(f"SELECT {col_id} AS id FROM {tabla} WHERE {col_nombre} = %s", (nombre,))
    fila = cursor.fetchone()
    if fila is None:
        raise ValueError(f"No existe '{nombre}' en {tabla}.")
    return fila["id"]


def _registrar_historial(cursor, id_orden, estado, comentario, usuario_id=USUARIO_ID):
    """Trazabilidad: cada cambio de una orden queda en historial_estado_orden."""
    cursor.execute(
        """
        INSERT INTO historial_estado_orden
            (id_historial_orden, fechayhora_orden, comentario_historial_orden,
             usuario_id_usuario, estado_orden_id_estado_ord, orden_despacho_id_orden_desp)
        VALUES (%s, NOW(), %s, %s, %s, %s)
        """,
        (siguiente_id(cursor, "historial_estado_orden"), comentario[:40], usuario_id,
         _id_por_nombre(cursor, "estado_orden", "id_estado_ord", "nombre_orden", estado), id_orden),
    )


def nombre_empresa(empresa_id=EMPRESA_ID):
    filas = consultar("SELECT `razón_social` AS nombre FROM empresa WHERE id_empresa = %s", (empresa_id,))
    return filas[0]["nombre"] if filas else "Empresa"


# ---------------------------------------------------------------------------
# 2. Vehículos, mantenciones y alertas
# ---------------------------------------------------------------------------

def _planes(empresa_id, hoy):
    """Planes de mantención con lo que falta (km y días) para la próxima."""
    filas = consultar(
        """
        SELECT p.id_plan_mant, p.cada_km, p.cada_dias, p.km_ultimo_mant, p.fecha_ultimo_mant,
               p.vehiculo_id_vehiculo AS id_vehiculo, tm.nombre_mant,
               v.odometro_actual_vehiculo, v.patente_vehiculo
        FROM plan_mantencion p
        JOIN vehiculo v ON v.id_vehiculo = p.vehiculo_id_vehiculo
        JOIN tipo_mantencion tm ON tm.id_tipo_mant = p.tipo_mantencion_id_tipo_mant
        WHERE v.empresa_id_empresa = %s
        """,
        (empresa_id,),
    )
    planes = []
    for p in filas:
        km_proxima = km_restantes = fecha_proxima = dias_restantes = None
        if p["cada_km"]:
            km_proxima = float(p["km_ultimo_mant"]) + float(p["cada_km"])
            km_restantes = km_proxima - float(p["odometro_actual_vehiculo"])
        if p["cada_dias"] and p["fecha_ultimo_mant"]:
            fecha_proxima = a_fecha(p["fecha_ultimo_mant"]) + timedelta(days=int(float(p["cada_dias"])))
            dias_restantes = (fecha_proxima - hoy).days
        planes.append({
            "id_vehiculo": p["id_vehiculo"], "patente": p["patente_vehiculo"], "tipo": p["nombre_mant"],
            "km_proxima": km_proxima, "km_restantes": km_restantes,
            "fecha_proxima": fecha_proxima, "dias_restantes": dias_restantes,
        })
    return planes


def listar_vehiculos(empresa_id=EMPRESA_ID, hoy=None):
    """Ficha de cada vehículo (RF-15) con su nivel de mantención (RF-14 / RN-07)."""
    hoy = hoy or date.today()
    vehiculos = consultar(
        """
        SELECT v.id_vehiculo, v.patente_vehiculo, v.marca_vehiculo, v.modelo_vehiculo,
               v.`año_vehiculo` AS anio, v.capacidad_kg_vehiculo, v.tipo_combustible_vehiculo,
               v.odometro_actual_vehiculo, v.estado_vehiculo, tv.nombre_vehiculo AS tipo
        FROM vehiculo v
        JOIN tipo_vehiculo tv ON tv.id_tipo_vehiculo = v.tipo_vehiculo_id_tipo_vehiculo
        WHERE v.empresa_id_empresa = %s
        ORDER BY v.patente_vehiculo
        """,
        (empresa_id,),
    )
    planes = _planes(empresa_id, hoy)
    cargas = consultar(
        """
        SELECT cc.vehiculo_id_vehiculo AS id_vehiculo, cc.fecha_carga_comb, cc.litros_carga_comb,
               cc.odometro_carga_comb, cc.costo_carga_comb
        FROM carga_combustible cc
        JOIN vehiculo v ON v.id_vehiculo = cc.vehiculo_id_vehiculo
        WHERE v.empresa_id_empresa = %s
        ORDER BY cc.odometro_carga_comb, cc.id_carga_comb
        """,
        (empresa_id,),
    )
    conductores = consultar(
        """
        SELECT r.vehiculo_id_vehiculo AS id_vehiculo, CONCAT(u.nombre_us, ' ', u.apellido_us) AS nombre
        FROM ruta r
        JOIN conductor c ON c.id_conductor = r.conductor_id_conductor
        JOIN usuario u ON u.id_usuario = c.usuario_id_usuario
        WHERE r.empresa_id_empresa = %s
        ORDER BY r.fecha_ruta DESC, r.id_ruta DESC
        """,
        (empresa_id,),
    )
    costos = consultar(
        """
        SELECT m.vehiculo_id_vehiculo AS id_vehiculo, COUNT(*) AS n, SUM(m.costo_mant) AS total
        FROM mantencion m JOIN vehiculo v ON v.id_vehiculo = m.vehiculo_id_vehiculo
        WHERE v.empresa_id_empresa = %s
        GROUP BY m.vehiculo_id_vehiculo
        """,
        (empresa_id,),
    )
    costos = {c["id_vehiculo"]: c for c in costos}
    documentos = _documentos(empresa_id, hoy)

    resultado = []
    for v in vehiculos:
        idv = v["id_vehiculo"]
        planes_v = [p for p in planes if p["id_vehiculo"] == idv]
        en_mant = v["estado_vehiculo"] == "En mantención"
        niveles = [reglas.nivel_mantencion(p["km_restantes"], p["dias_restantes"], en_mant) for p in planes_v]
        nivel = reglas.peor_nivel(niveles) if niveles else ("advertencia" if en_mant else "correcto")
        # Próxima mantención: la que esté más cerca en km
        proxima = min(planes_v, key=lambda p: p["km_restantes"] if p["km_restantes"] is not None else 1e12,
                      default=None)

        cargas_v = [c for c in cargas if c["id_vehiculo"] == idv]
        rendimiento = None
        if len(cargas_v) >= 2:
            km = float(cargas_v[-1]["odometro_carga_comb"]) - float(cargas_v[0]["odometro_carga_comb"])
            litros = sum(float(c["litros_carga_comb"]) for c in cargas_v[1:])
            rendimiento = km / litros if litros else None

        docs_v = [d for d in documentos if d["id_vehiculo"] == idv]
        docs_vencidos = [d for d in docs_v if d["dias"] < 0]
        resultado.append({
            "id": idv,
            "patente": v["patente_vehiculo"],
            "modelo": f"{v['marca_vehiculo']} {v['modelo_vehiculo']} {v['anio']}",
            "tipo": v["tipo"],
            "capacidad_kg": int(v["capacidad_kg_vehiculo"]),
            "combustible": v["tipo_combustible_vehiculo"],
            "estado": v["estado_vehiculo"],
            "km": int(float(v["odometro_actual_vehiculo"])),
            "conductor": next((c["nombre"] for c in conductores if c["id_vehiculo"] == idv), "Sin asignar"),
            "nivel": nivel,
            "proxima_tipo": proxima["tipo"] if proxima else "Sin plan",
            "proxima_km": proxima["km_proxima"] if proxima else None,
            "km_restantes": proxima["km_restantes"] if proxima else None,
            "proxima_fecha": fmt_fecha(min((p["fecha_proxima"] for p in planes_v if p["fecha_proxima"]),
                                           default=None)),
            "rendimiento": rendimiento,
            "rendimiento_txt": f"{rendimiento:.1f} km/L".replace(".", ",") if rendimiento else "Sin datos",
            "gasto_combustible": sum(float(c["costo_carga_comb"]) for c in cargas_v),
            "mantenciones": int(costos.get(idv, {}).get("n") or 0),
            "gasto_mantencion": float(costos.get(idv, {}).get("total") or 0),
            "documentos": docs_v,
            "docs_vencidos": len(docs_vencidos),
        })
    return resultado


def historial_mantenciones(vehiculo_id):
    """RN-05 / RF-12: todas las mantenciones del vehículo, la más reciente primero."""
    filas = consultar(
        """
        SELECT m.id_mantencion, m.fecha_mant, m.clasificacion_mant, m.odometro_vehiculo_mant,
               m.costo_mant, m.taller_mant, m.descripcion_mantencion, tm.nombre_mant
        FROM mantencion m
        JOIN tipo_mantencion tm ON tm.id_tipo_mant = m.tipo_mantencion_id_tipo_mant
        WHERE m.vehiculo_id_vehiculo = %s
        ORDER BY m.fecha_mant DESC, m.id_mantencion DESC
        """,
        (vehiculo_id,),
    )
    return [{
        "id": m["id_mantencion"], "fecha": fmt_fecha(m["fecha_mant"]), "tipo": m["nombre_mant"],
        "clasificacion": m["clasificacion_mant"], "km": fmt_km(m["odometro_vehiculo_mant"]),
        "costo": fmt_pesos(m["costo_mant"]), "taller": m["taller_mant"] or "—",
        "detalle": m["descripcion_mantencion"] or "",
    } for m in filas]


def tipos_mantencion():
    return {t["id_tipo_mant"]: t["nombre_mant"]
            for t in consultar("SELECT id_tipo_mant, nombre_mant FROM tipo_mantencion ORDER BY id_tipo_mant")}


def registrar_mantencion(vehiculo_id, tipo_id, clasificacion, fecha, odometro, costo,
                         taller="", descripcion="", liberar=True, empresa_id=EMPRESA_ID):
    """RF-12 / RN-05 / CP-08: guarda la mantención en el historial del vehículo.

    Además reinicia el plan de ese tipo (último km y fecha) para que la próxima
    alerta se calcule desde esta mantención, actualiza el odómetro si es mayor y,
    si liberar=True y el vehículo estaba 'En mantención', lo deja 'Disponible'.
    """
    if clasificacion not in ("Preventiva", "Correctiva"):
        raise ValueError("La clasificación debe ser Preventiva o Correctiva.")
    fecha = a_fecha(fecha)
    if fecha is None:
        raise ValueError("Indica la fecha de la mantención.")
    if fecha > date.today():
        raise ValueError("La fecha de la mantención no puede ser futura.")
    odometro, costo = float(odometro or 0), float(costo or 0)
    if odometro <= 0:
        raise ValueError("Indica el kilometraje del vehículo en la mantención.")
    if costo < 0:
        raise ValueError("El costo no puede ser negativo.")

    with transaccion() as cursor:
        cursor.execute(
            "SELECT estado_vehiculo, odometro_actual_vehiculo FROM vehiculo "
            "WHERE id_vehiculo = %s AND empresa_id_empresa = %s FOR UPDATE",
            (vehiculo_id, empresa_id),
        )
        vehiculo = cursor.fetchone()
        if vehiculo is None:
            raise ValueError("El vehículo no existe.")
        cursor.execute(
            "SELECT COALESCE(MAX(odometro_vehiculo_mant), 0) AS km FROM mantencion "
            "WHERE vehiculo_id_vehiculo = %s AND fecha_mant <= %s",
            (vehiculo_id, fecha.isoformat()),
        )
        if odometro < float(cursor.fetchone()["km"]):
            raise ValueError("El kilometraje es menor al de una mantención anterior.")

        cursor.execute(
            """
            INSERT INTO mantencion (id_mantencion, clasificacion_mant, fecha_mant, odometro_vehiculo_mant,
                                    costo_mant, taller_mant, descripcion_mantencion,
                                    vehiculo_id_vehiculo, tipo_mantencion_id_tipo_mant)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (siguiente_id(cursor, "mantencion"), clasificacion, fecha.isoformat(), odometro, costo,
             (taller or "")[:20] or None, (descripcion or "")[:30] or None, vehiculo_id, tipo_id),
        )
        cursor.execute(
            "UPDATE plan_mantencion SET km_ultimo_mant = %s, fecha_ultimo_mant = %s "
            "WHERE vehiculo_id_vehiculo = %s AND tipo_mantencion_id_tipo_mant = %s",
            (odometro, fecha.isoformat(), vehiculo_id, tipo_id),
        )
        nuevo_estado = "Disponible" if liberar and vehiculo["estado_vehiculo"] == "En mantención" \
            else vehiculo["estado_vehiculo"]
        cursor.execute(
            "UPDATE vehiculo SET odometro_actual_vehiculo = GREATEST(odometro_actual_vehiculo, %s), "
            "estado_vehiculo = %s WHERE id_vehiculo = %s",
            (odometro, nuevo_estado, vehiculo_id),
        )


def cambiar_estado_vehiculo(vehiculo_id, nuevo_estado, empresa_id=EMPRESA_ID):
    """Enviar a taller ('En mantención') o devolver a servicio ('Disponible').

    No se permite si el vehículo está en ruta (lo libera el conductor al finalizar).
    """
    if nuevo_estado not in ("En mantención", "Disponible"):
        raise ValueError("Estado no permitido.")
    with transaccion() as cursor:
        cursor.execute(
            "SELECT estado_vehiculo FROM vehiculo WHERE id_vehiculo = %s AND empresa_id_empresa = %s FOR UPDATE",
            (vehiculo_id, empresa_id),
        )
        vehiculo = cursor.fetchone()
        if vehiculo is None:
            raise ValueError("El vehículo no existe.")
        if vehiculo["estado_vehiculo"] == "En ruta":
            raise ValueError("El vehículo está en ruta; se libera cuando el conductor finaliza.")
        cursor.execute("UPDATE vehiculo SET estado_vehiculo = %s WHERE id_vehiculo = %s",
                       (nuevo_estado, vehiculo_id))


def _documentos(empresa_id, hoy):
    filas = consultar(
        """
        SELECT d.vehiculo_id_vehiculo AS id_vehiculo, d.fecha_vencimiento_docu, td.nombre_documento,
               v.patente_vehiculo
        FROM documento_vehiculo d
        JOIN tipo_documento td ON td.id_tipo_documento = d.id_tipo_documento
        JOIN vehiculo v ON v.id_vehiculo = d.vehiculo_id_vehiculo
        WHERE v.empresa_id_empresa = %s
        """,
        (empresa_id,),
    )
    return [{
        "id_vehiculo": d["id_vehiculo"], "patente": d["patente_vehiculo"], "documento": d["nombre_documento"],
        "vence": a_fecha(d["fecha_vencimiento_docu"]),
        "dias": (a_fecha(d["fecha_vencimiento_docu"]) - hoy).days,
    } for d in filas]


def listar_alertas(empresa_id=EMPRESA_ID, hoy=None):
    """RF-14 / RN-04: alertas calculadas en vivo a partir de los datos actuales.

    Se recalculan cada vez que se abre el panel, así nunca quedan desactualizadas:
    mantenciones por km o fecha, documentos del vehículo y licencias de conducir.
    """
    hoy = hoy or date.today()
    alertas = []
    for p in _planes(empresa_id, hoy):
        nivel = reglas.nivel_mantencion(p["km_restantes"], p["dias_restantes"])
        if nivel == "correcto":
            continue
        partes = []
        if p["km_restantes"] is not None:
            partes.append(f"vencida hace {reglas.fmt_km(-p['km_restantes'])}" if p["km_restantes"] < 0
                          else f"faltan {reglas.fmt_km(p['km_restantes'])}")
        if p["dias_restantes"] is not None:
            partes.append(f"vencida hace {-p['dias_restantes']} días" if p["dias_restantes"] < 0
                          else f"faltan {p['dias_restantes']} días")
        alertas.append({"nivel": nivel, "categoria": "Mantención", "sujeto": p["patente"],
                        "id_vehiculo": p["id_vehiculo"],
                        "mensaje": f"{p['tipo']}: " + " · ".join(partes)})

    for d in _documentos(empresa_id, hoy):
        if d["dias"] < 0:
            alertas.append({"nivel": "peligro", "categoria": "Documento", "sujeto": d["patente"],
                            "id_vehiculo": d["id_vehiculo"],
                            "mensaje": f"{d['documento']}: venció el {fmt_fecha(d['vence'])}"})
        elif d["dias"] <= DIAS_AVISO_DOCUMENTO:
            alertas.append({"nivel": "advertencia", "categoria": "Documento", "sujeto": d["patente"],
                            "id_vehiculo": d["id_vehiculo"],
                            "mensaje": f"{d['documento']}: vence en {d['dias']} días"})

    for c in consultar(
        """
        SELECT CONCAT(u.nombre_us, ' ', u.apellido_us) AS nombre, c.fecha_vencimiento_licencia
        FROM conductor c JOIN usuario u ON u.id_usuario = c.usuario_id_usuario
        WHERE u.empresa_id_empresa = %s AND c.estado_conductor <> 'Inactivo'
        """,
        (empresa_id,),
    ):
        dias = (a_fecha(c["fecha_vencimiento_licencia"]) - hoy).days
        if dias < 0:
            alertas.append({"nivel": "peligro", "categoria": "Licencia", "sujeto": c["nombre"],
                            "id_vehiculo": None,
                            "mensaje": f"Licencia vencida el {fmt_fecha(c['fecha_vencimiento_licencia'])}"})
        elif dias <= DIAS_AVISO_DOCUMENTO:
            alertas.append({"nivel": "advertencia", "categoria": "Licencia", "sujeto": c["nombre"],
                            "id_vehiculo": None, "mensaje": f"Licencia vence en {dias} días"})

    alertas.sort(key=lambda a: (a["nivel"] != "peligro", a["categoria"], a["sujeto"]))
    return alertas


# ---------------------------------------------------------------------------
# 3. Conductores
# ---------------------------------------------------------------------------

def listar_conductores(empresa_id=EMPRESA_ID, hoy=None):
    """Ficha de cada conductor (RF-17): ruta vigente y resultado de sus entregas."""
    hoy = hoy or date.today()
    conductores = consultar(
        """
        SELECT c.id_conductor, u.nombre_us, u.apellido_us, u.email_us, c.clase_licencia_conductor,
               c.fecha_vencimiento_licencia, c.telefono_conductor, c.estado_conductor
        FROM conductor c
        JOIN usuario u ON u.id_usuario = c.usuario_id_usuario
        WHERE u.empresa_id_empresa = %s
        ORDER BY u.nombre_us, u.apellido_us
        """,
        (empresa_id,),
    )
    rutas = consultar(
        """
        SELECT r.id_ruta, r.conductor_id_conductor AS id_conductor, r.fecha_ruta, er.nombre_ruta AS estado,
               v.patente_vehiculo, r.distancia_ruta
        FROM ruta r
        JOIN estado_ruta er ON er.id_estado_ruta = r.estado_ruta_id_estado_ruta
        JOIN vehiculo v ON v.id_vehiculo = r.vehiculo_id_vehiculo
        WHERE r.empresa_id_empresa = %s
        ORDER BY (er.nombre_ruta = 'En curso') DESC, (er.nombre_ruta = 'Planificada') DESC,
                 r.fecha_ruta DESC, r.id_ruta DESC
        """,
        (empresa_id,),
    )
    paradas = consultar(
        """
        SELECT pr.ruta_id_ruta AS id_ruta, pr.resultado_parada, o.motivo_rechazo, o.numero_despacho
        FROM parada_ruta pr
        JOIN orden_despacho o ON o.id_orden_desp = pr.orden_despacho_id_orden_desp
        WHERE o.empresa_id_empresa = %s
        """,
        (empresa_id,),
    )
    resultado = []
    for c in conductores:
        idc = c["id_conductor"]
        rutas_c = [r for r in rutas if r["id_conductor"] == idc]
        ruta = rutas_c[0] if rutas_c else None
        paradas_ruta = [p for p in paradas if ruta and p["id_ruta"] == ruta["id_ruta"]]
        ids_rutas = {r["id_ruta"] for r in rutas_c}
        historicas = [p for p in paradas if p["id_ruta"] in ids_rutas and p["resultado_parada"] != "Pendiente"]
        entregadas = sum(p["resultado_parada"] == "Entregado" for p in historicas)
        dias_licencia = (a_fecha(c["fecha_vencimiento_licencia"]) - hoy).days
        resultado.append({
            "id": idc,
            "nombre": f"{c['nombre_us']} {c['apellido_us']}",
            "email": c["email_us"],
            "telefono": c["telefono_conductor"],
            "estado": c["estado_conductor"],
            "licencia": c["clase_licencia_conductor"],
            "licencia_vence": fmt_fecha(c["fecha_vencimiento_licencia"]),
            "licencia_vencida": dias_licencia < 0,
            "ruta_estado": ruta["estado"] if ruta else "Sin ruta",
            "ruta_fecha": fmt_fecha(ruta["fecha_ruta"]) if ruta else "—",
            "patente": ruta["patente_vehiculo"] if ruta else "Sin asignar",
            "total": len(paradas_ruta),
            "entregados": sum(p["resultado_parada"] == "Entregado" for p in paradas_ruta),
            "pendientes": sum(p["resultado_parada"] == "Pendiente" for p in paradas_ruta),
            "rechazados": [f"{p['numero_despacho']}: {p['motivo_rechazo'] or 'sin motivo'}"
                           for p in paradas_ruta if p["resultado_parada"] == "Rechazado"],
            "rutas_finalizadas": sum(r["estado"] == "Finalizada" for r in rutas_c),
            "km_recorridos": sum(float(r["distancia_ruta"] or 0) for r in rutas_c),
            "efectividad": round(100 * entregadas / len(historicas)) if historicas else None,
        })
    return resultado


# ---------------------------------------------------------------------------
# 4. Clientes y productos
# ---------------------------------------------------------------------------

def listar_comunas():
    return {c["id_comuna"]: c["nombre_comuna"]
            for c in consultar("SELECT id_comuna, nombre_comuna FROM comuna ORDER BY nombre_comuna")}


def listar_clientes(empresa_id=EMPRESA_ID):
    clientes = consultar(
        """
        SELECT cl.id_cliente, cl.rut_cli, cl.nombre_cli, cl.apellido_cli, cl.email_cli,
               cl.`teléfono_cli` AS telefono, cl.activo_cli,
               (SELECT COUNT(*) FROM orden_despacho o WHERE o.cliente_id_cliente = cl.id_cliente) AS ordenes
        FROM cliente cl
        WHERE cl.empresa_id_empresa = %s
        ORDER BY cl.nombre_cli, cl.apellido_cli
        """,
        (empresa_id,),
    )
    direcciones = consultar(
        """
        SELECT d.id_direccion, d.cliente_id_cliente AS id_cliente, d.calle, d.numero_calle, d.referencia,
               co.nombre_comuna
        FROM direccion d JOIN comuna co ON co.id_comuna = d.comuna_id_comuna
        JOIN cliente cl ON cl.id_cliente = d.cliente_id_cliente
        WHERE cl.empresa_id_empresa = %s
        ORDER BY d.id_direccion
        """,
        (empresa_id,),
    )
    resultado = []
    for c in clientes:
        dirs = [{
            "id": d["id_direccion"],
            "texto": f"{d['calle']} {d['numero_calle']}, {d['nombre_comuna']}"
                     + (f" ({d['referencia']})" if d["referencia"] else ""),
            "zona": reglas.zona_de(d["nombre_comuna"]),
        } for d in direcciones if d["id_cliente"] == c["id_cliente"]]
        resultado.append({
            "id": c["id_cliente"], "rut": c["rut_cli"],
            "nombre": f"{c['nombre_cli']} {c['apellido_cli']}",
            "email": c["email_cli"] or "—", "telefono": c["telefono"] or "—",
            "activo": c["activo_cli"] == "S", "estado": "Activo" if c["activo_cli"] == "S" else "Inactivo",
            "ordenes": int(c["ordenes"]), "direcciones": dirs,
            "comunas": ", ".join(sorted({d["texto"].split(", ")[-1].split(" (")[0] for d in dirs})) or "—",
        })
    return resultado


def crear_cliente(rut, nombre, apellido, email, telefono, calle, numero, comuna_id, referencia="",
                  empresa_id=EMPRESA_ID):
    """RF-01: registra un cliente con su primera dirección de entrega."""
    rut = reglas.validar_rut(rut)
    nombre, apellido = (nombre or "").strip(), (apellido or "").strip()
    if not nombre or not apellido:
        raise ValueError("Nombre y apellido son obligatorios.")
    email = (email or "").strip()
    if email and ("@" not in email or "." not in email.split("@")[-1]):
        raise ValueError("El correo no tiene un formato válido.")
    calle = (calle or "").strip()
    if not calle or not numero or not comuna_id:
        raise ValueError("La dirección necesita calle, número y comuna.")

    with transaccion() as cursor:
        cursor.execute("SELECT COUNT(*) AS n FROM cliente WHERE rut_cli = %s AND empresa_id_empresa = %s",
                       (rut, empresa_id))
        if cursor.fetchone()["n"]:
            raise ValueError("Ya existe un cliente con ese RUT.")
        id_cliente = siguiente_id(cursor, "cliente")
        cursor.execute(
            "INSERT INTO cliente (id_cliente, rut_cli, nombre_cli, apellido_cli, email_cli, `teléfono_cli`, "
            "activo_cli, empresa_id_empresa) VALUES (%s, %s, %s, %s, %s, %s, 'S', %s)",
            (id_cliente, rut, nombre[:100], apellido[:100], email[:120] or None,
             (telefono or "").strip()[:20] or None, empresa_id),
        )
        cursor.execute(
            "INSERT INTO direccion (id_direccion, calle, numero_calle, referencia, comuna_id_comuna, "
            "cliente_id_cliente) VALUES (%s, %s, %s, %s, %s, %s)",
            (siguiente_id(cursor, "direccion"), calle[:200], int(numero), (referencia or "").strip()[:30] or None,
             comuna_id, id_cliente),
        )
    return id_cliente


def listar_productos(empresa_id=EMPRESA_ID):
    return [{"id": p["id_producto"], "nombre": p["nombre_prod"], "peso": float(p["peso_prod"])}
            for p in consultar("SELECT id_producto, nombre_prod, peso_prod FROM producto "
                               "WHERE empresa_id_empresa = %s ORDER BY nombre_prod", (empresa_id,))]


# ---------------------------------------------------------------------------
# 5. Órdenes de despacho
# ---------------------------------------------------------------------------

_SQL_ORDENES = """
    SELECT o.id_orden_desp, o.numero_despacho, o.prioridad_despacho, o.fecha_creacion_desp,
           o.fecha_estimada_desp, o.fecha_entrega_desp, o.motivo_rechazo, o.observaciones_desp,
           eo.nombre_orden AS estado, cl.id_cliente, CONCAT(cl.nombre_cli, ' ', cl.apellido_cli) AS cliente,
           d.id_direccion, d.calle, d.numero_calle, co.nombre_comuna,
           (SELECT COALESCE(SUM(dt.peso_total_kg_orden), 0) FROM detalle_orden dt
             WHERE dt.orden_despacho_id_orden_desp = o.id_orden_desp) AS peso,
           (SELECT MAX(pr.ruta_id_ruta) FROM parada_ruta pr
              JOIN ruta r ON r.id_ruta = pr.ruta_id_ruta
              JOIN estado_ruta er ON er.id_estado_ruta = r.estado_ruta_id_estado_ruta
             WHERE pr.orden_despacho_id_orden_desp = o.id_orden_desp AND er.nombre_ruta <> 'Cancelada') AS id_ruta
    FROM orden_despacho o
    JOIN estado_orden eo ON eo.id_estado_ord = o.estado_orden_id_estado_ord
    JOIN cliente cl ON cl.id_cliente = o.cliente_id_cliente
    JOIN direccion d ON d.id_direccion = o.direccion_id_direccion
    JOIN comuna co ON co.id_comuna = d.comuna_id_comuna
    WHERE o.empresa_id_empresa = %s
"""


def _orden_a_dict(o):
    return {
        "id": o["id_orden_desp"],
        "numero": o["numero_despacho"],
        "cliente": o["cliente"],
        "id_cliente": o["id_cliente"],
        "direccion": f"{o['calle']} {o['numero_calle']}, {o['nombre_comuna']}",
        "comuna": o["nombre_comuna"],
        "zona": reglas.zona_de(o["nombre_comuna"]),
        "coord": reglas.coord_de(o["nombre_comuna"], o["id_direccion"]),
        "prioridad": o["prioridad_despacho"],
        "estado": o["estado"],
        "creada": fmt_fecha(o["fecha_creacion_desp"], con_hora=True),
        "creada_iso": str(a_fecha_hora(o["fecha_creacion_desp"])),
        "estimada": fmt_fecha(o["fecha_estimada_desp"]),
        "fecha_estimada": str(a_fecha(o["fecha_estimada_desp"])),
        "entregada": fmt_fecha(o["fecha_entrega_desp"], con_hora=True) if o["fecha_entrega_desp"] else "—",
        "motivo": o["motivo_rechazo"] or "",
        "observaciones": o["observaciones_desp"] or "",
        "peso": float(o["peso"] or 0),
        "a_tiempo": reglas.a_tiempo(o["fecha_entrega_desp"], o["fecha_estimada_desp"])
        if o["estado"] == "Entregado" else None,
        "id_ruta": o["id_ruta"],
        "asignada": o["id_ruta"] is not None,
    }


def listar_ordenes(empresa_id=EMPRESA_ID):
    """RF-05: todas las órdenes, las más nuevas primero."""
    filas = consultar(_SQL_ORDENES + " ORDER BY o.fecha_creacion_desp DESC, o.id_orden_desp DESC", (empresa_id,))
    return [_orden_a_dict(o) for o in filas]


def detalle_orden(orden_id, empresa_id=EMPRESA_ID):
    """Orden con sus productos y su historial de estados (trazabilidad)."""
    filas = consultar(_SQL_ORDENES + " AND o.id_orden_desp = %s", (empresa_id, orden_id))
    if not filas:
        raise ValueError("La orden no existe.")
    orden = _orden_a_dict(filas[0])
    orden["productos"] = [f"{p['cantidad_orden']} × {p['nombre_prod']} ({float(p['peso_total_kg_orden']):g} kg)"
                          for p in consultar(
        """
        SELECT dt.cantidad_orden, dt.peso_total_kg_orden, pr.nombre_prod
        FROM detalle_orden dt JOIN producto pr ON pr.id_producto = dt.producto_id_producto
        WHERE dt.orden_despacho_id_orden_desp = %s ORDER BY dt.id_detalle_orden
        """, (orden_id,))]
    orden["historial"] = [{
        "fecha": fmt_fecha(h["fechayhora_orden"], con_hora=True), "estado": h["nombre_orden"],
        "comentario": h["comentario_historial_orden"] or "", "usuario": h["usuario"],
    } for h in consultar(
        """
        SELECT h.fechayhora_orden, h.comentario_historial_orden, eo.nombre_orden,
               CONCAT(u.nombre_us, ' ', u.apellido_us) AS usuario
        FROM historial_estado_orden h
        JOIN estado_orden eo ON eo.id_estado_ord = h.estado_orden_id_estado_ord
        JOIN usuario u ON u.id_usuario = h.usuario_id_usuario
        WHERE h.orden_despacho_id_orden_desp = %s
        ORDER BY h.fechayhora_orden, h.id_historial_orden
        """, (orden_id,))]
    return orden


def crear_orden(cliente_id, direccion_id, prioridad, fecha_estimada, productos, observaciones="",
                empresa_id=EMPRESA_ID, usuario_id=USUARIO_ID):
    """RF-02 / RN-01 / CP-01 / CP-02: registra una orden en estado 'Preparando'.

    productos: lista de (id_producto, cantidad). El peso se calcula con el peso
    unitario del producto, para luego controlar la capacidad del vehículo.
    Devuelve el número de despacho generado (OD-AAAA-NNNN).
    """
    if not cliente_id:
        raise ValueError("La orden debe tener un cliente asociado.")          # RN-01 / CP-02
    if not direccion_id:
        raise ValueError("Selecciona la dirección de entrega.")
    if prioridad not in reglas.PRIORIDADES:
        raise ValueError("La prioridad debe ser Alta, Media o Baja.")
    fecha_estimada = a_fecha(fecha_estimada)
    if fecha_estimada is None or fecha_estimada < date.today():
        raise ValueError("La fecha estimada de entrega no puede ser anterior a hoy.")
    productos = [(int(p), int(c)) for p, c in (productos or []) if p and c]
    if not productos:
        raise ValueError("Agrega al menos un producto a la orden.")
    if any(c <= 0 for _, c in productos):
        raise ValueError("Las cantidades deben ser mayores a cero.")

    with transaccion() as cursor:
        cursor.execute("SELECT activo_cli FROM cliente WHERE id_cliente = %s AND empresa_id_empresa = %s",
                       (cliente_id, empresa_id))
        cliente = cursor.fetchone()
        if cliente is None:
            raise ValueError("La orden debe tener un cliente asociado.")
        if cliente["activo_cli"] != "S":
            raise ValueError("El cliente está inactivo.")
        cursor.execute("SELECT COUNT(*) AS n FROM direccion WHERE id_direccion = %s AND cliente_id_cliente = %s",
                       (direccion_id, cliente_id))
        if not cursor.fetchone()["n"]:
            raise ValueError("La dirección no pertenece al cliente.")

        id_orden = siguiente_id(cursor, "orden_despacho")
        anio = date.today().year
        cursor.execute("SELECT COUNT(*) AS n FROM orden_despacho WHERE numero_despacho LIKE %s",
                       (f"OD-{anio}-%",))
        numero = f"OD-{anio}-{int(cursor.fetchone()['n']) + 1:04d}"
        cursor.execute(
            """
            INSERT INTO orden_despacho (id_orden_desp, numero_despacho, prioridad_despacho, fecha_creacion_desp,
                fecha_estimada_desp, fecha_entrega_desp, motivo_rechazo, observaciones_desp, empresa_id_empresa,
                cliente_id_cliente, estado_orden_id_estado_ord, direccion_id_direccion)
            VALUES (%s, %s, %s, NOW(), %s, NULL, NULL, %s, %s, %s, %s, %s)
            """,
            (id_orden, numero, prioridad, f"{fecha_estimada.isoformat()} 18:00:00",
             (observaciones or "").strip()[:80] or None, empresa_id, cliente_id,
             _id_por_nombre(cursor, "estado_orden", "id_estado_ord", "nombre_orden", "Preparando"), direccion_id),
        )
        for id_producto, cantidad in productos:
            cursor.execute("SELECT peso_prod FROM producto WHERE id_producto = %s AND empresa_id_empresa = %s",
                           (id_producto, empresa_id))
            producto = cursor.fetchone()
            if producto is None:
                raise ValueError("Uno de los productos no existe.")
            cursor.execute(
                "INSERT INTO detalle_orden (id_detalle_orden, cantidad_orden, peso_total_kg_orden, "
                "producto_id_producto, orden_despacho_id_orden_desp) VALUES (%s, %s, %s, %s, %s)",
                (siguiente_id(cursor, "detalle_orden"), cantidad, round(float(producto["peso_prod"]) * cantidad, 2),
                 id_producto, id_orden),
            )
        _registrar_historial(cursor, id_orden, "Preparando", "Orden creada en el panel", usuario_id)
    return numero


# ---------------------------------------------------------------------------
# 6. Planificación de rutas y seguimiento
# ---------------------------------------------------------------------------

def ordenes_por_planificar(empresa_id=EMPRESA_ID):
    """Órdenes 'Preparando' que aún no están en una ruta activa, en el orden sugerido (RN-06)."""
    ordenes = [o for o in listar_ordenes(empresa_id) if o["estado"] == "Preparando" and not o["asignada"]]
    return reglas.ordenar_entregas(ordenes)


def _ocupados(cursor_o_none, fecha, columna, empresa_id):
    """IDs de vehículos o conductores que ya tienen una ruta activa ese día."""
    sql = (f"SELECT DISTINCT r.{columna} AS id FROM ruta r "
           "JOIN estado_ruta er ON er.id_estado_ruta = r.estado_ruta_id_estado_ruta "
           "WHERE r.empresa_id_empresa = %s AND er.nombre_ruta IN ('Planificada', 'En curso') "
           "AND DATE(r.fecha_ruta) = %s")
    params = (empresa_id, fecha.isoformat())
    if cursor_o_none is None:
        return {f["id"] for f in consultar(sql, params)}
    cursor_o_none.execute(sql, params)
    return {f["id"] for f in cursor_o_none.fetchall()}


def recursos_para(fecha, empresa_id=EMPRESA_ID):
    """Vehículos y conductores con su disponibilidad para una fecha, y el motivo si no lo están.

    RN-02 / CP-04: solo se asigna un vehículo disponible. Además:
      - el vehículo no puede tener documentos vencidos (permiso, revisión técnica, SOAP);
      - el conductor debe estar activo y con la licencia vigente ese día;
      - ninguno puede tener otra ruta activa el mismo día.
    """
    fecha = a_fecha(fecha)
    veh_ocupados = _ocupados(None, fecha, "vehiculo_id_vehiculo", empresa_id)
    con_ocupados = _ocupados(None, fecha, "conductor_id_conductor", empresa_id)
    vehiculos = []
    for v in listar_vehiculos(empresa_id, hoy=fecha):
        motivo = None
        if v["estado"] == "En mantención":
            motivo = "En mantención"
        elif v["docs_vencidos"]:
            motivo = "Documentos vencidos"
        elif v["id"] in veh_ocupados:
            motivo = "Ya tiene ruta ese día"
        elif v["estado"] == "En ruta" and fecha == date.today():
            motivo = "En ruta ahora"
        vehiculos.append({**v, "disponible": motivo is None, "motivo": motivo})
    conductores = []
    for c in listar_conductores(empresa_id, hoy=fecha):
        motivo = None
        if c["estado"] == "Inactivo":
            motivo = "Inactivo"
        elif c["licencia_vencida"]:
            motivo = "Licencia vencida"
        elif c["id"] in con_ocupados:
            motivo = "Ya tiene ruta ese día"
        elif c["estado"] == "En ruta" and fecha == date.today():
            motivo = "En ruta ahora"
        conductores.append({**c, "disponible": motivo is None, "motivo": motivo})
    return vehiculos, conductores


def crear_ruta(fecha, vehiculo_id, conductor_id, orden_ids, empresa_id=EMPRESA_ID, usuario_id=USUARIO_ID):
    """Crea una ruta 'Planificada' con sus paradas en el orden recibido.

    La ruta aparece de inmediato en el celular del conductor. Las órdenes siguen
    'Preparando' hasta que él pulsa Iniciar ruta (ahí pasan a 'En ruta').
    """
    fecha = a_fecha(fecha)
    if fecha is None or fecha < date.today():
        raise ValueError("La fecha de la ruta no puede ser anterior a hoy.")
    if not vehiculo_id:
        raise ValueError("Selecciona un vehículo.")
    if not conductor_id:
        raise ValueError("Selecciona un conductor.")
    orden_ids = [int(i) for i in orden_ids or []]
    if not orden_ids:
        raise ValueError("Selecciona al menos una orden.")
    if len(set(orden_ids)) != len(orden_ids):
        raise ValueError("Una orden aparece repetida.")

    vehiculos, conductores = recursos_para(fecha, empresa_id)
    vehiculo = next((v for v in vehiculos if v["id"] == vehiculo_id), None)
    conductor = next((c for c in conductores if c["id"] == conductor_id), None)
    if vehiculo is None or conductor is None:
        raise ValueError("El vehículo o el conductor no existe.")
    if not vehiculo["disponible"]:
        raise ValueError(f"El vehículo {vehiculo['patente']} no está disponible: {vehiculo['motivo']}.")
    if not conductor["disponible"]:
        raise ValueError(f"{conductor['nombre']} no está disponible: {conductor['motivo']}.")

    pendientes = {o["id"]: o for o in ordenes_por_planificar(empresa_id)}
    faltan = [i for i in orden_ids if i not in pendientes]
    if faltan:
        raise ValueError("Algunas órdenes ya no están disponibles para planificar. Actualiza la página.")
    peso = sum(pendientes[i]["peso"] for i in orden_ids)
    if peso > vehiculo["capacidad_kg"]:
        raise ValueError(f"La carga ({reglas.fmt_miles(peso)} kg) supera la capacidad de "
                         f"{vehiculo['patente']} ({reglas.fmt_miles(vehiculo['capacidad_kg'])} kg).")

    with transaccion() as cursor:
        # Se vuelve a comprobar dentro de la transacción por si otro usuario planificó al mismo tiempo
        if vehiculo_id in _ocupados(cursor, fecha, "vehiculo_id_vehiculo", empresa_id) or \
           conductor_id in _ocupados(cursor, fecha, "conductor_id_conductor", empresa_id):
            raise ValueError("El vehículo o el conductor acaba de ser asignado a otra ruta.")
        id_ruta = siguiente_id(cursor, "ruta")
        cursor.execute(
            """
            INSERT INTO ruta (id_ruta, fecha_ruta, hora_inicio_ruta, hora_fin_ruta, km_inicial_ruta, km_final_ruta,
                              distancia_ruta, costo_ruta, empresa_id_empresa, estado_ruta_id_estado_ruta,
                              conductor_id_conductor, vehiculo_id_vehiculo)
            VALUES (%s, %s, NULL, NULL, NULL, NULL, NULL, NULL, %s, %s, %s, %s)
            """,
            (id_ruta, f"{fecha.isoformat()} 00:00:00", empresa_id,
             _id_por_nombre(cursor, "estado_ruta", "id_estado_ruta", "nombre_ruta", "Planificada"),
             conductor_id, vehiculo_id),
        )
        for secuencia, id_orden in enumerate(orden_ids, start=1):
            cursor.execute(
                "INSERT INTO parada_ruta (id_parada, secuencia_parada, hora_parada, hora_entrega_parada, "
                "resultado_parada, orden_despacho_id_orden_desp, ruta_id_ruta) "
                "VALUES (%s, %s, NULL, NULL, 'Pendiente', %s, %s)",
                (siguiente_id(cursor, "parada_ruta"), secuencia, id_orden, id_ruta),
            )
            _registrar_historial(cursor, id_orden, "Preparando", f"Asignada a ruta {id_ruta}", usuario_id)
    return id_ruta


def cancelar_ruta(ruta_id, empresa_id=EMPRESA_ID):
    """Cancela una ruta que aún no comienza: sus órdenes vuelven a quedar por planificar."""
    with transaccion() as cursor:
        cursor.execute(
            "SELECT er.nombre_ruta AS estado FROM ruta r JOIN estado_ruta er "
            "ON er.id_estado_ruta = r.estado_ruta_id_estado_ruta WHERE r.id_ruta = %s AND r.empresa_id_empresa = %s "
            "FOR UPDATE",
            (ruta_id, empresa_id),
        )
        ruta = cursor.fetchone()
        if ruta is None:
            raise ValueError("La ruta no existe.")
        if ruta["estado"] != "Planificada":
            raise ValueError("Solo se puede cancelar una ruta planificada.")
        cursor.execute("UPDATE ruta SET estado_ruta_id_estado_ruta = %s WHERE id_ruta = %s",
                       (_id_por_nombre(cursor, "estado_ruta", "id_estado_ruta", "nombre_ruta", "Cancelada"), ruta_id))


def rutas_activas(empresa_id=EMPRESA_ID):
    """Seguimiento por trabajador: rutas planificadas y en curso con su avance."""
    rutas = consultar(
        """
        SELECT r.id_ruta, r.fecha_ruta, r.hora_inicio_ruta, er.nombre_ruta AS estado,
               CONCAT(u.nombre_us, ' ', u.apellido_us) AS conductor, v.patente_vehiculo
        FROM ruta r
        JOIN estado_ruta er ON er.id_estado_ruta = r.estado_ruta_id_estado_ruta
        JOIN conductor c ON c.id_conductor = r.conductor_id_conductor
        JOIN usuario u ON u.id_usuario = c.usuario_id_usuario
        JOIN vehiculo v ON v.id_vehiculo = r.vehiculo_id_vehiculo
        WHERE r.empresa_id_empresa = %s AND er.nombre_ruta IN ('Planificada', 'En curso')
        ORDER BY (er.nombre_ruta = 'En curso') DESC, r.fecha_ruta, r.id_ruta
        """,
        (empresa_id,),
    )
    paradas = consultar(
        """
        SELECT pr.ruta_id_ruta AS id_ruta, pr.secuencia_parada, pr.resultado_parada, o.numero_despacho,
               co.nombre_comuna, d.id_direccion, d.calle, d.numero_calle,
               CONCAT(cl.nombre_cli, ' ', cl.apellido_cli) AS cliente
        FROM parada_ruta pr
        JOIN cliente cl ON cl.id_cliente = (SELECT o2.cliente_id_cliente FROM orden_despacho o2
                                            WHERE o2.id_orden_desp = pr.orden_despacho_id_orden_desp)
        JOIN orden_despacho o ON o.id_orden_desp = pr.orden_despacho_id_orden_desp
        JOIN direccion d ON d.id_direccion = o.direccion_id_direccion
        JOIN comuna co ON co.id_comuna = d.comuna_id_comuna
        WHERE o.empresa_id_empresa = %s
        ORDER BY pr.secuencia_parada
        """,
        (empresa_id,),
    )
    base = bodega(empresa_id)
    resultado = []
    for r in rutas:
        p_r = [p for p in paradas if p["id_ruta"] == r["id_ruta"]]
        hechas = sum(p["resultado_parada"] != "Pendiente" for p in p_r)
        puntos = [reglas.coord_de(p["nombre_comuna"], p["id_direccion"]) for p in p_r]
        resultado.append({
            "id": r["id_ruta"], "estado": r["estado"], "fecha": fmt_fecha(r["fecha_ruta"]),
            "inicio": a_fecha_hora(r["hora_inicio_ruta"]).strftime("%H:%M") if r["hora_inicio_ruta"] else "—",
            "conductor": r["conductor"], "patente": r["patente_vehiculo"],
            "total": len(p_r), "hechas": hechas,
            "entregadas": sum(p["resultado_parada"] == "Entregado" for p in p_r),
            "rechazadas": sum(p["resultado_parada"] == "Rechazado" for p in p_r),
            "avance": hechas / len(p_r) if p_r else 0,
            "paradas": [{"n": p["secuencia_parada"], "orden": p["numero_despacho"], "comuna": p["nombre_comuna"],
                         "resultado": p["resultado_parada"], "cliente": p["cliente"],
                         "direccion": f"{p['calle']} {p['numero_calle']}, {p['nombre_comuna']}",
                         "coord": punto} for p, punto in zip(p_r, puntos)],
            "km_estimados": round(reglas.distancia_recorrido([base["coord"]] + puntos)),
            "maps_url": enlace_google_maps(base["direccion"],
                                           [f"{p['calle']} {p['numero_calle']}, {p['nombre_comuna']}" for p in p_r]),
        })
    return resultado


def bodega(empresa_id=EMPRESA_ID):
    """Dirección y coordenada aproximada de la bodega (punto de partida de las rutas)."""
    filas = consultar("SELECT direccion_emp FROM empresa WHERE id_empresa = %s", (empresa_id,))
    direccion = (filas[0]["direccion_emp"] if filas else "") or ""
    comuna = direccion.split(",")[-1].strip() if "," in direccion else ""
    return {"direccion": direccion, "coord": reglas.coord_de(comuna) or reglas.COORD_COMUNA["Santiago"]}


def enlace_google_maps(origen, destinos):
    """Enlace gratuito de Google Maps (sin clave) con la bodega como origen y las paradas en orden.

    Google Maps acepta hasta 9 puntos intermedios por enlace; si hay más, la ruta
    se debe dividir en tramos (riesgo R7 del informe).
    """
    if not destinos:
        return None
    chile = lambda d: quote(f"{d}, Chile")
    url = f"https://www.google.com/maps/dir/?api=1&travelmode=driving&origin={chile(origen)}" \
          f"&destination={chile(destinos[-1])}"
    intermedios = destinos[:-1][:9]
    if intermedios:
        url += "&waypoints=" + quote("|".join(f"{d}, Chile" for d in intermedios))
    return url


# ---------------------------------------------------------------------------
# 7. Reportes e indicadores
# ---------------------------------------------------------------------------

def reporte(desde, hasta, empresa_id=EMPRESA_ID):
    """RF-19 a RF-22 / CP-09: indicadores del período [desde, hasta] (ambos inclusive).

    Las órdenes se cuentan por su fecha de creación; los costos por la fecha
    de la carga o de la mantención; los km por las rutas finalizadas en el período.
    """
    desde, hasta = a_fecha(desde), a_fecha(hasta)
    if desde is None or hasta is None:
        raise ValueError("Indica las dos fechas del período.")
    if desde > hasta:
        raise ValueError("La fecha 'desde' debe ser anterior a 'hasta'.")
    rango = (f"{desde.isoformat()} 00:00:00", f"{hasta.isoformat()} 23:59:59")

    ordenes = [o for o in listar_ordenes(empresa_id) if rango[0] <= o["creada_iso"] <= rango[1]]
    por_estado = {e: sum(o["estado"] == e for o in ordenes) for e in ("Preparando", "En ruta", "Entregado", "Rechazado")}
    cerradas = por_estado["Entregado"] + por_estado["Rechazado"]
    motivos = {}
    for o in ordenes:
        if o["estado"] == "Rechazado":
            motivos[o["motivo"] or "Sin motivo"] = motivos.get(o["motivo"] or "Sin motivo", 0) + 1

    # Entregas por día (por fecha de entrega o, si fue rechazada, por su fecha estimada)
    entregas_dia = {}
    for o in listar_ordenes(empresa_id):
        if o["estado"] == "Entregado" and o["entregada"] != "—":
            dia = o["entregada"][:10]
        elif o["estado"] == "Rechazado":
            dia = o["estimada"]
        else:
            continue
        d = datetime.strptime(dia, "%d/%m/%Y").date()
        if desde <= d <= hasta:
            entregas_dia.setdefault(d, {"Entregado": 0, "Rechazado": 0})[o["estado"]] += 1

    combustible = consultar(
        """
        SELECT v.patente_vehiculo AS patente, SUM(cc.costo_carga_comb) AS costo, SUM(cc.litros_carga_comb) AS litros
        FROM carga_combustible cc JOIN vehiculo v ON v.id_vehiculo = cc.vehiculo_id_vehiculo
        WHERE v.empresa_id_empresa = %s AND cc.fecha_carga_comb BETWEEN %s AND %s
        GROUP BY v.patente_vehiculo
        """,
        (empresa_id, *rango),
    )
    mantencion = consultar(
        """
        SELECT v.patente_vehiculo AS patente, SUM(m.costo_mant) AS costo, COUNT(*) AS n
        FROM mantencion m JOIN vehiculo v ON v.id_vehiculo = m.vehiculo_id_vehiculo
        WHERE v.empresa_id_empresa = %s AND m.fecha_mant BETWEEN %s AND %s
        GROUP BY v.patente_vehiculo
        """,
        (empresa_id, desde.isoformat(), hasta.isoformat()),
    )
    rutas = consultar(
        """
        SELECT COUNT(*) AS n, COALESCE(SUM(r.distancia_ruta), 0) AS km, AVG(r.costo_ruta) AS costo_ruta
        FROM ruta r JOIN estado_ruta er ON er.id_estado_ruta = r.estado_ruta_id_estado_ruta
        WHERE r.empresa_id_empresa = %s AND er.nombre_ruta = 'Finalizada' AND r.fecha_ruta BETWEEN %s AND %s
        """,
        (empresa_id, *rango),
    )[0]

    patentes = sorted({c["patente"] for c in combustible} | {m["patente"] for m in mantencion})
    costo_vehiculo = [{
        "patente": p,
        "combustible": float(next((c["costo"] for c in combustible if c["patente"] == p), 0) or 0),
        "mantencion": float(next((m["costo"] for m in mantencion if m["patente"] == p), 0) or 0),
    } for p in patentes]
    total_comb = sum(c["combustible"] for c in costo_vehiculo)
    total_mant = sum(c["mantencion"] for c in costo_vehiculo)
    km = float(rutas["km"] or 0)

    vehiculos = listar_vehiculos(empresa_id)
    return {
        "empresa": nombre_empresa(empresa_id),
        "desde": desde, "hasta": hasta,
        "ordenes": len(ordenes),
        "por_estado": por_estado,
        "tasa_entrega": round(100 * por_estado["Entregado"] / cerradas) if cerradas else None,
        "a_tiempo": (round(100 * sum(bool(o["a_tiempo"]) for o in ordenes if o["estado"] == "Entregado")
                           / por_estado["Entregado"]) if por_estado["Entregado"] else None),
        "costo_promedio_ruta": float(rutas["costo_ruta"]) if rutas["costo_ruta"] is not None else None,
        "motivos_rechazo": sorted(motivos.items(), key=lambda x: -x[1]),
        "entregas_por_dia": [{"dia": d, **v} for d, v in sorted(entregas_dia.items())],
        "rutas_finalizadas": int(rutas["n"] or 0),
        "km_recorridos": km,
        "costo_combustible": total_comb,
        "litros": sum(float(c["litros"] or 0) for c in combustible),
        "costo_mantencion": total_mant,
        "mantenciones": sum(int(m["n"]) for m in mantencion),
        "costo_total": total_comb + total_mant,
        "costo_por_km": (total_comb + total_mant) / km if km else None,
        "costo_por_vehiculo": costo_vehiculo,
        "mantenciones_proximas": [v for v in vehiculos if v["nivel"] != "correcto"],
        "alertas": listar_alertas(empresa_id),
    }


def resumen_inicio(empresa_id=EMPRESA_ID):
    """Datos del panel de inicio (RF-18) en una sola llamada."""
    vehiculos = listar_vehiculos(empresa_id)
    conductores = listar_conductores(empresa_id)
    ordenes = listar_ordenes(empresa_id)
    return {
        "empresa": nombre_empresa(empresa_id),
        "vehiculos": vehiculos,
        "conductores": conductores,
        "ordenes": ordenes,
        "rutas": rutas_activas(empresa_id),
        "alertas": listar_alertas(empresa_id),
        "por_planificar": sum(o["estado"] == "Preparando" and not o["asignada"] for o in ordenes),
    }



# ---------------------------------------------------------------------------
# 8. Acceso al panel, avisos en tiempo real y mantenedores
# ---------------------------------------------------------------------------

HASH_DE_PRUEBA = "HASH_DE_PRUEBA_REEMPLAZAR"
ROLES_PANEL = {1: "Administrador", 2: "Despachador"}


def _clave_correcta(clave, hash_guardado):
    """Mismo criterio que la app de conductores: SHA-256, o la clave de demostración."""
    if hash_guardado == HASH_DE_PRUEBA:
        demo = os.getenv("LOGIFLEET_CLAVE_DEMO", "logifleet123")
        return bool(demo) and hmac.compare_digest(clave or "", demo)
    calculado = hashlib.sha256((clave or "").encode("utf-8")).hexdigest()
    return hmac.compare_digest(calculado, (hash_guardado or "").lower())


def autenticar_panel(email, clave):
    """Administrador o despachador activo. Devuelve sus datos (sin la clave) o None."""
    filas = consultar(
        """
        SELECT u.id_usuario, u.nombre_us, u.apellido_us, u.password_hash, u.rol_id_rol, u.empresa_id_empresa
        FROM usuario u
        WHERE LOWER(u.email_us) = LOWER(%s) AND u.activo_us = 'S' AND u.rol_id_rol IN (1, 2)
        """,
        ((email or "").strip(),),
    )
    if not filas or not _clave_correcta(clave, filas[0]["password_hash"]):
        return None
    u = filas[0]
    return {"usuario_id": u["id_usuario"], "nombre": f"{u['nombre_us']} {u['apellido_us']}",
            "rol_id": u["rol_id_rol"], "rol": ROLES_PANEL[u["rol_id_rol"]], "empresa_id": u["empresa_id_empresa"]}


def ultimo_evento(empresa_id=EMPRESA_ID):
    filas = consultar(
        "SELECT COALESCE(MAX(h.id_historial_orden), 0) AS id FROM historial_estado_orden h "
        "JOIN orden_despacho o ON o.id_orden_desp = h.orden_despacho_id_orden_desp WHERE o.empresa_id_empresa = %s",
        (empresa_id,),
    )
    return int(filas[0]["id"])


def novedades(desde_id, empresa_id=EMPRESA_ID):
    """Cambios de estado registrados por los conductores después de desde_id (avisos en vivo)."""
    filas = consultar(
        """
        SELECT h.id_historial_orden AS id, eo.nombre_orden AS estado, o.numero_despacho, h.comentario_historial_orden,
               CONCAT(u.nombre_us, ' ', u.apellido_us) AS quien, u.rol_id_rol
        FROM historial_estado_orden h
        JOIN estado_orden eo ON eo.id_estado_ord = h.estado_orden_id_estado_ord
        JOIN orden_despacho o ON o.id_orden_desp = h.orden_despacho_id_orden_desp
        JOIN usuario u ON u.id_usuario = h.usuario_id_usuario
        WHERE o.empresa_id_empresa = %s AND h.id_historial_orden > %s
        ORDER BY h.id_historial_orden
        """,
        (empresa_id, desde_id),
    )
    texto = {"En ruta": "salió a ruta con", "Entregado": "entregó", "Rechazado": "no pudo entregar"}
    avisos = []
    for f in filas:
        if f["rol_id_rol"] != 3 or f["estado"] not in texto:
            continue
        mensaje = f"{f['quien']} {texto[f['estado']]} {f['numero_despacho']}"
        if f["estado"] == "Rechazado" and f["comentario_historial_orden"]:
            mensaje += f" ({f['comentario_historial_orden'].replace('Rechazada: ', '')})"
        avisos.append({"id": f["id"], "estado": f["estado"], "mensaje": mensaje})
    return avisos


def tipos_vehiculo():
    return {t["id_tipo_vehiculo"]: t["nombre_vehiculo"]
            for t in consultar("SELECT id_tipo_vehiculo, nombre_vehiculo FROM tipo_vehiculo ORDER BY id_tipo_vehiculo")}


def crear_vehiculo(patente, marca, modelo, anio, capacidad_kg, combustible, odometro, tipo_id,
                   empresa_id=EMPRESA_ID):
    """RF-10: registra un vehículo 'Disponible' y le crea su plan de cambio de aceite
    (cada 10.000 km o 180 días) para que entre de inmediato al sistema de alertas."""
    patente = reglas.validar_patente(patente)
    marca, modelo = (marca or "").strip(), (modelo or "").strip()
    if not marca or not modelo:
        raise ValueError("Marca y modelo son obligatorios.")
    anio = int(anio or 0)
    if not 1990 <= anio <= date.today().year + 1:
        raise ValueError("El año del vehículo no es válido.")
    if not capacidad_kg or float(capacidad_kg) <= 0:
        raise ValueError("La capacidad de carga debe ser mayor a cero.")
    if odometro is None or float(odometro) < 0:
        raise ValueError("El kilometraje no puede ser negativo.")
    if combustible not in ("Diésel", "Bencina", "Eléctrico"):
        raise ValueError("Combustible no válido.")
    with transaccion() as cursor:
        cursor.execute("SELECT COUNT(*) AS n FROM vehiculo WHERE patente_vehiculo = %s", (patente,))
        if cursor.fetchone()["n"]:
            raise ValueError(f"Ya existe un vehículo con la patente {patente}.")
        id_v = siguiente_id(cursor, "vehiculo")
        cursor.execute(
            "INSERT INTO vehiculo (id_vehiculo, patente_vehiculo, marca_vehiculo, modelo_vehiculo, `año_vehiculo`, "
            "capacidad_kg_vehiculo, tipo_combustible_vehiculo, odometro_actual_vehiculo, estado_vehiculo, "
            "empresa_id_empresa, tipo_vehiculo_id_tipo_vehiculo) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'Disponible', %s, %s)",
            (id_v, patente, marca[:30], modelo[:20], anio, int(float(capacidad_kg)), combustible, float(odometro),
             empresa_id, tipo_id),
        )
        cursor.execute(
            "INSERT INTO plan_mantencion (id_plan_mant, cada_km, cada_dias, km_ultimo_mant, fecha_ultimo_mant, "
            "vehiculo_id_vehiculo, tipo_mantencion_id_tipo_mant) VALUES (%s, '10000', 180, %s, %s, %s, 1)",
            (siguiente_id(cursor, "plan_mantencion"), float(odometro), date.today().isoformat(), id_v),
        )
    return patente


def actualizar_vehiculo(vehiculo_id, marca, modelo, capacidad_kg, odometro, empresa_id=EMPRESA_ID):
    """RF-11 / CP-07: edita la ficha. El odómetro nunca puede retroceder."""
    with transaccion() as cursor:
        cursor.execute("SELECT odometro_actual_vehiculo FROM vehiculo WHERE id_vehiculo = %s "
                       "AND empresa_id_empresa = %s FOR UPDATE", (vehiculo_id, empresa_id))
        actual = cursor.fetchone()
        if actual is None:
            raise ValueError("El vehículo no existe.")
        if float(odometro) < float(actual["odometro_actual_vehiculo"]):
            raise ValueError(f"El kilometraje no puede retroceder: el actual es "
                             f"{reglas.fmt_km(actual['odometro_actual_vehiculo'])}.")
        if not (marca or "").strip() or not (modelo or "").strip():
            raise ValueError("Marca y modelo son obligatorios.")
        if not capacidad_kg or float(capacidad_kg) <= 0:
            raise ValueError("La capacidad de carga debe ser mayor a cero.")
        cursor.execute(
            "UPDATE vehiculo SET marca_vehiculo = %s, modelo_vehiculo = %s, capacidad_kg_vehiculo = %s, "
            "odometro_actual_vehiculo = %s WHERE id_vehiculo = %s",
            (marca.strip()[:30], modelo.strip()[:20], int(float(capacidad_kg)), float(odometro), vehiculo_id),
        )


def crear_conductor(nombre, apellido, email, telefono, clase_licencia, vence_licencia, clave, empresa_id=EMPRESA_ID):
    """RF-16 / RF-24: crea el usuario (rol Conductor, clave en SHA-256) y su ficha de conductor."""
    nombre, apellido, email = (nombre or "").strip(), (apellido or "").strip(), (email or "").strip().lower()
    if not nombre or not apellido:
        raise ValueError("Nombre y apellido son obligatorios.")
    if "@" not in email or "." not in email.split("@")[-1]:
        raise ValueError("El correo no tiene un formato válido.")
    if clase_licencia not in ("A1", "A2", "A3", "A4", "A5", "B"):
        raise ValueError("Clase de licencia no válida.")
    vence = a_fecha(vence_licencia)
    if vence is None or vence <= date.today():
        raise ValueError("La licencia debe estar vigente.")
    telefono = (telefono or "").strip()
    if len(telefono) < 8:
        raise ValueError("Indica un teléfono de contacto.")
    if len(clave or "") < 8:
        raise ValueError("La clave debe tener al menos 8 caracteres.")
    with transaccion() as cursor:
        cursor.execute("SELECT COUNT(*) AS n FROM usuario WHERE LOWER(email_us) = %s", (email,))
        if cursor.fetchone()["n"]:
            raise ValueError("Ya existe un usuario con ese correo.")
        id_u = siguiente_id(cursor, "usuario")
        cursor.execute(
            "INSERT INTO usuario (id_usuario, nombre_us, apellido_us, email_us, password_hash, activo_us, "
            "fecha_creacion_us, rol_id_rol, empresa_id_empresa) VALUES (%s, %s, %s, %s, %s, 'S', %s, 3, %s)",
            (id_u, nombre[:100], apellido[:100], email[:120], hashlib.sha256(clave.encode("utf-8")).hexdigest(),
             date.today().isoformat(), empresa_id),
        )
        cursor.execute(
            "INSERT INTO conductor (id_conductor, clase_licencia_conductor, fecha_vencimiento_licencia, "
            "telefono_conductor, estado_conductor, usuario_id_usuario) VALUES (%s, %s, %s, %s, 'Disponible', %s)",
            (siguiente_id(cursor, "conductor"), clase_licencia, vence.isoformat(), telefono[:15], id_u),
        )
    return email


def actualizar_cliente(cliente_id, nombre, apellido, email, telefono, activo, empresa_id=EMPRESA_ID):
    """RF-01: edita los datos de contacto del cliente y lo activa o desactiva."""
    nombre, apellido = (nombre or "").strip(), (apellido or "").strip()
    if not nombre or not apellido:
        raise ValueError("Nombre y apellido son obligatorios.")
    email = (email or "").strip()
    if email in ("—",):
        email = ""
    if email and ("@" not in email or "." not in email.split("@")[-1]):
        raise ValueError("El correo no tiene un formato válido.")
    telefono = (telefono or "").strip()
    if telefono == "—":
        telefono = ""
    with transaccion() as cursor:
        cursor.execute(
            "UPDATE cliente SET nombre_cli = %s, apellido_cli = %s, email_cli = %s, `teléfono_cli` = %s, "
            "activo_cli = %s WHERE id_cliente = %s AND empresa_id_empresa = %s",
            (nombre[:100], apellido[:100], email[:120] or None, telefono[:20] or None, "S" if activo else "N",
             cliente_id, empresa_id),
        )
