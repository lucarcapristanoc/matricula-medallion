"""Assets de Dagster: bronze_matricula → dbt_matricula → calidad_matricula.

IMPORTANTE: no usar `from __future__ import annotations`; Dagster necesita resolver
las anotaciones de `Config` en tiempo de ejecución.
"""

import json
import os
import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from dagster import (
    AssetExecutionContext,
    AssetKey,
    AssetSpec,
    Config,
    Failure,
    MaterializeResult,
    asset,
)
from dagster_dbt import DagsterDbtTranslator, DbtCliResource, DbtProject, dbt_assets
from dotenv import load_dotenv

from generador.generar_matricula import generar
from ingesta.cargar_bronze import cargar_bronze, conectar, registrar_log

RAIZ = Path(__file__).resolve().parents[1]
load_dotenv(RAIZ / ".env", override=False)

DIR_DBT = RAIZ / "transformaciones"
RUTA_TARGET = DIR_DBT / "target"
DBT_TARGET = os.getenv("DBT_TARGET", "dev")
FUENTE_BRONZE = "source.matricula.bronze.matricula_raw"

dbt_project = DbtProject(project_dir=DIR_DBT, profiles_dir=DIR_DBT, target=DBT_TARGET)
dbt_project.prepare_if_dev()

MAPEO_RESULTADOS = {
    "pass": "PASS",
    "success": "PASS",
    "fail": "FAIL",
    "error": "FAIL",
    "warn": "WARN",
    "skipped": "WARN",
}


# ---------------------------------------------------------------------------
# Bitácora común
# ---------------------------------------------------------------------------
@contextmanager
def bitacora(id_ejecucion: str, capa: str, proceso: str) -> Iterator[dict]:
    """Registra INICIADO y luego EXITOSO o FALLIDO, con filas y duración.

    El diccionario devuelto expone la conexión y permite informar las filas.
    """
    conexion = conectar()
    estado: dict[str, Any] = {"conexion": conexion, "filas": None}
    inicio = time.perf_counter()
    registrar_log(conexion, id_ejecucion, capa, proceso, "INICIADO")
    try:
        yield estado
    except BaseException as error:
        registrar_log(
            conexion,
            id_ejecucion,
            capa,
            proceso,
            "FALLIDO",
            filas=estado["filas"],
            duracion_seg=time.perf_counter() - inicio,
            mensaje=f"{type(error).__name__}: {error}"[:4000],
        )
        raise
    else:
        registrar_log(
            conexion,
            id_ejecucion,
            capa,
            proceso,
            "EXITOSO",
            filas=estado["filas"],
            duracion_seg=time.perf_counter() - inicio,
        )
    finally:
        conexion.close()


# ---------------------------------------------------------------------------
# 1. BRONZE
# ---------------------------------------------------------------------------
class ConfigBronze(Config):
    archivo: str = "data/landing/matricula.csv"
    filas: int = int(os.getenv("FILAS", "1000000"))
    semilla: int = 42


@asset(
    name="bronze_matricula",
    group_name="bronze",
    description="Genera el CSV si no existe y lo carga a BRONZE.MATRICULA_RAW (PUT + COPY INTO).",
    kinds={"snowflake", "python"},
)
def bronze_matricula(context: AssetExecutionContext, config: ConfigBronze) -> MaterializeResult:
    archivo = Path(config.archivo)
    if not archivo.is_absolute():
        archivo = RAIZ / archivo
    if not archivo.exists():
        context.log.info(f"No existe {archivo}; se generan {config.filas} registros")
        generar(config.filas, config.semilla, archivo)

    with bitacora(context.run_id, "BRONZE", "bronze_matricula") as registro:
        filas = cargar_bronze(registro["conexion"], archivo, context.run_id)
        registro["filas"] = filas

    return MaterializeResult(
        metadata={"filas_cargadas": filas, "archivo": str(archivo), "id_ejecucion": context.run_id}
    )


# ---------------------------------------------------------------------------
# 2. SILVER y GOLD con dbt
# ---------------------------------------------------------------------------
class TraductorMatricula(DagsterDbtTranslator):
    """Hace que la fuente bronze.matricula_raw sea el asset bronze_matricula."""

    def get_asset_spec(
        self, manifest: Mapping[str, Any], unique_id: str, project: DbtProject | None
    ) -> AssetSpec:
        spec = super().get_asset_spec(manifest, unique_id, project)
        if unique_id == FUENTE_BRONZE:
            return spec.replace_attributes(key=AssetKey("bronze_matricula"))
        return spec


def _leer_json(nombre: str) -> dict:
    with open(RUTA_TARGET / nombre, encoding="utf-8") as f:
        return json.load(f)


def resultados_tests() -> list[tuple[str, str, str, int | None]]:
    """Lee run_results.json y manifest.json: (modelo, regla, resultado, filas_fallidas)."""
    run_results = _leer_json("run_results.json")
    manifest = _leer_json("manifest.json")
    nodos = manifest.get("nodes", {})
    filas = []
    for resultado in run_results.get("results", []):
        uid = resultado.get("unique_id", "")
        if not uid.startswith("test."):
            continue
        nodo = nodos.get(uid, {})
        metadatos = nodo.get("test_metadata") or {}
        nombre_test = metadatos.get("name") or nodo.get("name", uid)
        columna = nodo.get("column_name") or ""
        regla = f"{nombre_test}({columna})" if metadatos else nombre_test
        modelo = (nodo.get("attached_node") or "").split(".")[-1]
        if not modelo:
            dependencias = nodo.get("depends_on", {}).get("nodes", [])
            modelo = dependencias[0].split(".")[-1] if dependencias else "desconocido"
        estado = MAPEO_RESULTADOS.get(str(resultado.get("status")).lower(), "WARN")
        filas.append((modelo, regla[:500], estado, resultado.get("failures")))
    return filas


def escribir_calidad(conexion, id_ejecucion: str) -> int:
    """Escribe en CONTROL.CALIDAD una fila por test de la última invocación de dbt."""
    filas = resultados_tests()
    if not filas:
        return 0
    cursor = conexion.cursor()
    try:
        for i in range(0, len(filas), 200):
            lote = filas[i : i + 200]
            valores = ", ".join(["(%s, %s, %s, %s, %s)"] * len(lote))
            parametros = [v for fila in lote for v in (id_ejecucion, *fila)]
            cursor.execute(
                "INSERT INTO CONTROL.CALIDAD "
                "(ID_EJECUCION, MODELO, REGLA, RESULTADO, FILAS_FALLIDAS, REGISTRADO_EN) "
                "SELECT COLUMN1, COLUMN2, COLUMN3, COLUMN4, COLUMN5, "
                f"CURRENT_TIMESTAMP()::TIMESTAMP_NTZ FROM VALUES {valores}",
                parametros,
            )
    finally:
        cursor.close()
    return len(filas)


@dbt_assets(
    manifest=dbt_project.manifest_path,
    project=dbt_project,
    dagster_dbt_translator=TraductorMatricula(),
    name="dbt_matricula",
)
def dbt_matricula(context: AssetExecutionContext, dbt: DbtCliResource):
    with bitacora(context.run_id, "SILVER_GOLD", "dbt_build") as registro:
        invocacion = dbt.cli(
            ["build"], context=context, raise_on_error=False, target_path=RUTA_TARGET
        )
        yield from invocacion.stream()
        if not invocacion.is_successful():
            # Primero se deja constancia de la calidad y luego se propaga el error.
            try:
                escribir_calidad(registro["conexion"], context.run_id)
            except Exception as error:  # noqa: BLE001
                context.log.warning(f"No se pudo escribir CONTROL.CALIDAD: {error}")
            raise Failure(
                description="dbt build terminó con errores. Revise CONTROL.CALIDAD.",
                metadata={"run_results": str(RUTA_TARGET / "run_results.json")},
            )


# ---------------------------------------------------------------------------
# 3. CONTROL de calidad
# ---------------------------------------------------------------------------
SQL_RECHAZO = """INSERT INTO CONTROL.RECHAZO (ID_EJECUCION, MOTIVO, FILAS, REGISTRADO_EN)
SELECT %s, MOTIVO_RECHAZO, COUNT(*), CURRENT_TIMESTAMP()::TIMESTAMP_NTZ
FROM SILVER.MATRICULA_RECHAZADA
WHERE _ID_EJECUCION = (
    SELECT _ID_EJECUCION FROM BRONZE.MATRICULA_RAW ORDER BY _CARGADO_EN DESC LIMIT 1
)
GROUP BY MOTIVO_RECHAZO"""


@asset(
    name="calidad_matricula",
    group_name="control",
    deps=[dbt_matricula],
    description="Registra los resultados de los tests de dbt y el resumen de rechazos en CONTROL.",
    kinds={"snowflake", "python"},
)
def calidad_matricula(context: AssetExecutionContext) -> MaterializeResult:
    with bitacora(context.run_id, "CONTROL", "calidad_matricula") as registro:
        conexion = registro["conexion"]
        tests = escribir_calidad(conexion, context.run_id)
        cursor = conexion.cursor()
        try:
            cursor.execute(SQL_RECHAZO, (context.run_id,))
            motivos = cursor.rowcount or 0
        finally:
            cursor.close()
        registro["filas"] = tests
    return MaterializeResult(metadata={"tests_registrados": tests, "motivos_rechazo": motivos})
