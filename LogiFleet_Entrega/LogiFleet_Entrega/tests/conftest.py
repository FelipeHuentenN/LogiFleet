"""Configuración de PyTest: base de datos de prueba en SQLite que imita a MySQL.

Las pruebas no necesitan MySQL instalado. Este archivo:
  1. Reemplaza el módulo pymysql por uno falso que abre SQLite y traduce
     lo poco que cambia entre ambos (%s -> ?, FOR UPDATE, NOW, CONCAT, GREATEST).
  2. Antes de CADA prueba crea una base nueva con la estructura y los datos
     de 1_base_de_datos, así ninguna prueba afecta a otra.
Se ejecuta con:  pytest tests -v   (desde la carpeta LogiFleet_Entrega)
"""
import importlib
import os
import re
import sqlite3
import sys
import types
from datetime import date, datetime
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
SQL = RAIZ / "1_base_de_datos"


# ---------------------------------------------------------------- pymysql falso
class MySQLError(Exception):
    pass


def _traducir(sql):
    sql = re.sub(r"\bFOR UPDATE\b", "", sql)
    return sql.replace("%s", "?")


class _Cursor:
    def __init__(self, cur):
        self._c = cur

    def execute(self, sql, params=()):
        try:
            self._c.execute(_traducir(sql), tuple(params))
        except sqlite3.Error as e:          # se presenta como error de MySQL
            raise MySQLError(str(e)) from e

    def fetchone(self):
        fila = self._c.fetchone()
        return None if fila is None else dict(fila)

    def fetchall(self):
        return [dict(f) for f in self._c.fetchall()]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self._c.close()


class _Conexion:
    def __init__(self, ruta):
        self._db = sqlite3.connect(ruta, detect_types=sqlite3.PARSE_DECLTYPES)
        self._db.row_factory = sqlite3.Row
        self._db.create_function("NOW", 0, lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        self._db.create_function("CONCAT", -1, lambda *a: "".join("" if x is None else str(x) for x in a))
        self._db.create_function("GREATEST", -1, lambda *a: max(a))

    def cursor(self):
        return _Cursor(self._db.cursor())

    def commit(self):
        self._db.commit()

    def rollback(self):
        self._db.rollback()

    def close(self):
        self._db.close()


def _a_datetime(b):
    s = b.decode()
    return datetime.fromisoformat(s) if len(s) > 10 else datetime.fromisoformat(s + " 00:00:00")


sqlite3.register_converter("TIMESTAMP", _a_datetime)
sqlite3.register_converter("DATE", lambda b: date.fromisoformat(b.decode()[:10]))

falso = types.ModuleType("pymysql")
falso.MySQLError = MySQLError
falso.connect = lambda **kw: _Conexion(os.environ["LOGIFLEET_TEST_DB"])
falso.cursors = types.ModuleType("pymysql.cursors")
falso.cursors.DictCursor = object
sys.modules["pymysql"] = falso
sys.modules["pymysql.cursors"] = falso.cursors


# ---------------------------------------------------------------- base de prueba
def _script_sqlite():
    estructura = (SQL / "logifleet_estructura_mysql.sql").read_text(encoding="utf-8")
    estructura = re.sub(r"\)\s*ENGINE=[^;]*;", ");", estructura)
    estructura = "\n".join(l for l in estructura.splitlines() if not l.startswith("ALTER TABLE"))
    datos = (SQL / "logifleet_datos_mysql.sql").read_text(encoding="utf-8")
    datos = re.sub(r"(?im)^\s*(COMMIT|START TRANSACTION|SET [^;]*);", "", datos)
    return estructura + "\n" + datos


_PLANTILLA = None


@pytest.fixture()
def base(tmp_path):
    """Base nueva con los datos de prueba para cada test."""
    global _PLANTILLA
    if _PLANTILLA is None:
        _PLANTILLA = tmp_path.parent / "plantilla.db"
        if _PLANTILLA.exists():
            _PLANTILLA.unlink()
        con = sqlite3.connect(_PLANTILLA)
        con.executescript(_script_sqlite())
        con.commit()
        con.close()
    ruta = tmp_path / "logifleet.db"
    ruta.write_bytes(_PLANTILLA.read_bytes())
    os.environ["LOGIFLEET_TEST_DB"] = str(ruta)
    return ruta


def _cargar(carpeta, nombre):
    """Importa db.py de una app concreta (las dos apps tienen un db.py)."""
    sys.path.insert(0, str(RAIZ / carpeta / "python"))
    for m in ("db", "reglas"):
        sys.modules.pop(m, None)
    try:
        modulo = importlib.import_module("db")
        if nombre == "reglas":
            modulo = importlib.import_module("reglas")
    finally:
        sys.path.pop(0)
    return modulo


@pytest.fixture()
def panel(base):
    return _cargar("2_app_administracion", "db")


@pytest.fixture()
def conductor_db(base):
    return _cargar("3_app_trabajadores", "db")


def sql(consulta, params=()):
    """Lectura directa para comprobar lo que quedó guardado."""
    con = _Conexion(os.environ["LOGIFLEET_TEST_DB"])
    cur = con.cursor()
    cur.execute(consulta, params)
    filas = cur.fetchall()
    con.close()
    return filas
