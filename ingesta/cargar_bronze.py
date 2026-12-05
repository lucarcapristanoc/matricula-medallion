"""Ingesta a BRONZE con PUT + COPY INTO hacia un stage interno de Snowflake.

También contiene utilidades compartidas por Dagster y Streamlit:
conexión key-pair, resolución de la base, bitácora en CONTROL, parseo Python
equivalente a `stg_matricula` y ejecución del DDL.

Uso:
    python -m ingesta.cargar_bronze --archivo data/landing/matricula.csv
    python -m ingesta.cargar_bronze --ddl sql/ddl_control.sql
"""

import argparse
import datetime as dt
import json
import logging
import os
import re
import time
from pathlib import Path

logger = logging.getLogger(__name__)

RAIZ = Path(__file__).resolve().parents[1]
ARCHIVO_DEFECTO = RAIZ / "data" / "landing" / "matricula.csv"
DDL_DEFECTO = RAIZ / "sql" / "ddl_control.sql"

PATRON_ID_EJECUCION = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
PATRON_IDENTIFICADOR = re.compile(r"^[A-Za-z_][A-Za-z0-9_$]{0,254}$")

BASES_POR_TARGET = {"dev": "MATRICULA_DEV", "prod": "MATRICULA_PROD"}

CAMPOS = [
    "id_matricula",
    "cod_estudiante",
    "dni",
    "nombres",
    "apellidos",
    "sexo",
    "fecha_nacimiento",
    "facultad",
    "carrera",
    "semestre",
    "ciclo",
    "creditos",
    "promedio",
    "estado",
    "fecha_matricula",
    "monto_pago",
]

SQL_ESTRUCTURA_BRONZE = [
    "CREATE SCHEMA IF NOT EXISTS BRONZE",
    "CREATE STAGE IF NOT EXISTS BRONZE.MATRICULA_STAGE "
    "COMMENT = 'Stage interno para los CSV de matrícula'",
    """CREATE TABLE IF NOT EXISTS BRONZE.MATRICULA_RAW (
    CONTENIDO STRING,
    _ARCHIVO STRING NOT NULL,
    _NUM_FILA NUMBER NOT NULL,
    _ID_EJECUCION STRING NOT NULL,
    _CARGADO_EN TIMESTAMP_NTZ NOT NULL,
    CONSTRAINT PK_MATRICULA_RAW PRIMARY KEY (_ARCHIVO, _NUM_FILA)
)""",
]


# ---------------------------------------------------------------------------
# Conexión
# ---------------------------------------------------------------------------
def base_datos() -> str:
    """Base del target: `DBT_TARGET` → base; `SNOWFLAKE_DATABASE` la sobrescribe."""
    explicita = os.getenv("SNOWFLAKE_DATABASE")
    if explicita:
        return explicita.upper()
    target = os.getenv("DBT_TARGET", "dev").lower()
    if target not in BASES_POR_TARGET:
        raise ValueError(f"DBT_TARGET desconocido: {target!r} (use dev o prod)")
    return BASES_POR_TARGET[target]


def _leer_llave_privada(ruta: str, frase: str | None) -> bytes:
    """Carga la llave .p8 y la devuelve en DER (PKCS8) para el conector."""
    from cryptography.hazmat.primitives import serialization

    with open(ruta, "rb") as f:
        llave = serialization.load_pem_private_key(
            f.read(), password=frase.encode() if frase else None
        )
    return llave.private_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )


def conectar(base: str | None = None):
    """Abre una conexión con autenticación key-pair leída de variables de entorno."""
    import snowflake.connector

    try:
        from dotenv import load_dotenv

        load_dotenv(RAIZ / ".env", override=False)
    except ImportError:  # pragma: no cover
        pass

    faltantes = [
        v
        for v in ("SNOWFLAKE_ACCOUNT", "SNOWFLAKE_USER", "SNOWFLAKE_PRIVATE_KEY_PATH")
        if not os.getenv(v)
    ]
    if faltantes:
        raise RuntimeError(f"Faltan variables de entorno: {', '.join(faltantes)}")

    return snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=os.environ["SNOWFLAKE_USER"],
        private_key=_leer_llave_privada(
            os.environ["SNOWFLAKE_PRIVATE_KEY_PATH"],
            os.getenv("SNOWFLAKE_PRIVATE_KEY_PASSPHRASE") or None,
        ),
        role=os.getenv("SNOWFLAKE_ROLE", "ROL_TRANSFORMACION"),
        warehouse=os.getenv("SNOWFLAKE_WAREHOUSE", "WH_PRUEBAS"),
        database=base or base_datos(),
        application="matricula_medallion",
    )


# ---------------------------------------------------------------------------
# Bitácora
# ---------------------------------------------------------------------------
SQL_MERGE_EJECUCION = """MERGE INTO CONTROL.EJECUCION AS T
USING (SELECT %s AS ID_EJECUCION, %s AS ESTADO) AS S
    ON T.ID_EJECUCION = S.ID_EJECUCION
WHEN MATCHED THEN UPDATE SET
    ESTADO = CASE WHEN T.ESTADO = 'FALLIDO' THEN 'FALLIDO' ELSE S.ESTADO END,
    FINALIZADO_EN = CASE WHEN S.ESTADO = 'INICIADO' THEN T.FINALIZADO_EN
                         ELSE CURRENT_TIMESTAMP()::TIMESTAMP_NTZ END
WHEN NOT MATCHED THEN INSERT (ID_EJECUCION, INICIADO_EN, FINALIZADO_EN, ESTADO)
    VALUES (S.ID_EJECUCION, CURRENT_TIMESTAMP()::TIMESTAMP_NTZ,
            CASE WHEN S.ESTADO = 'INICIADO' THEN NULL
                 ELSE CURRENT_TIMESTAMP()::TIMESTAMP_NTZ END,
            S.ESTADO)"""

SQL_INSERT_LOG = """INSERT INTO CONTROL.PIPELINE_LOG
    (ID_EJECUCION, CAPA, PROCESO, ESTADO, FILAS, DURACION_SEG, REGISTRADO_EN, MENSAJE)
SELECT %s, %s, %s, %s, %s, %s, CURRENT_TIMESTAMP()::TIMESTAMP_NTZ, %s"""


def registrar_log(
    conexion,
    id_ejecucion: str,
    capa: str,
    proceso: str,
    estado: str,
    filas: int | None = None,
    duracion_seg: float | None = None,
    mensaje: str | None = None,
) -> None:
    """MERGE en CONTROL.EJECUCION + INSERT en CONTROL.PIPELINE_LOG.

    Nunca rompe el pipeline: si la bitácora falla, solo registra una advertencia.
    """
    try:
        cursor = conexion.cursor()
        try:
            cursor.execute(SQL_MERGE_EJECUCION, (id_ejecucion, estado))
            cursor.execute(
                SQL_INSERT_LOG,
                (
                    id_ejecucion,
                    capa,
                    proceso,
                    estado,
                    filas,
                    None if duracion_seg is None else round(duracion_seg, 3),
                    mensaje[:4000] if mensaje else None,
                ),
            )
        finally:
            cursor.close()
    except Exception as error:  # noqa: BLE001 - la bitácora no debe detener el pipeline
        logger.warning("No se pudo registrar la bitácora (%s/%s): %s", capa, proceso, error)


# ---------------------------------------------------------------------------
# Parseo (equivalente Python de stg_matricula)
# ---------------------------------------------------------------------------
def parsear_contenido(contenido: str | None) -> dict:
    """Replica `stg_matricula`: TRIM(SPLIT_PART(CONTENIDO, ';', n)) y NUM_CAMPOS.

    - NULL → todos los campos NULL y num_campos = 0.
    - Las posiciones que no existen devuelven '' (igual que SPLIT_PART).
    """
    if contenido is None:
        resultado = {campo: None for campo in CAMPOS}
        resultado["num_campos"] = 0
        return resultado
    partes = contenido.split(";")
    resultado = {
        campo: (partes[i].strip(" ") if i < len(partes) else "") for i, campo in enumerate(CAMPOS)
    }
    resultado["num_campos"] = contenido.count(";") + 1
    return resultado


# ---------------------------------------------------------------------------
# DDL
# ---------------------------------------------------------------------------
def _validar_identificador(valor: str) -> str:
    if not PATRON_IDENTIFICADOR.match(valor):
        raise ValueError(f"Identificador no válido: {valor!r}")
    return valor.upper()


def ejecutar_ddl(conexion, ruta: str | Path = DDL_DEFECTO) -> None:
    """Crea el warehouse y la base si faltan y ejecuta el DDL idempotente."""
    warehouse = _validar_identificador(os.getenv("SNOWFLAKE_WAREHOUSE", "WH_PRUEBAS"))
    base = _validar_identificador(base_datos())
    cursor = conexion.cursor()
    try:
        try:
            cursor.execute(
                f"CREATE WAREHOUSE IF NOT EXISTS {warehouse} WITH WAREHOUSE_SIZE = 'XSMALL' "
                "AUTO_SUSPEND = 60 AUTO_RESUME = TRUE INITIALLY_SUSPENDED = TRUE"
            )
        except Exception as error:  # noqa: BLE001 - puede faltar el privilegio
            logger.warning("No se pudo crear el warehouse %s: %s", warehouse, error)
        cursor.execute(f"USE WAREHOUSE {warehouse}")
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS {base}")
        cursor.execute(f"USE DATABASE {base}")
    finally:
        cursor.close()
    sql = Path(ruta).read_text(encoding="utf-8")
    for cur in conexion.execute_string(sql, remove_comments=True):
        cur.close()
    logger.info("DDL ejecutado en %s", base)


# ---------------------------------------------------------------------------
# Carga
# ---------------------------------------------------------------------------
def _leer_resumen(archivo: Path) -> dict | None:
    ruta = archivo.parent / "_resumen.json"
    if not ruta.exists():
        return None
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def _sumar_filas_cargadas(cursor) -> int:
    """Suma ROWS_LOADED de todas las filas del resultado de COPY INTO."""
    filas = cursor.fetchall() or []
    nombres = [d[0].lower() for d in (cursor.description or [])]
    if "rows_loaded" not in nombres:
        return 0
    idx = nombres.index("rows_loaded")
    return sum(int(fila[idx] or 0) for fila in filas)


def cargar_bronze(conexion, archivo: str | Path, id_ejecucion: str) -> int:
    """PUT del archivo local al stage interno y COPY INTO BRONZE.MATRICULA_RAW.

    BRONZE es append-only: no se trunca nunca. Devuelve las filas cargadas.
    """
    if not PATRON_ID_EJECUCION.match(id_ejecucion or ""):
        raise ValueError(f"id_ejecucion no válido: {id_ejecucion!r}")
    archivo = Path(archivo).resolve()
    if not archivo.exists():
        raise FileNotFoundError(f"No existe el archivo {archivo}")

    ruta_put = archivo.as_posix()  # absoluta, con '/', soporta unidades de Windows
    inicio = time.perf_counter()
    cursor = conexion.cursor()
    try:
        for sentencia in SQL_ESTRUCTURA_BRONZE:
            cursor.execute(sentencia)
        cursor.execute(
            f"PUT 'file://{ruta_put}' @BRONZE.MATRICULA_STAGE/{id_ejecucion}/ "
            "AUTO_COMPRESS=TRUE PARALLEL=8 OVERWRITE=TRUE"
        )
        cursor.execute(
            f"""COPY INTO BRONZE.MATRICULA_RAW
    (CONTENIDO, _ARCHIVO, _NUM_FILA, _ID_EJECUCION, _CARGADO_EN)
FROM (
    SELECT $1, METADATA$FILENAME, METADATA$FILE_ROW_NUMBER, '{id_ejecucion}',
           CURRENT_TIMESTAMP()::TIMESTAMP_NTZ
    FROM @BRONZE.MATRICULA_STAGE/{id_ejecucion}/
)
FILE_FORMAT = (TYPE = CSV FIELD_DELIMITER = NONE SKIP_HEADER = 1)
ON_ERROR = 'CONTINUE'"""
        )
        filas = _sumar_filas_cargadas(cursor)
    except Exception as error:
        registrar_log(
            conexion,
            id_ejecucion,
            "BRONZE",
            "copy_into",
            "FALLIDO",
            duracion_seg=time.perf_counter() - inicio,
            mensaje=str(error),
        )
        raise
    finally:
        cursor.close()

    mensaje = f"{filas} filas cargadas desde {archivo.name}"
    resumen = _leer_resumen(archivo)
    if resumen is not None:
        esperadas = {resumen.get("lineas_totales"), resumen.get("lineas_no_vacias")}
        if filas not in esperadas:
            aviso = (
                f"ROWS_LOADED={filas} no coincide con _resumen.json "
                f"(lineas_totales={resumen.get('lineas_totales')}, "
                f"lineas_no_vacias={resumen.get('lineas_no_vacias')})"
            )
            logger.warning(aviso)
            mensaje += f". ADVERTENCIA: {aviso}"

    registrar_log(
        conexion,
        id_ejecucion,
        "BRONZE",
        "copy_into",
        "EXITOSO",
        filas=filas,
        duracion_seg=time.perf_counter() - inicio,
        mensaje=mensaje,
    )
    logger.info(mensaje)
    return filas


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Carga el CSV de matrícula a BRONZE.")
    parser.add_argument("--archivo", default=str(ARCHIVO_DEFECTO), help="CSV a cargar")
    parser.add_argument(
        "--id-ejecucion",
        default=f"manual_{dt.datetime.now():%Y%m%d_%H%M%S}",
        help="Identificador de la ejecución",
    )
    parser.add_argument("--ddl", help="Ejecuta solo este archivo DDL y termina")
    args = parser.parse_args()

    conexion = conectar()
    try:
        if args.ddl:
            ejecutar_ddl(conexion, args.ddl)
            return
        filas = cargar_bronze(conexion, args.archivo, args.id_ejecucion)
        registrar_log(
            conexion,
            args.id_ejecucion,
            "BRONZE",
            "bronze_matricula",
            "EXITOSO",
            filas=filas,
            mensaje="Carga manual desde la CLI",
        )
        print(f"Filas cargadas: {filas}")
    finally:
        conexion.close()


if __name__ == "__main__":
    main()
