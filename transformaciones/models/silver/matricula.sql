{{
    config(
        materialized='incremental',
        unique_key='id_matricula',
        incremental_strategy='merge',
        on_schema_change='fail'
    )
}}
-- MATRÍCULAS VÁLIDAS Y DEDUPLICADAS: SE CONSERVA LA CARGA MÁS RECIENTE DE CADA ID.
SELECT
    CAST(ID_MATRICULA     AS VARCHAR)        AS ID_MATRICULA,
    CAST(COD_ESTUDIANTE   AS VARCHAR)        AS COD_ESTUDIANTE,
    CAST(DNI              AS VARCHAR)        AS DNI,
    CAST(NOMBRES          AS VARCHAR)        AS NOMBRES,
    CAST(APELLIDOS        AS VARCHAR)        AS APELLIDOS,
    CAST(SEXO             AS VARCHAR)        AS SEXO,
    CAST(FECHA_NACIMIENTO AS DATE)           AS FECHA_NACIMIENTO,
    CAST(FACULTAD         AS VARCHAR)        AS FACULTAD,
    CAST(CARRERA          AS VARCHAR)        AS CARRERA,
    CAST(SEMESTRE         AS NUMBER(38, 0))  AS SEMESTRE,
    CAST(CICLO            AS VARCHAR)        AS CICLO,
    CAST(CREDITOS         AS NUMBER(38, 0))  AS CREDITOS,
    CAST(PROMEDIO         AS NUMBER(5, 2))   AS PROMEDIO,
    CAST(ESTADO           AS VARCHAR)        AS ESTADO,
    CAST(FECHA_MATRICULA  AS DATE)           AS FECHA_MATRICULA,
    CAST(MONTO_PAGO       AS NUMBER(12, 2))  AS MONTO_PAGO,
    CAST(EDAD             AS NUMBER(38, 0))  AS EDAD,
    CAST(_ARCHIVO         AS VARCHAR)        AS _ARCHIVO,
    CAST(_NUM_FILA        AS NUMBER(38, 0))  AS _NUM_FILA,
    CAST(_ID_EJECUCION    AS VARCHAR)        AS _ID_EJECUCION,
    CAST(_CARGADO_EN      AS TIMESTAMP_NTZ)  AS _CARGADO_EN
FROM {{ ref('int_matricula_validada') }}
WHERE MOTIVO_RECHAZO IS NULL
{% if is_incremental() %}
    AND _CARGADO_EN > (SELECT COALESCE(MAX(_CARGADO_EN), '1900-01-01'::TIMESTAMP_NTZ) FROM {{ this }})
{% endif %}
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY ID_MATRICULA
    ORDER BY _CARGADO_EN DESC, _ARCHIVO, _NUM_FILA
) = 1
