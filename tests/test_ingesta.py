"""Pruebas de la ingesta con un cursor simulado (sin conexión a Snowflake)."""

import json
import logging
import re

import pytest

from ingesta.cargar_bronze import cargar_bronze


class CursorSimulado:
    def __init__(self, registro: list[str], filas_copy: list[int]):
        self.registro = registro
        self.filas_copy = filas_copy
        self.description = None
        self._resultado: list = []

    def execute(self, sql, params=None):
        self.registro.append(sql if params is None else f"{sql} || {params}")
        if sql.lstrip().upper().startswith("COPY INTO"):
            self.description = [("file",), ("status",), ("rows_parsed",), ("rows_loaded",)]
            self._resultado = [
                (f"f{i}.csv.gz", "LOADED", n, n) for i, n in enumerate(self.filas_copy)
            ]
        else:
            self.description = None
            self._resultado = []
        return self

    def fetchall(self):
        return self._resultado

    def close(self):
        pass


class ConexionSimulada:
    def __init__(self, filas_copy: list[int]):
        self.sentencias: list[str] = []
        self.filas_copy = filas_copy

    def cursor(self):
        return CursorSimulado(self.sentencias, self.filas_copy)


@pytest.fixture
def csv_con_resumen(tmp_path):
    archivo = tmp_path / "mi carpeta" / "matricula.csv"
    archivo.parent.mkdir()
    archivo.write_text("ENCABEZADO\nA;B\n\nC;D\n", encoding="utf-8")
    (archivo.parent / "_resumen.json").write_text(
        json.dumps({"lineas_totales": 3, "lineas_no_vacias": 2}), encoding="utf-8"
    )
    return archivo


def _indice(sentencias, prefijo):
    return next(i for i, s in enumerate(sentencias) if s.lstrip().upper().startswith(prefijo))


def test_put_y_copy_forma_y_orden(csv_con_resumen):
    conexion = ConexionSimulada([3])
    filas = cargar_bronze(conexion, csv_con_resumen, "run_001")
    assert filas == 3
    s = conexion.sentencias
    i_put, i_copy = _indice(s, "PUT"), _indice(s, "COPY INTO")
    assert i_put < i_copy
    put = s[i_put]
    ruta = csv_con_resumen.resolve().as_posix()
    assert put.startswith(f"PUT 'file://{ruta}' @BRONZE.MATRICULA_STAGE/run_001/")
    assert "AUTO_COMPRESS=TRUE" in put and "PARALLEL=8" in put and "OVERWRITE=TRUE" in put
    copy = s[i_copy]
    assert "BRONZE.MATRICULA_RAW" in copy
    assert "(CONTENIDO, _ARCHIVO, _NUM_FILA, _ID_EJECUCION, _CARGADO_EN)" in copy
    assert "METADATA$FILENAME" in copy and "METADATA$FILE_ROW_NUMBER" in copy
    assert "'run_001'" in copy and "CURRENT_TIMESTAMP()" in copy
    assert "FIELD_DELIMITER = NONE" in copy and "SKIP_HEADER = 1" in copy
    assert "ON_ERROR = 'CONTINUE'" in copy
    assert any("CREATE STAGE IF NOT EXISTS BRONZE.MATRICULA_STAGE" in x for x in s)
    assert any("CONSTRAINT PK_MATRICULA_RAW PRIMARY KEY (_ARCHIVO, _NUM_FILA)" in x for x in s)


def test_sin_truncate(csv_con_resumen):
    conexion = ConexionSimulada([3])
    cargar_bronze(conexion, csv_con_resumen, "run_002")
    assert not any(re.search(r"\bTRUNCATE\b", s.upper()) for s in conexion.sentencias)


def test_registra_bitacora(csv_con_resumen):
    conexion = ConexionSimulada([2])
    cargar_bronze(conexion, csv_con_resumen, "run_003")
    s = conexion.sentencias
    assert any("MERGE INTO CONTROL.EJECUCION" in x for x in s)
    log = [x for x in s if "INSERT INTO CONTROL.PIPELINE_LOG" in x]
    assert log and "copy_into" in log[-1] and "EXITOSO" in log[-1]


def test_advertencia_si_no_coincide_resumen(csv_con_resumen, caplog):
    conexion = ConexionSimulada([99])
    with caplog.at_level(logging.WARNING):
        cargar_bronze(conexion, csv_con_resumen, "run_004")
    assert any("no coincide" in r.message for r in caplog.records)


def test_sin_advertencia_si_coincide_no_vacias(csv_con_resumen, caplog):
    conexion = ConexionSimulada([2])
    with caplog.at_level(logging.WARNING):
        cargar_bronze(conexion, csv_con_resumen, "run_005")
    assert not any("no coincide" in r.message for r in caplog.records)


@pytest.mark.parametrize(
    "malicioso", ["x'; DROP TABLE T; --", "", "a" * 65, "run 1", "../otro", None]
)
def test_rechaza_id_ejecucion_malicioso(csv_con_resumen, malicioso):
    conexion = ConexionSimulada([3])
    with pytest.raises(ValueError):
        cargar_bronze(conexion, csv_con_resumen, malicioso)
    assert conexion.sentencias == []


def test_suma_varios_archivos(csv_con_resumen):
    conexion = ConexionSimulada([1, 1, 1])
    assert cargar_bronze(conexion, csv_con_resumen, "run_006") == 3


def test_fallo_registra_fallido(csv_con_resumen):
    class ConexionQueFalla(ConexionSimulada):
        def cursor(self):
            cursor = super().cursor()
            original = cursor.execute

            def execute(sql, params=None):
                if sql.startswith("PUT"):
                    raise RuntimeError("error de red")
                return original(sql, params)

            cursor.execute = execute
            return cursor

    conexion = ConexionQueFalla([3])
    with pytest.raises(RuntimeError):
        cargar_bronze(conexion, csv_con_resumen, "run_007")
    assert any("FALLIDO" in x and "error de red" in x for x in conexion.sentencias)
