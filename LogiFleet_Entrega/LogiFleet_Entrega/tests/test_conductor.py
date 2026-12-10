"""Reglas de la app del conductor y flujo completo panel -> celular."""
from datetime import date, timedelta

import pytest

from conftest import sql

MARCELA = {"conductor_id": 2, "usuario_id": 4}
JORGE = {"conductor_id": 1, "usuario_id": 3}


def test_login_solo_conductores_activos(conductor_db):
    assert conductor_db.autenticar("marcela.vidal@losaromos.example.com", "logifleet123")["conductor_id"] == 2
    assert conductor_db.autenticar("marcela.vidal@losaromos.example.com", "otra") is None
    assert conductor_db.autenticar("valentina.soto@losaromos.example.com", "logifleet123") is None  # admin
    assert conductor_db.autenticar("patricio.henriquez@losaromos.example.com", "logifleet123") is None  # inactivo


def test_cp05_iniciar_ruta_pasa_ordenes_a_en_ruta(conductor_db):
    conductor_db.iniciar_ruta(9, MARCELA["conductor_id"], MARCELA["usuario_id"])
    ordenes = sql("SELECT o.estado_orden_id_estado_ord AS e FROM parada_ruta p JOIN orden_despacho o "
                  "ON o.id_orden_desp = p.orden_despacho_id_orden_desp WHERE p.ruta_id_ruta = 9")
    assert ordenes and all(o["e"] == 2 for o in ordenes)
    assert sql("SELECT estado_vehiculo FROM vehiculo WHERE id_vehiculo = 2")[0]["estado_vehiculo"] == "En ruta"


def test_cp06_parada_registrada_no_cambia(conductor_db):
    paradas = conductor_db.listar_paradas(3)
    registrada = next(p for p in paradas if p["resultado"] == "Entregado")
    with pytest.raises(ValueError, match="ya fue registrada"):
        conductor_db.registrar_entrega(registrada["id"], 1, 3, False, "Cambio")


def test_rechazo_exige_motivo(conductor_db):
    pendiente = next(p for p in conductor_db.listar_paradas(3) if p["resultado"] == "Pendiente")
    with pytest.raises(ValueError, match="motivo"):
        conductor_db.registrar_entrega(pendiente["id"], 1, 3, False, "  ")


def test_finalizar_con_pendientes_o_km_menor(conductor_db):
    with pytest.raises(ValueError, match="pendientes"):
        conductor_db.finalizar_ruta(3, 1, 64300)
    for p in conductor_db.listar_paradas(3):
        if p["resultado"] == "Pendiente":
            conductor_db.registrar_entrega(p["id"], 1, 3, True)
    with pytest.raises(ValueError, match="menor al inicial"):
        conductor_db.finalizar_ruta(3, 1, 100)
    conductor_db.finalizar_ruta(3, 1, 64300)
    assert sql("SELECT estado_vehiculo, odometro_actual_vehiculo AS km FROM vehiculo WHERE id_vehiculo = 1")[0] \
        == {"estado_vehiculo": "Disponible", "km": 64300}


def test_h01_no_se_inicia_ruta_con_vehiculo_en_ruta(conductor_db):
    import os
    from conftest import _Conexion
    con = _Conexion(os.environ["LOGIFLEET_TEST_DB"])
    cur = con.cursor()
    cur.execute("UPDATE vehiculo SET estado_vehiculo = 'En ruta' WHERE id_vehiculo = 2")
    con.commit()
    con.close()
    with pytest.raises(ValueError, match="ya está en ruta"):
        conductor_db.iniciar_ruta(9, 2, 4)


def test_odometro_de_combustible_no_retrocede(conductor_db):
    with pytest.raises(ValueError, match="odómetro"):
        conductor_db.registrar_carga(2, 2, 40, 1100, 90000)


def test_flujo_completo_panel_y_celular(base):
    """El despachador crea una orden y una ruta; el conductor la ve, la ejecuta y la cierra."""
    from conftest import _cargar
    panel = _cargar("2_app_administracion", "db")
    manana = date.today() + timedelta(days=1)
    numero = panel.crear_orden(1, 13, "Alta", manana, [(1, 3)])
    id_orden = sql("SELECT id_orden_desp FROM orden_despacho WHERE numero_despacho = %s", (numero,))[0]["id_orden_desp"]
    id_ruta = panel.crear_ruta(manana, 4, 2, [id_orden])

    celular = _cargar("3_app_trabajadores", "db")
    # Marcela primero termina su ruta 9 (la más antigua) y luego le aparece la nueva
    celular.iniciar_ruta(9, 2, 4)
    for p in celular.listar_paradas(9):
        celular.registrar_entrega(p["id"], 2, 4, True)
    celular.finalizar_ruta(9, 2, 91400)
    actual = celular.obtener_ruta_actual(2)
    assert actual["id"] == id_ruta and actual["patente"] == "RSVT-46"
    celular.iniciar_ruta(id_ruta, 2, 4)
    parada = celular.listar_paradas(id_ruta)[0]
    celular.registrar_entrega(parada["id"], 2, 4, False, "Local cerrado")

    panel = _cargar("2_app_administracion", "db")
    detalle = panel.detalle_orden(id_orden)
    assert detalle["estado"] == "Rechazado" and detalle["motivo"] == "Local cerrado"
    assert [h["estado"] for h in detalle["historial"]] == ["Preparando", "Preparando", "En ruta", "Rechazado"]
