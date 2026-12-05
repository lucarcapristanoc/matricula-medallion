-- TODAS LAS LÍNEAS DE BRONZE, TIPADAS Y NORMALIZADAS, CON EL PRIMER MOTIVO DE RECHAZO.
-- MOTIVO_RECHAZO ES NULL SI LA FILA ES VÁLIDA (REGLAS EN EL ORDEN DE LA SECCIÓN 7).
WITH STG AS (
    SELECT * FROM {{ ref('stg_matricula') }}
),

TIPADA AS (
    SELECT
        NULLIF(ID_MATRICULA, '')                                        AS ID_MATRICULA,
        NULLIF(COD_ESTUDIANTE, '')                                      AS COD_ESTUDIANTE,
        DNI,
        INITCAP(REGEXP_REPLACE(NOMBRES, ' +', ' '))                     AS NOMBRES,
        INITCAP(REGEXP_REPLACE(APELLIDOS, ' +', ' '))                   AS APELLIDOS,
        UPPER(SEXO)                                                     AS SEXO,
        COALESCE(
            TRY_TO_DATE(FECHA_NACIMIENTO, 'DD/MM/YYYY'),
            TRY_TO_DATE(FECHA_NACIMIENTO, 'YYYY-MM-DD')
        )                                                               AS FECHA_NACIMIENTO,
        UPPER(REGEXP_REPLACE(FACULTAD, ' +', ' '))                      AS FACULTAD,
        UPPER(REGEXP_REPLACE(CARRERA, ' +', ' '))                       AS CARRERA,
        IFF(REGEXP_LIKE(SEMESTRE, '-?[0-9]+'), TRY_TO_NUMBER(SEMESTRE), NULL) AS SEMESTRE,
        NULLIF(CICLO, '')                                               AS CICLO,
        IFF(REGEXP_LIKE(CREDITOS, '-?[0-9]+'), TRY_TO_NUMBER(CREDITOS), NULL) AS CREDITOS,
        -- LA COMA DECIMAL SE ACEPTA SOLO EN EL PROMEDIO
        TRY_TO_NUMBER(REPLACE(PROMEDIO, ',', '.'), 5, 2)                AS PROMEDIO,
        IFF(
            UPPER(TRIM(ESTADO)) IN ('MATRICULADO', 'RETIRADO', 'EGRESADO'),
            UPPER(TRIM(ESTADO)),
            NULL
        )                                                               AS ESTADO,
        COALESCE(
            TRY_TO_DATE(FECHA_MATRICULA, 'DD/MM/YYYY'),
            TRY_TO_DATE(FECHA_MATRICULA, 'YYYY-MM-DD')
        )                                                               AS FECHA_MATRICULA,
        -- SIN REEMPLAZAR COMAS: EN 1,250.50 LA COMA ES SEPARADOR DE MILES Y SE RECHAZA
        TRY_TO_NUMBER(MONTO_PAGO, 12, 2)                                AS MONTO_PAGO,
        NUM_CAMPOS,
        CONTENIDO,
        _ARCHIVO,
        _NUM_FILA,
        _ID_EJECUCION,
        _CARGADO_EN
    FROM STG
),

CON_EDAD AS (
    SELECT
        *,
        FLOOR(MONTHS_BETWEEN(FECHA_MATRICULA, FECHA_NACIMIENTO) / 12) AS EDAD
    FROM TIPADA
)

SELECT
    ID_MATRICULA,
    COD_ESTUDIANTE,
    DNI,
    NOMBRES,
    APELLIDOS,
    SEXO,
    FECHA_NACIMIENTO,
    FACULTAD,
    CARRERA,
    SEMESTRE,
    CICLO,
    CREDITOS,
    PROMEDIO,
    ESTADO,
    FECHA_MATRICULA,
    MONTO_PAGO,
    EDAD,
    NUM_CAMPOS,
    CASE
        WHEN NUM_CAMPOS <> 16                                   THEN 'ESTRUCTURA_INVALIDA'
        WHEN ID_MATRICULA IS NULL                               THEN 'ID_NULO'
        WHEN NOT REGEXP_LIKE(COALESCE(DNI, ''), '[0-9]{8}')     THEN 'DNI_INVALIDO'
        WHEN FECHA_NACIMIENTO IS NULL                           THEN 'FECHA_NAC_INVALIDA'
        WHEN FECHA_MATRICULA IS NULL                            THEN 'FECHA_MAT_INVALIDA'
        WHEN COALESCE(SEXO, '') NOT IN ('M', 'F')               THEN 'SEXO_INVALIDO'
        WHEN ESTADO IS NULL                                     THEN 'ESTADO_INVALIDO'
        WHEN SEMESTRE IS NULL OR SEMESTRE NOT BETWEEN 1 AND 12  THEN 'SEMESTRE_INVALIDO'
        WHEN CREDITOS IS NULL OR CREDITOS NOT BETWEEN 0 AND 30  THEN 'CREDITOS_INVALIDOS'
        WHEN PROMEDIO IS NULL OR PROMEDIO NOT BETWEEN 0 AND 20  THEN 'PROMEDIO_INVALIDO'
        WHEN MONTO_PAGO IS NULL OR MONTO_PAGO < 0               THEN 'MONTO_INVALIDO'
        WHEN EDAD IS NULL OR EDAD NOT BETWEEN 15 AND 70         THEN 'EDAD_INVALIDA'
    END AS MOTIVO_RECHAZO,
    CONTENIDO,
    _ARCHIVO,
    _NUM_FILA,
    _ID_EJECUCION,
    _CARGADO_EN
FROM CON_EDAD
