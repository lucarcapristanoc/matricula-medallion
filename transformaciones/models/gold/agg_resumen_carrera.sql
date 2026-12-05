-- RESUMEN POR CARRERA, CALCULADO SOBRE EL HECHO UNIDO A SU DIMENSIÓN.
SELECT
    CAST(C.SK_CARRERA AS VARCHAR(32))                                        AS SK_CARRERA,
    CAST(C.FACULTAD AS VARCHAR)                                              AS FACULTAD,
    CAST(C.CARRERA AS VARCHAR)                                               AS CARRERA,
    CAST(COUNT(*) AS NUMBER(38, 0))                                          AS TOTAL_MATRICULAS,
    CAST(COUNT_IF(F.ESTADO = 'MATRICULADO') AS NUMBER(38, 0))                AS TOTAL_ACTIVOS,
    CAST(COUNT_IF(F.ESTADO = 'RETIRADO') AS NUMBER(38, 0))                   AS TOTAL_RETIRADOS,
    CAST(ROUND(100 * COUNT_IF(F.ESTADO = 'RETIRADO') / NULLIF(COUNT(*), 0), 2)
         AS NUMBER(5, 2))                                                    AS PCT_RETIRO,
    CAST(ROUND(AVG(F.PROMEDIO), 2) AS NUMBER(5, 2))                          AS PROMEDIO_NOTAS,
    CAST(SUM(F.MONTO_PAGO) AS NUMBER(18, 2))                                 AS INGRESOS
FROM {{ ref('fct_matricula') }} AS F
INNER JOIN {{ ref('dim_carrera') }} AS C
    ON C.SK_CARRERA = F.SK_CARRERA
GROUP BY C.SK_CARRERA, C.FACULTAD, C.CARRERA
