"""Reglas del panel de administración sobre la base de prueba (casos CP del informe)."""
from datetime import date, timedelta

import pytest

from conftest import sql

MANANA = date.today() + timedelta(days=1)
AYER = date.today() - timedelta(days=1)


# ----------------------------------------------------------------- órdenes
def test_cp01_crear_orden_con_datos_completos(panel):
    numero = panel.crear_orden(1, 1, "Alta", MANANA, [(1, 2), (2, 1)], "Tocar timbre")
    orden = sql("SELECT * FROM orden_despacho WHERE numero_despacho = %s", (numero,))[0]
    assert orden["estado_orden_id_estado_ord"] == 1                          # Preparando
    assert sql("SELECT COUNT(*) AS n FROM detalle_orden WHERE orden_despacho_id_orden_desp = %s",
               (orden["id_orden_desp"],))[0]["n"] == 2
    detalle = panel.detalle_orden(orden["id_orden_desp"])
    assert detalle["peso"] == pytest.approx(11.5 * 2 + 25)                   # peso calculado
    assert detalle["historial"][0]["comentario"] == "Orden creada en el panel"


def test_cp02_orden_sin_cliente_se_rechaza(panel):
    with pytest.raises(ValueError, match="cliente"):
        panel.crear_orden(None, 1, "Alta", MANANA, [(1, 1)])


def test_orden_con_direccion_de_otro_cliente(panel):
    with pytest.raises(ValueError, match="no pertenece"):
        panel.crear_orden(1, 2, "Alta", MANANA, [(1, 1)])


def test_orden_con_fecha_pasada_o_sin_productos(panel):
    with pytest.raises(ValueError, match="anterior a hoy"):
        panel.crear_orden(1, 1, "Alta", AYER, [(1, 1)])
    with pytest.raises(ValueError, match="producto"):
        panel.crear_orden(1, 1, "Alta", MANANA, [])


def test_orden_de_cliente_inactivo(panel):
    with pytest.raises(ValueError, match="inactivo"):
        panel.crear_orden(6, 7, "Media", MANANA, [(1, 1)])


# ----------------------------------------------------------------- planificación
def _orden_nueva(panel, kilos_producto=1, cantidad=1):
    numero = panel.crear_orden(1, 13, "Alta", MANANA, [(kilos_producto, cantidad)])
    return sql("SELECT id_orden_desp FROM orden_despacho WHERE numero_despacho = %s", (numero,))[0]["id_orden_desp"]


def test_por_planificar_respeta_rn06(panel):
    _orden_nueva(panel)                                  # Quilicura = Norte, Alta
    zonas = [o["zona"] for o in panel.ordenes_por_planificar()]
    assert zonas[0] == "Norte"


def test_cp03_crear_ruta_con_vehiculo_disponible(panel):
    orden = _orden_nueva(panel)
    id_ruta = panel.crear_ruta(MANANA, 4, 2, [orden])          # RSVT-46 + Marcela
    ruta = sql("SELECT * FROM ruta WHERE id_ruta = %s", (id_ruta,))[0]
    assert ruta["estado_ruta_id_estado_ruta"] == 1             # Planificada
    paradas = sql("SELECT * FROM parada_ruta WHERE ruta_id_ruta = %s", (id_ruta,))
    assert [p["resultado_parada"] for p in paradas] == ["Pendiente"]
    assert orden not in [o["id"] for o in panel.ordenes_por_planificar()]


def test_cp04_vehiculo_en_mantencion_no_se_asigna(panel):
    orden = _orden_nueva(panel)
    with pytest.raises(ValueError, match="mantención"):
        panel.crear_ruta(MANANA, 5, 2, [orden])                 # GYZC-59 está en mantención


def test_vehiculo_con_documentos_vencidos_no_se_asigna(panel):
    orden = _orden_nueva(panel)
    with pytest.raises(ValueError, match="Documentos vencidos"):
        panel.crear_ruta(MANANA, 3, 2, [orden])                 # TFGH-22: revisión técnica vencida


def test_conductor_con_licencia_vencida_no_se_asigna(panel):
    orden = _orden_nueva(panel)
    with pytest.raises(ValueError, match="Licencia vencida"):
        panel.crear_ruta(MANANA, 4, 3, [orden])                 # Cristián: licencia vencida


def test_capacidad_del_vehiculo(panel):
    orden = _orden_nueva(panel, kilos_producto=2, cantidad=40)  # 40 sacos de 25 kg = 1.000 kg
    with pytest.raises(ValueError, match="capacidad"):
        panel.crear_ruta(MANANA, 4, 2, [orden])                 # RSVT-46 carga 750 kg


def test_no_dos_rutas_el_mismo_dia(panel):
    a, b = _orden_nueva(panel), _orden_nueva(panel)
    panel.crear_ruta(MANANA, 4, 2, [a])
    with pytest.raises(ValueError, match="Ya tiene ruta ese día"):
        panel.crear_ruta(MANANA, 2, 2, [b])                     # Marcela ya tiene ruta mañana


def test_cancelar_ruta_devuelve_las_ordenes(panel):
    orden = _orden_nueva(panel)
    id_ruta = panel.crear_ruta(MANANA, 4, 2, [orden])
    panel.cancelar_ruta(id_ruta)
    assert orden in [o["id"] for o in panel.ordenes_por_planificar()]
    with pytest.raises(ValueError, match="planificada"):
        panel.cancelar_ruta(3)                                  # ruta 3 está en curso


# ----------------------------------------------------------------- flota y alertas
def test_cp07_kilometraje_sobre_el_limite_genera_alerta(panel):
    assert not [a for a in panel.listar_alertas() if a["sujeto"] == "LKPR-37"]
    from conftest import _Conexion
    import os
    con = _Conexion(os.environ["LOGIFLEET_TEST_DB"])
    cur = con.cursor()
    cur.execute("UPDATE vehiculo SET odometro_actual_vehiculo = 70000 WHERE id_vehiculo = 1")
    con.commit()
    con.close()
    alertas = [a for a in panel.listar_alertas() if a["sujeto"] == "LKPR-37"]
    assert alertas and alertas[0]["nivel"] == "peligro"


def test_cp08_mantencion_queda_en_historial_y_reinicia_el_plan(panel):
    antes = len(panel.historial_mantenciones(5))
    panel.registrar_mantencion(5, 1, "Preventiva", date.today(), 131300, 95000, "Diesel Center", "Aceite")
    assert len(panel.historial_mantenciones(5)) == antes + 1
    plan = sql("SELECT km_ultimo_mant FROM plan_mantencion WHERE vehiculo_id_vehiculo = 5 "
               "AND tipo_mantencion_id_tipo_mant = 1")[0]
    assert plan["km_ultimo_mant"] == 131300
    vehiculo = sql("SELECT estado_vehiculo FROM vehiculo WHERE id_vehiculo = 5")[0]
    assert vehiculo["estado_vehiculo"] == "Disponible"           # sale del taller
    assert not [a for a in panel.listar_alertas() if a["sujeto"] == "GYZC-59" and a["categoria"] == "Mantención"]


def test_mantencion_con_km_menor_al_anterior(panel):
    with pytest.raises(ValueError, match="menor"):
        panel.registrar_mantencion(5, 1, "Preventiva", date.today(), 100000, 1000)


def test_no_se_envia_a_taller_un_vehiculo_en_ruta(panel):
    with pytest.raises(ValueError, match="en ruta"):
        panel.cambiar_estado_vehiculo(1, "En mantención")
    panel.cambiar_estado_vehiculo(4, "En mantención")
    assert sql("SELECT estado_vehiculo FROM vehiculo WHERE id_vehiculo = 4")[0]["estado_vehiculo"] == "En mantención"


def test_nivel_del_vehiculo_en_la_ficha(panel):
    flota = {v["patente"]: v for v in panel.listar_vehiculos(hoy=date(2026, 10, 27))}
    assert flota["GYZC-59"]["nivel"] == "peligro"                # 1.200 km pasada
    assert flota["LKPR-37"]["nivel"] == "correcto"


# ----------------------------------------------------------------- clientes y reportes
def test_crear_cliente_valida_rut_y_duplicados(panel):
    with pytest.raises(ValueError, match="RUT"):
        panel.crear_cliente("11.111.111-2", "Ana", "Pérez", "", "", "Calle", 1, 1)
    nuevo = panel.crear_cliente("11.111.111-1", "Ana", "Pérez", "ana@x.cl", "", "Calle", 10, 1)
    assert sql("SELECT nombre_cli FROM cliente WHERE id_cliente = %s", (nuevo,))[0]["nombre_cli"] == "Ana"
    with pytest.raises(ValueError, match="Ya existe"):
        panel.crear_cliente("11111111-1", "Ana", "Pérez", "", "", "Calle", 1, 1)


def test_cp09_reporte_segun_periodo(panel):
    rep = panel.reporte("2026-10-01", "2026-10-31")
    assert rep["ordenes"] == 19
    assert rep["por_estado"]["Entregado"] == 12
    assert rep["costo_mantencion"] == 652000
    vacio = panel.reporte("2025-01-01", "2025-01-31")
    assert vacio["ordenes"] == 0 and vacio["tasa_entrega"] is None
    with pytest.raises(ValueError):
        panel.reporte("2026-10-31", "2026-10-01")


def test_pdf_del_reporte(panel):
    import importlib
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "2_app_administracion" / "python"))
    reporte_pdf = importlib.import_module("reporte_pdf")
    pdf = reporte_pdf.generar(panel.reporte("2026-10-01", "2026-10-31"))
    assert pdf.startswith(b"%PDF") and len(pdf) > 3000
