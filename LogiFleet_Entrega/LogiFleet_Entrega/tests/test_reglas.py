"""Reglas de negocio puras (sin base de datos)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "2_app_administracion" / "python"))
import reglas  # noqa: E402


def test_zona_por_comuna_y_regiones():
    assert reglas.zona_de("Las Condes") == "Oriente"
    assert reglas.zona_de("Quilicura") == "Norte"
    assert reglas.zona_de("Viña del Mar") == "Regiones"


def test_rn06_ordena_por_zona_y_luego_prioridad():
    ordenes = [
        {"id": 1, "zona": "Sur", "prioridad": "Alta"},
        {"id": 2, "zona": "Norte", "prioridad": "Baja"},
        {"id": 3, "zona": "Norte", "prioridad": "Alta"},
        {"id": 4, "zona": "Centro", "prioridad": "Media"},
    ]
    assert [o["id"] for o in reglas.ordenar_entregas(ordenes)] == [3, 2, 4, 1]


@pytest.mark.parametrize("km, dias, en_mant, esperado", [
    (2000, 100, False, "correcto"),
    (1500, 100, False, "advertencia"),   # límite exacto de 1.500 km
    (499, 100, False, "peligro"),
    (3000, 10, False, "advertencia"),    # pocos días
    (3000, -1, False, "peligro"),        # fecha vencida
    (3000, 100, True, "advertencia"),    # en mantención
    (None, None, False, "correcto"),
])
def test_rn07_nivel_de_mantencion(km, dias, en_mant, esperado):
    assert reglas.nivel_mantencion(km, dias, en_mant) == esperado


def test_peor_nivel():
    assert reglas.peor_nivel(["correcto", "advertencia"]) == "advertencia"
    assert reglas.peor_nivel(["advertencia", "peligro"]) == "peligro"


def test_rut_valido_se_formatea():
    assert reglas.validar_rut("76412380-8") == "76.412.380-8"
    assert reglas.validar_rut("11.111.111-1") == "11.111.111-1"


@pytest.mark.parametrize("rut", ["76.412.380-9", "abc", "", "123-4"])
def test_rut_invalido(rut):
    with pytest.raises(ValueError):
        reglas.validar_rut(rut)
