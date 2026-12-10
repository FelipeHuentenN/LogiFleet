"""Acceso a la base de datos MySQL de LogiFleet para la app de TRABAJADORES (conductores).

Usa el mismo esquema que la app de administración
(database/logifleet_estructura_mysql.sql), sin modificarlo.

La conexión se configura con variables de entorno (igual que la app principal):

    LOGIFLEET_DB_HOST      (por defecto: localhost)
    LOGIFLEET_DB_PORT      (por defecto: 3306)
    LOGIFLEET_DB_USER      (por defecto: root)
    LOGIFLEET_DB_PASSWORD  (por defecto: vacío)
    LOGIFLEET_DB_NAME      (por defecto: logifleet_db)
    LOGIFLEET_CLAVE_DEMO   clave temporal para usuarios cuyo password_hash aún es el
                           valor de prueba del script de datos (por defecto: logifleet123).
                           Déjala vacía ("") para desactivar este acceso de demostración.

Organización del archivo:
    1. Conexión y utilidades (consultar, transaccion, siguiente_id)
    2. Formato de datos para mostrar en pantalla
    3. Autenticación
    4. Consultas de lectura (ruta, paradas, combustible)
    5. Acciones de escritura (iniciar ruta, registrar entrega, finalizar ruta, cargar combustible)
"""
import hashlib
import hmac
import os
from contextlib import contextmanager

import pymysql
from pymysql.cursors import DictCursor

# Valor que trae el script de datos de prueba en usuario.password_hash.
HASH_DE_PRUEBA = "HASH_DE_PRUEBA_REEMPLAZAR"

# Rol "Conductor" definido en la tabla rol (id_rol = 3). Solo ellos usan esta app.
ROL_CONDUCTOR = 3

# Tablas/columnas autorizadas para calcular el siguiente ID (ver siguiente_id).
# El esquema no usa AUTO_INCREMENT, por eso los IDs se calculan a mano.
_TABLAS_CON_ID = {
    "historial_estado_orden": "id_historial_orden",
    "carga_combustible": "id_carga_comb",
}


# ---------------------------------------------------------------------------
# 1. Conexión y utilidades
# ---------------------------------------------------------------------------

def conectar():
    """Abre una conexión nueva a MySQL con los datos de las variables de entorno."""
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
    """Ejecuta un SELECT y devuelve todas las filas como lista de diccionarios."""
    conexion = conectar()
    try:
        with conexion.cursor() as cursor:
            cursor.execute(sql, params)
            return cursor.fetchall()
    finally:
        conexion.close()


@contextmanager
def transaccion():
    """Entrega un cursor dentro de una transacción.

    Si el bloque termina bien se hace COMMIT; si ocurre cualquier error se hace
    ROLLBACK, así nunca quedan datos a medias (por ejemplo, una entrega marcada
    en la parada pero sin su registro en el historial).
    """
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


def siguiente_id(cursor, tabla):
    """Calcula MAX(id) + 1 para tablas sin AUTO_INCREMENT.

    Solo acepta las tablas de _TABLAS_CON_ID: el nombre de tabla se inserta en
    el SQL, por eso se valida contra una lista fija (evita inyección SQL).
    FOR UPDATE bloquea el cálculo mientras dura la transacción, para que dos
    conductores no obtengan el mismo ID al mismo tiempo.
    """
    columna = _TABLAS_CON_ID[tabla]
    cursor.execute(f"SELECT COALESCE(MAX({columna}), 0) + 1 AS siguiente FROM {tabla} FOR UPDATE")
    return cursor.fetchone()["siguiente"]


def id_estado(cursor, tabla, columna_nombre, columna_id, nombre):
    """Busca el ID de un estado por su nombre (evita escribir IDs fijos en el código)."""
    cursor.execute(f"SELECT {columna_id} AS id FROM {tabla} WHERE {columna_nombre} = %s", (nombre,))
    fila = cursor.fetchone()
    if fila is None:
        raise ValueError(f"No existe el estado '{nombre}' en la base de datos.")
    return fila["id"]


def registrar_historial(cursor, id_orden, id_usuario, estado_orden, comentario):
    """Agrega una fila a historial_estado_orden (trazabilidad de cada orden).

    comentario_historial_orden es VARCHAR(40), por eso se recorta a 40 caracteres.
    """
    cursor.execute(
        """
        INSERT INTO historial_estado_orden
            (id_historial_orden, fechayhora_orden, comentario_historial_orden,
             usuario_id_usuario, estado_orden_id_estado_ord, orden_despacho_id_orden_desp)
        VALUES (%s, NOW(), %s, %s, %s, %s)
        """,
        (siguiente_id(cursor, "historial_estado_orden"), comentario[:40], id_usuario,
         id_estado(cursor, "estado_orden", "nombre_orden", "id_estado_ord", estado_orden), id_orden),
    )


# ---------------------------------------------------------------------------
# 2. Formato (mismo estilo que la app de administración)
# ---------------------------------------------------------------------------

def formato_fecha(valor, con_hora=False):
    if valor is None:
        return "Sin registro"
    return valor.strftime("%d/%m/%Y %H:%M" if con_hora else "%d/%m/%Y")


def formato_hora(valor):
    return "—" if valor is None else valor.strftime("%H:%M")


def formato_pesos(monto):
    """Pesos chilenos con punto de miles: 40502.4 -> '$40.502'."""
    return "$" + f"{round(float(monto)):,}".replace(",", ".")


def formato_km(km):
    return f"{int(km):,}".replace(",", ".") + " km"


# ---------------------------------------------------------------------------
# 3. Autenticación
# ---------------------------------------------------------------------------

def _clave_correcta(clave, hash_guardado):
    """Compara la clave ingresada con el hash guardado en la BD.

    - Normal: password_hash guarda SHA-256 en hexadecimal (se genera en MySQL con
      SHA2('clave', 256), ver README).
    - Demostración: si el hash sigue siendo el valor de prueba del script de datos,
      se acepta LOGIFLEET_CLAVE_DEMO. Sirve para probar la app antes de definir claves reales.

    hmac.compare_digest compara en tiempo constante (buena práctica contra ataques de tiempo).
    """
    if hash_guardado == HASH_DE_PRUEBA:
        clave_demo = os.getenv("LOGIFLEET_CLAVE_DEMO", "logifleet123")
        return bool(clave_demo) and hmac.compare_digest(clave, clave_demo)
    calculado = hashlib.sha256(clave.encode("utf-8")).hexdigest()
    return hmac.compare_digest(calculado, (hash_guardado or "").lower())


def autenticar(email, clave):
    """Valida email + clave de un conductor. Devuelve sus datos o None si no es válido.

    Solo entran usuarios activos con rol Conductor que además tengan ficha en la
    tabla conductor y no estén marcados como 'Inactivo'.
    """
    filas = consultar(
        """
        SELECT u.id_usuario, u.nombre_us, u.apellido_us, u.password_hash,
               u.empresa_id_empresa, c.id_conductor
        FROM usuario u
        JOIN conductor c ON c.usuario_id_usuario = u.id_usuario
        WHERE LOWER(u.email_us) = LOWER(%s)
          AND u.activo_us = 'S'
          AND u.rol_id_rol = %s
          AND c.estado_conductor <> 'Inactivo'
        """,
        (email.strip(), ROL_CONDUCTOR),
    )
    if not filas or not _clave_correcta(clave, filas[0]["password_hash"]):
        return None
    u = filas[0]
    return {
        "usuario_id": u["id_usuario"],
        "conductor_id": u["id_conductor"],
        "empresa_id": u["empresa_id_empresa"],
        "nombre": f"{u['nombre_us']} {u['apellido_us']}",
    }


# ---------------------------------------------------------------------------
# 4. Consultas de lectura
# ---------------------------------------------------------------------------

def obtener_ruta_actual(conductor_id):
    """Ruta vigente del conductor, o None si no tiene.

    Criterio: la ruta 'En curso' y, si no hay ninguna, la 'Planificada' más próxima.
    Las rutas Finalizadas y Canceladas no se consideran.
    """
    filas = consultar(
        """
        SELECT r.id_ruta, r.fecha_ruta, r.hora_inicio_ruta, r.km_inicial_ruta,
               er.nombre_ruta AS estado,
               v.id_vehiculo, v.patente_vehiculo, v.marca_vehiculo, v.modelo_vehiculo,
               v.odometro_actual_vehiculo
        FROM ruta r
        JOIN estado_ruta er ON er.id_estado_ruta = r.estado_ruta_id_estado_ruta
        JOIN vehiculo v ON v.id_vehiculo = r.vehiculo_id_vehiculo
        WHERE r.conductor_id_conductor = %s
          AND er.nombre_ruta IN ('En curso', 'Planificada')
        ORDER BY (er.nombre_ruta = 'En curso') DESC, r.fecha_ruta ASC, r.id_ruta ASC
        LIMIT 1
        """,
        (conductor_id,),
    )
    if not filas:
        return None
    r = filas[0]
    return {
        "id": r["id_ruta"],
        "estado": r["estado"],
        "fecha": formato_fecha(r["fecha_ruta"]),
        "inicio": formato_hora(r["hora_inicio_ruta"]),
        "km_inicial": r["km_inicial_ruta"],
        "vehiculo_id": r["id_vehiculo"],
        "patente": r["patente_vehiculo"],
        "modelo": f"{r['marca_vehiculo']} {r['modelo_vehiculo']}",
        "odometro": int(r["odometro_actual_vehiculo"]),
    }


def listar_paradas(ruta_id):
    """Paradas de una ruta en orden de visita, con cliente, dirección y productos."""
    paradas = consultar(
        """
        SELECT p.id_parada, p.secuencia_parada, p.resultado_parada, p.hora_entrega_parada,
               o.id_orden_desp, o.numero_despacho, o.prioridad_despacho, o.motivo_rechazo,
               o.observaciones_desp,
               CONCAT(cl.nombre_cli, ' ', cl.apellido_cli) AS cliente,
               cl.`teléfono_cli` AS telefono,
               d.calle, d.numero_calle, d.referencia, co.nombre_comuna
        FROM parada_ruta p
        JOIN orden_despacho o ON o.id_orden_desp = p.orden_despacho_id_orden_desp
        JOIN cliente cl ON cl.id_cliente = o.cliente_id_cliente
        JOIN direccion d ON d.id_direccion = o.direccion_id_direccion
        JOIN comuna co ON co.id_comuna = d.comuna_id_comuna
        WHERE p.ruta_id_ruta = %s
        ORDER BY p.secuencia_parada
        """,
        (ruta_id,),
    )

    # Productos de todas las órdenes de la ruta en una sola consulta
    detalle = consultar(
        """
        SELECT dt.orden_despacho_id_orden_desp AS id_orden, dt.cantidad_orden, pr.nombre_prod
        FROM detalle_orden dt
        JOIN producto pr ON pr.id_producto = dt.producto_id_producto
        JOIN parada_ruta p ON p.orden_despacho_id_orden_desp = dt.orden_despacho_id_orden_desp
        WHERE p.ruta_id_ruta = %s
        ORDER BY dt.id_detalle_orden
        """,
        (ruta_id,),
    )

    resultado = []
    for p in paradas:
        productos = [f"{d['cantidad_orden']} × {d['nombre_prod']}"
                     for d in detalle if d["id_orden"] == p["id_orden_desp"]]
        resultado.append({
            "id": p["id_parada"],
            "secuencia": p["secuencia_parada"],
            "resultado": p["resultado_parada"] or "Pendiente",
            "hora_entrega": formato_hora(p["hora_entrega_parada"]),
            "orden": p["numero_despacho"],
            "prioridad": p["prioridad_despacho"],
            "motivo_rechazo": p["motivo_rechazo"],
            "observaciones": p["observaciones_desp"],
            "cliente": p["cliente"],
            "telefono": p["telefono"],
            "direccion": f"{p['calle']} {p['numero_calle']}, {p['nombre_comuna']}",
            "comuna": p["nombre_comuna"],
            "referencia": p["referencia"],
            "productos": productos,
        })
    return resultado


def obtener_direccion_base(empresa_id):
    """Dirección de la empresa: punto de salida del recorrido en el mapa."""
    filas = consultar("SELECT direccion_emp FROM empresa WHERE id_empresa = %s", (empresa_id,))
    return filas[0]["direccion_emp"] if filas else None


def listar_cargas(conductor_id, limite=10):
    """Últimas cargas de combustible registradas por el conductor."""
    cargas = consultar(
        """
        SELECT cc.fecha_carga_comb, cc.litros_carga_comb, cc.costo_carga_comb,
               cc.odometro_carga_comb, v.patente_vehiculo
        FROM carga_combustible cc
        JOIN vehiculo v ON v.id_vehiculo = cc.vehiculo_id_vehiculo
        WHERE cc.conductor_id_conductor = %s
        ORDER BY cc.fecha_carga_comb DESC, cc.id_carga_comb DESC
        LIMIT %s
        """,
        (conductor_id, limite),
    )
    return [{
        "fecha": formato_fecha(c["fecha_carga_comb"], con_hora=True),
        "litros": f"{float(c['litros_carga_comb']):g}".replace(".", ",") + " L",
        "costo": formato_pesos(c["costo_carga_comb"]),
        "odometro": formato_km(c["odometro_carga_comb"]),
        "patente": c["patente_vehiculo"],
    } for c in cargas]


# ---------------------------------------------------------------------------
# 5. Acciones de escritura
#    Todas validan las reglas de negocio y lanzan ValueError con un mensaje
#    pensado para mostrarse al trabajador.
# ---------------------------------------------------------------------------

def _ruta_del_conductor(cursor, ruta_id, conductor_id):
    """Lee y bloquea la ruta, verificando que pertenece al conductor."""
    cursor.execute(
        """
        SELECT r.id_ruta, r.vehiculo_id_vehiculo, r.km_inicial_ruta, er.nombre_ruta AS estado
        FROM ruta r
        JOIN estado_ruta er ON er.id_estado_ruta = r.estado_ruta_id_estado_ruta
        WHERE r.id_ruta = %s AND r.conductor_id_conductor = %s
        FOR UPDATE
        """,
        (ruta_id, conductor_id),
    )
    ruta = cursor.fetchone()
    if ruta is None:
        raise ValueError("La ruta no existe o no está asignada a ti.")
    return ruta


def iniciar_ruta(ruta_id, conductor_id, usuario_id):
    """Pasa la ruta de 'Planificada' a 'En curso' y deja todo coherente.

    Efectos: ruta (estado, hora de inicio, km inicial), vehículo y conductor quedan
    'En ruta', y las órdenes de la ruta pasan de 'Preparando' a 'En ruta' con historial.
    """
    with transaccion() as cursor:
        ruta = _ruta_del_conductor(cursor, ruta_id, conductor_id)
        if ruta["estado"] != "Planificada":
            raise ValueError("Solo se puede iniciar una ruta planificada.")

        # No se puede tener dos rutas en curso a la vez
        cursor.execute(
            """
            SELECT COUNT(*) AS n FROM ruta r
            JOIN estado_ruta er ON er.id_estado_ruta = r.estado_ruta_id_estado_ruta
            WHERE r.conductor_id_conductor = %s AND er.nombre_ruta = 'En curso'
            """,
            (conductor_id,),
        )
        if cursor.fetchone()["n"]:
            raise ValueError("Ya tienes una ruta en curso.")

        cursor.execute(
            "SELECT odometro_actual_vehiculo, estado_vehiculo FROM vehiculo WHERE id_vehiculo = %s FOR UPDATE",
            (ruta["vehiculo_id_vehiculo"],),
        )
        vehiculo = cursor.fetchone()
        if vehiculo["estado_vehiculo"] == "En mantención":
            raise ValueError("El vehículo asignado está en mantención. Avisa a tu despachador.")
        # Hallazgo H-01 (QA, iteración 1): no se puede salir con un vehículo que ya está en otra ruta
        if vehiculo["estado_vehiculo"] == "En ruta":
            raise ValueError("El vehículo asignado ya está en ruta con otro conductor. Avisa a tu despachador.")

        # 1) Ruta: estado, hora de inicio y kilometraje inicial (el odómetro actual del vehículo)
        cursor.execute(
            """
            UPDATE ruta SET estado_ruta_id_estado_ruta = %s, hora_inicio_ruta = NOW(), km_inicial_ruta = %s
            WHERE id_ruta = %s
            """,
            (id_estado(cursor, "estado_ruta", "nombre_ruta", "id_estado_ruta", "En curso"),
             int(vehiculo["odometro_actual_vehiculo"]), ruta_id),
        )
        # 2) Vehículo y conductor pasan a 'En ruta'
        cursor.execute("UPDATE vehiculo SET estado_vehiculo = 'En ruta' WHERE id_vehiculo = %s",
                       (ruta["vehiculo_id_vehiculo"],))
        cursor.execute("UPDATE conductor SET estado_conductor = 'En ruta' WHERE id_conductor = %s",
                       (conductor_id,))

        # 3) Órdenes de la ruta: 'Preparando' -> 'En ruta' (con su registro en el historial)
        cursor.execute(
            """
            SELECT o.id_orden_desp FROM parada_ruta p
            JOIN orden_despacho o ON o.id_orden_desp = p.orden_despacho_id_orden_desp
            JOIN estado_orden eo ON eo.id_estado_ord = o.estado_orden_id_estado_ord
            WHERE p.ruta_id_ruta = %s AND eo.nombre_orden = 'Preparando'
            """,
            (ruta_id,),
        )
        # Se leen todas las órdenes ANTES de ejecutar otra consulta con el mismo cursor
        # (una nueva consulta descartaría las filas pendientes de leer).
        ordenes = cursor.fetchall()
        id_en_ruta = id_estado(cursor, "estado_orden", "nombre_orden", "id_estado_ord", "En ruta")
        for orden in ordenes:
            cursor.execute("UPDATE orden_despacho SET estado_orden_id_estado_ord = %s WHERE id_orden_desp = %s",
                           (id_en_ruta, orden["id_orden_desp"]))
            registrar_historial(cursor, orden["id_orden_desp"], usuario_id, "En ruta", "Salida a ruta")


def registrar_entrega(parada_id, conductor_id, usuario_id, entregado, motivo=None):
    """Marca una parada como 'Entregado' o 'Rechazado'.

    entregado=True  -> orden 'Entregado' + fecha de entrega.
    entregado=False -> orden 'Rechazado' + motivo (obligatorio, máx. 80 caracteres).
    """
    motivo = (motivo or "").strip()
    if not entregado and not motivo:
        raise ValueError("Indica el motivo del rechazo.")

    with transaccion() as cursor:
        # La parada debe pertenecer a una ruta EN CURSO de este conductor y seguir pendiente
        cursor.execute(
            """
            SELECT p.id_parada, p.resultado_parada, p.orden_despacho_id_orden_desp AS id_orden,
                   er.nombre_ruta AS estado_ruta
            FROM parada_ruta p
            JOIN ruta r ON r.id_ruta = p.ruta_id_ruta
            JOIN estado_ruta er ON er.id_estado_ruta = r.estado_ruta_id_estado_ruta
            WHERE p.id_parada = %s AND r.conductor_id_conductor = %s
            FOR UPDATE
            """,
            (parada_id, conductor_id),
        )
        parada = cursor.fetchone()
        if parada is None:
            raise ValueError("La parada no existe o no es de tu ruta.")
        if parada["estado_ruta"] != "En curso":
            raise ValueError("Primero debes iniciar la ruta.")
        if parada["resultado_parada"] != "Pendiente":
            raise ValueError("Esta parada ya fue registrada.")

        resultado = "Entregado" if entregado else "Rechazado"
        cursor.execute(
            "UPDATE parada_ruta SET resultado_parada = %s, hora_entrega_parada = NOW() WHERE id_parada = %s",
            (resultado, parada_id),
        )
        id_nuevo_estado = id_estado(cursor, "estado_orden", "nombre_orden", "id_estado_ord", resultado)
        if entregado:
            cursor.execute(
                "UPDATE orden_despacho SET estado_orden_id_estado_ord = %s, fecha_entrega_desp = NOW() "
                "WHERE id_orden_desp = %s",
                (id_nuevo_estado, parada["id_orden"]),
            )
            comentario = "Entrega confirmada por el cliente"
        else:
            cursor.execute(
                "UPDATE orden_despacho SET estado_orden_id_estado_ord = %s, motivo_rechazo = %s "
                "WHERE id_orden_desp = %s",
                (id_nuevo_estado, motivo[:80], parada["id_orden"]),
            )
            comentario = f"Rechazada: {motivo}"
        registrar_historial(cursor, parada["id_orden"], usuario_id, resultado, comentario)


def finalizar_ruta(ruta_id, conductor_id, km_final):
    """Cierra la ruta: estado 'Finalizada', km final y distancia, y libera vehículo y conductor.

    Exige que no queden paradas pendientes y que el km final no sea menor al inicial.
    """
    with transaccion() as cursor:
        ruta = _ruta_del_conductor(cursor, ruta_id, conductor_id)
        if ruta["estado"] != "En curso":
            raise ValueError("Solo se puede finalizar una ruta en curso.")

        cursor.execute(
            "SELECT COUNT(*) AS n FROM parada_ruta WHERE ruta_id_ruta = %s AND resultado_parada = 'Pendiente'",
            (ruta_id,),
        )
        if cursor.fetchone()["n"]:
            raise ValueError("Aún tienes paradas pendientes.")

        km_final = int(km_final)
        km_inicial = int(ruta["km_inicial_ruta"] or 0)
        if km_final < km_inicial:
            raise ValueError(f"El kilometraje final no puede ser menor al inicial ({km_inicial}).")

        cursor.execute(
            """
            UPDATE ruta SET estado_ruta_id_estado_ruta = %s, hora_fin_ruta = NOW(),
                            km_final_ruta = %s, distancia_ruta = %s
            WHERE id_ruta = %s
            """,
            (id_estado(cursor, "estado_ruta", "nombre_ruta", "id_estado_ruta", "Finalizada"),
             km_final, km_final - km_inicial, ruta_id),
        )
        # El vehículo queda con el odómetro actualizado y disponible para otra ruta
        cursor.execute(
            "UPDATE vehiculo SET odometro_actual_vehiculo = GREATEST(odometro_actual_vehiculo, %s), "
            "estado_vehiculo = 'Disponible' WHERE id_vehiculo = %s",
            (km_final, ruta["vehiculo_id_vehiculo"]),
        )
        cursor.execute("UPDATE conductor SET estado_conductor = 'Disponible' WHERE id_conductor = %s",
                       (conductor_id,))


def registrar_carga(conductor_id, vehiculo_id, litros, precio_litro, odometro):
    """Registra una carga de combustible (el costo se calcula: litros × precio)."""
    litros, precio_litro, odometro = float(litros), float(precio_litro), float(odometro)
    if litros <= 0 or precio_litro <= 0:
        raise ValueError("Los litros y el precio por litro deben ser mayores a cero.")

    with transaccion() as cursor:
        # El odómetro no puede retroceder respecto de la última carga del vehículo
        cursor.execute(
            "SELECT COALESCE(MAX(odometro_carga_comb), 0) AS ultimo FROM carga_combustible "
            "WHERE vehiculo_id_vehiculo = %s",
            (vehiculo_id,),
        )
        ultimo = float(cursor.fetchone()["ultimo"])
        if odometro < ultimo:
            raise ValueError(f"El odómetro no puede ser menor al de la última carga ({int(ultimo)} km).")

        cursor.execute(
            """
            INSERT INTO carga_combustible
                (id_carga_comb, fecha_carga_comb, litros_carga_comb, precio_litros_comb,
                 costo_carga_comb, odometro_carga_comb, conductor_id_conductor, vehiculo_id_vehiculo)
            VALUES (%s, NOW(), %s, %s, %s, %s, %s, %s)
            """,
            (siguiente_id(cursor, "carga_combustible"), litros, precio_litro,
             round(litros * precio_litro, 2), odometro, conductor_id, vehiculo_id),
        )
        # Mantiene al día el odómetro del vehículo si el valor ingresado es mayor
        cursor.execute(
            "UPDATE vehiculo SET odometro_actual_vehiculo = GREATEST(odometro_actual_vehiculo, %s) "
            "WHERE id_vehiculo = %s",
            (odometro, vehiculo_id),
        )



# ---------------------------------------------------------------------------
# 6. Resúmenes para la pantalla de inicio y combustible
# ---------------------------------------------------------------------------

KM_PELIGRO, KM_ADVERTENCIA = 500, 1500   # mismos umbrales que el panel (RN-07)


def estado_vehiculo(vehiculo_id):
    """Próxima mantención del vehículo y su nivel (correcto / advertencia / peligro)."""
    filas = consultar(
        """
        SELECT p.cada_km, p.km_ultimo_mant, tm.nombre_mant, v.odometro_actual_vehiculo
        FROM plan_mantencion p
        JOIN tipo_mantencion tm ON tm.id_tipo_mant = p.tipo_mantencion_id_tipo_mant
        JOIN vehiculo v ON v.id_vehiculo = p.vehiculo_id_vehiculo
        WHERE p.vehiculo_id_vehiculo = %s AND p.cada_km IS NOT NULL
        """,
        (vehiculo_id,),
    )
    if not filas:
        return {"tipo": "Sin plan", "km_restantes": None, "nivel": "correcto"}
    proxima = min(filas, key=lambda f: float(f["km_ultimo_mant"]) + float(f["cada_km"])
                  - float(f["odometro_actual_vehiculo"]))
    restantes = float(proxima["km_ultimo_mant"]) + float(proxima["cada_km"]) - float(proxima["odometro_actual_vehiculo"])
    nivel = "peligro" if restantes < KM_PELIGRO else "advertencia" if restantes <= KM_ADVERTENCIA else "correcto"
    return {"tipo": proxima["nombre_mant"], "km_restantes": int(restantes), "nivel": nivel}


def resumen_conductor(conductor_id):
    """Historial del conductor: rutas finalizadas, km, entregas y efectividad."""
    rutas = consultar(
        """
        SELECT COUNT(*) AS n, COALESCE(SUM(r.distancia_ruta), 0) AS km
        FROM ruta r JOIN estado_ruta er ON er.id_estado_ruta = r.estado_ruta_id_estado_ruta
        WHERE r.conductor_id_conductor = %s AND er.nombre_ruta = 'Finalizada'
        """,
        (conductor_id,),
    )[0]
    paradas = consultar(
        """
        SELECT SUM(p.resultado_parada = 'Entregado') AS entregadas, SUM(p.resultado_parada = 'Rechazado') AS rechazadas
        FROM parada_ruta p JOIN ruta r ON r.id_ruta = p.ruta_id_ruta
        WHERE r.conductor_id_conductor = %s
        """,
        (conductor_id,),
    )[0]
    entregadas, rechazadas = int(paradas["entregadas"] or 0), int(paradas["rechazadas"] or 0)
    return {
        "rutas": int(rutas["n"] or 0),
        "km": int(float(rutas["km"] or 0)),
        "entregadas": entregadas,
        "efectividad": round(100 * entregadas / (entregadas + rechazadas)) if entregadas + rechazadas else None,
    }


def resumen_combustible(conductor_id, vehiculo_id=None):
    """Totales de las cargas del conductor y datos de la última carga del vehículo (para el rendimiento)."""
    total = consultar(
        "SELECT COUNT(*) AS n, COALESCE(SUM(litros_carga_comb), 0) AS litros, COALESCE(SUM(costo_carga_comb), 0) AS costo "
        "FROM carga_combustible WHERE conductor_id_conductor = %s",
        (conductor_id,),
    )[0]
    ultimo = None
    if vehiculo_id:
        filas = consultar(
            "SELECT MAX(odometro_carga_comb) AS km FROM carga_combustible WHERE vehiculo_id_vehiculo = %s",
            (vehiculo_id,),
        )
        ultimo = float(filas[0]["km"]) if filas and filas[0]["km"] is not None else None
    return {"cargas": int(total["n"]), "litros": float(total["litros"]), "costo": float(total["costo"]),
            "ultimo_odometro": ultimo}
