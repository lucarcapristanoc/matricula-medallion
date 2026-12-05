"""Dashboard de monitoreo del pipeline de matrícula.

Uso: streamlit run monitoreo/app_streamlit.py
"""

import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))
load_dotenv(RAIZ / ".env", override=False)

from ingesta.cargar_bronze import base_datos, conectar  # noqa: E402

RUTA_RESUMEN = RAIZ / "data" / "landing" / "_resumen.json"

st.set_page_config(page_title="Monitoreo matrícula medallion", layout="wide")


@st.cache_resource
def obtener_conexion():
    return conectar()


@st.cache_data(ttl=300)
def consultar(sql: str) -> pd.DataFrame | None:
    """Ejecuta una consulta. Devuelve None si el objeto aún no existe."""
    try:
        cursor = obtener_conexion().cursor()
        try:
            cursor.execute(sql)
            columnas = [c[0] for c in cursor.description]
            return pd.DataFrame(cursor.fetchall(), columns=columnas)
        finally:
            cursor.close()
    except Exception as error:  # noqa: BLE001
        if "does not exist" in str(error) or "not authorized" in str(error):
            return None
        raise


def mostrar(df: pd.DataFrame | None, aviso: str) -> bool:
    if df is None:
        st.info(f"{aviso}: la tabla aún no existe. Ejecute el pipeline.")
        return False
    if df.empty:
        st.info(f"{aviso}: sin datos todavía.")
        return False
    return True


def contar(tabla: str) -> int | None:
    df = consultar(f"SELECT COUNT(*) AS N FROM {tabla}")
    return None if df is None else int(df.iloc[0, 0])


# ---------------------------------------------------------------------------
st.title("Pipeline de matrícula: BRONZE → SILVER → GOLD")
col_titulo, col_boton = st.columns([4, 1])
col_titulo.caption(f"Base: `{base_datos()}` · las consultas se guardan en caché 5 minutos")
if col_boton.button("Refrescar"):
    consultar.clear()
    st.rerun()

try:
    obtener_conexion()
except Exception as error:  # noqa: BLE001
    st.error(f"No se pudo conectar a Snowflake: {error}")
    st.stop()

# Última ejecución -----------------------------------------------------------
st.subheader("Última ejecución")
ultima = consultar("SELECT * FROM CONTROL.VW_RESUMEN_EJECUCION ORDER BY INICIADO_EN DESC LIMIT 1")
if mostrar(ultima, "Ejecuciones"):
    fila = ultima.iloc[0]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Estado", fila["ESTADO"])
    c2.metric("Duración (s)", int(fila["DURACION_SEG"] or 0))
    c3.metric("Último paso", f"{fila['ULTIMA_CAPA']} / {fila['ULTIMO_PROCESO']}")
    c4.metric("Iniciada", str(fila["INICIADO_EN"])[:19])
    st.caption(f"ID: `{fila['ID_EJECUCION']}` · {fila['ULTIMO_MENSAJE'] or ''}")

# Volúmenes ------------------------------------------------------------------
st.subheader("Filas por capa")
bronze = contar("BRONZE.MATRICULA_RAW")
silver = contar("SILVER.MATRICULA")
rechazadas = contar("SILVER.MATRICULA_RECHAZADA")
gold = contar("GOLD.FCT_MATRICULA")
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("BRONZE", f"{bronze:,}" if bronze is not None else "—")
c2.metric("SILVER", f"{silver:,}" if silver is not None else "—")
c3.metric("Rechazadas", f"{rechazadas:,}" if rechazadas is not None else "—")
c4.metric("GOLD (fct)", f"{gold:,}" if gold is not None else "—")
pct = 100 * rechazadas / bronze if bronze and rechazadas is not None else None
c5.metric("% rechazo", f"{pct:.2f} %" if pct is not None else "—")

# Comparación con _resumen.json ---------------------------------------------
st.subheader("Comparación con el generador (_resumen.json)")
if RUTA_RESUMEN.exists():
    resumen = json.loads(RUTA_RESUMEN.read_text(encoding="utf-8"))
    ultima_carga = consultar(
        "SELECT COUNT(*) AS N FROM BRONZE.MATRICULA_RAW WHERE _ID_EJECUCION = "
        "(SELECT _ID_EJECUCION FROM BRONZE.MATRICULA_RAW ORDER BY _CARGADO_EN DESC LIMIT 1)"
    )
    rech_ultima = consultar(
        "SELECT COUNT(*) AS N FROM SILVER.MATRICULA_RECHAZADA WHERE _ID_EJECUCION = "
        "(SELECT _ID_EJECUCION FROM BRONZE.MATRICULA_RAW ORDER BY _CARGADO_EN DESC LIMIT 1)"
    )
    n_carga = None if ultima_carga is None else int(ultima_carga.iloc[0, 0])
    n_rech = None if rech_ultima is None else int(rech_ultima.iloc[0, 0])
    comparacion = pd.DataFrame(
        [
            ["Líneas en BRONZE (última carga)", resumen["lineas_totales"], n_carga],
            ["Líneas no vacías", resumen["lineas_no_vacias"], n_carga],
            ["Líneas rechazadas", resumen["lineas_invalidas_esperadas"], n_rech],
            [
                "Tasa de rechazo (%)",
                round(100 * resumen["tasa_rechazo_esperada"], 2),
                round(100 * n_rech / n_carga, 2) if n_carga and n_rech is not None else None,
            ],
        ],
        columns=["Métrica", "Esperado", "Observado"],
    )
    st.dataframe(comparacion, hide_index=True, use_container_width=True)
else:
    st.info("No existe data/landing/_resumen.json en esta máquina.")

col_izq, col_der = st.columns(2)

# Rechazos por motivo --------------------------------------------------------
with col_izq:
    st.subheader("Rechazos por motivo (última corrida)")
    rechazos = consultar(
        "SELECT MOTIVO, FILAS FROM CONTROL.RECHAZO WHERE ID_EJECUCION = "
        "(SELECT ID_EJECUCION FROM CONTROL.RECHAZO ORDER BY REGISTRADO_EN DESC LIMIT 1) "
        "ORDER BY FILAS DESC"
    )
    if mostrar(rechazos, "Rechazos"):
        st.bar_chart(rechazos.set_index("MOTIVO")["FILAS"], horizontal=True)

# Tests dbt ------------------------------------------------------------------
with col_der:
    st.subheader("Tests dbt por modelo (última corrida)")
    calidad = consultar(
        "SELECT MODELO, RESULTADO, COUNT(*) AS TESTS FROM CONTROL.CALIDAD WHERE ID_EJECUCION = "
        "(SELECT ID_EJECUCION FROM CONTROL.CALIDAD ORDER BY REGISTRADO_EN DESC LIMIT 1) "
        "GROUP BY MODELO, RESULTADO ORDER BY MODELO"
    )
    if mostrar(calidad, "Calidad"):
        tabla = calidad.pivot_table(
            index="MODELO", columns="RESULTADO", values="TESTS", fill_value=0
        )
        for resultado in ("PASS", "FAIL", "WARN"):
            if resultado not in tabla.columns:
                tabla[resultado] = 0
        st.dataframe(tabla[["PASS", "FAIL", "WARN"]], use_container_width=True)

# Tendencia ------------------------------------------------------------------
st.subheader("Ejecuciones por fecha y estado")
tendencia = consultar(
    "SELECT TO_DATE(INICIADO_EN) AS FECHA, ESTADO, COUNT(*) AS EJECUCIONES "
    "FROM CONTROL.EJECUCION GROUP BY 1, 2 ORDER BY 1"
)
if mostrar(tendencia, "Ejecuciones"):
    st.bar_chart(tendencia, x="FECHA", y="EJECUCIONES", color="ESTADO")

# Errores recientes ----------------------------------------------------------
st.subheader("Errores recientes")
errores = consultar(
    "SELECT REGISTRADO_EN, ID_EJECUCION, CAPA, PROCESO, MENSAJE FROM CONTROL.PIPELINE_LOG "
    "WHERE ESTADO = 'FALLIDO' ORDER BY REGISTRADO_EN DESC LIMIT 20"
)
if errores is None:
    st.info("La bitácora aún no existe.")
elif errores.empty:
    st.success("Sin errores registrados.")
else:
    st.dataframe(errores, hide_index=True, use_container_width=True)
