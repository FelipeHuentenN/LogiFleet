"""Pruebas de las mejoras: acceso con roles, seguridad, avisos en vivo, mantenedores, mapa y KPIs."""
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

from conftest import sql

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "2_app_administracion" / "python"))
import reglas  # noqa: E402
import seguridad  # noqa: E402


# ----------------------------------------------------------------- seguridad (sin base)
def test_bloqueo_tras_5_intentos_y_desbloqueo():
    seguridad.limpiar_intentos("x@y.cl")
    for _ in range(4):
        seguridad.registrar_fallo("x@y.cl", ahora=1000)
    assert seguridad.esta_bloqueado("x@y.cl", ahora=1000) == 0
    seguridad.registrar_fallo("x@y.cl", ahora=1000)                      # quinto intento
    assert seguridad.esta_bloqueado("x@y.cl", ahora=1001) > 0
    assert seguridad.esta_bloqueado("x@y.cl", ahora=1000 + 5 * 60 + 1) == 0


def test_sesion_con_token_y_expiracion():
    sesion = {"oscuro": True}
    seguridad.iniciar_sesion(sesion, {"usuario_id": 1, "rol": "Administrador"}, ahora=0)
    assert len(sesion["token"]) == 64                                   # 32 bytes en hexadecimal
    assert seguridad.sesion_valida(sesion, ahora=29 * 60)                # renueva la actividad
    assert seguridad.sesion_valida(sesion, ahora=29 * 60 + 29 * 60)
    assert not seguridad.sesion_valida(sesion, ahora=29 * 60 + 29 * 60 + 31 * 60)
    assert "token" not in sesion


# ----------------------------------------------------------------- reglas nuevas
def test_haversine_y_patente():
    assert reglas.haversine(reglas.COORD_COMUNA["Quilicura"], reglas.COORD_COMUNA["Las Condes"]) == pytest.approx(16, abs=1)
    assert reglas.validar_patente("rsvt 46") == "RSVT-46"
    with pytest.raises(ValueError):
        reglas.validar_patente("ABC-123")


# ----------------------------------------------------------------- acceso al panel
def test_login_del_panel_por_rol(panel):
    assert panel.autenticar_panel("valentina.soto@losaromos.example.com", "logifleet123")["rol"] == "Administrador"
    assert panel.autenticar_panel("rodrigo.pizarro@losaromos.example.com", "logifleet123")["rol"] == "Despachador"
    assert panel.autenticar_panel("jorge.contreras@losaromos.example.com", "logifleet123") is None   # conductor
    assert panel.autenticar_panel("valentina.soto@losaromos.example.com", "mala") is None


def test_historial_queda_firmado_por_el_usuario_que_crea(panel):
    numero = panel.crear_orden(1, 1, "Alta", date.today() + timedelta(days=1), [(1, 1)], usuario_id=1)
    fila = sql("SELECT h.usuario_id_usuario AS u FROM historial_estado_orden h JOIN orden_despacho o "
               "ON o.id_orden_desp = h.orden_despacho_id_orden_desp WHERE o.numero_despacho = %s", (numero,))
    assert fila[0]["u"] == 1


# ----------------------------------------------------------------- avisos en vivo
def test_avisos_cuando_el_conductor_registra(base):
    from conftest import _cargar
    panel = _cargar("2_app_administracion", "db")
    desde = panel.ultimo_evento()
    celular = _cargar("3_app_trabajadores", "db")
    celular.iniciar_ruta(9, 2, 4)
    primera = celular.listar_paradas(9)[0]
    celular.registrar_entrega(primera["id"], 2, 4, False, "Local cerrado")
    panel = _cargar("2_app_administracion", "db")
    avisos = panel.novedades(desde)
    assert [a["estado"] for a in avisos].count("En ruta") == 2
    assert avisos[-1]["mensaje"] == "Marcela Vidal no pudo entregar OD-2026-0017 (Local cerrado)"


# ----------------------------------------------------------------- mantenedores
def test_rf10_crear_vehiculo_con_plan(panel):
    assert panel.crear_vehiculo("kxyz 11", "Toyota", "Hilux", 2024, 1000, "Diésel", 1500, 1) == "KXYZ-11"
    v = next(v for v in panel.listar_vehiculos() if v["patente"] == "KXYZ-11")
    assert v["estado"] == "Disponible" and v["km_restantes"] == 10000
    with pytest.raises(ValueError, match="Ya existe"):
        panel.crear_vehiculo("KXYZ-11", "Toyota", "Hilux", 2024, 1000, "Diésel", 0, 1)


def test_cp07_odometro_no_retrocede_en_el_panel(panel):
    with pytest.raises(ValueError, match="no puede retroceder"):
        panel.actualizar_vehiculo(2, "Foton", "Aumark", 3500, 1000)
    panel.actualizar_vehiculo(2, "Foton", "Aumark", 3500, 91500)
    assert sql("SELECT odometro_actual_vehiculo AS km FROM vehiculo WHERE id_vehiculo = 2")[0]["km"] == 91500


def test_rf16_conductor_nuevo_entra_a_la_app(base):
    from conftest import _cargar
    panel = _cargar("2_app_administracion", "db")
    with pytest.raises(ValueError, match="vigente"):
        panel.crear_conductor("Ana", "Ruiz", "ana@x.cl", "+56911112222", "A4", date.today(), "clave1234")
    panel.crear_conductor("Ana", "Ruiz", "ana@x.cl", "+56911112222", "A4", date.today() + timedelta(days=400),
                          "clave1234")
    celular = _cargar("3_app_trabajadores", "db")
    assert celular.autenticar("ana@x.cl", "clave1234")["nombre"] == "Ana Ruiz"
    assert celular.autenticar("ana@x.cl", "otra") is None


def test_rf01_editar_cliente_y_desactivarlo(panel):
    panel.actualizar_cliente(1, "Camila", "Rojas Díaz", "camila@x.cl", "+56900000000", False)
    with pytest.raises(ValueError, match="inactivo"):
        panel.crear_orden(1, 1, "Alta", date.today() + timedelta(days=1), [(1, 1)])


# ----------------------------------------------------------------- mapa, enlaces y KPIs
def test_rutas_activas_con_mapa_y_google_maps(panel):
    ruta = next(r for r in panel.rutas_activas() if r["id"] == 3)
    assert all(p["coord"] for p in ruta["paradas"])
    assert ruta["km_estimados"] > 0
    assert ruta["maps_url"].startswith("https://www.google.com/maps/dir/?api=1")
    assert "Quilicura" in ruta["maps_url"]


def test_kpi_entregas_a_tiempo_y_costo_por_ruta(panel):
    rep = panel.reporte("2026-10-01", "2026-10-31")
    assert rep["a_tiempo"] == 100
    assert rep["costo_promedio_ruta"] > 0
