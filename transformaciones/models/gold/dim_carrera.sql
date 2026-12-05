-- DIMENSIÓN CARRERA: FACULTAD DESNORMALIZADA (ESTRELLA, NO COPO DE NIEVE).
SELECT
    CAST({{ dbt_utils.generate_surrogate_key(['CARRERA']) }} AS VARCHAR(32)) AS SK_CARRERA,
    CAST(CARRERA  AS VARCHAR)                                                AS CARRERA,
    CAST(FACULTAD AS VARCHAR)                                                AS FACULTAD
FROM {{ ref('ref_carrera') }}
