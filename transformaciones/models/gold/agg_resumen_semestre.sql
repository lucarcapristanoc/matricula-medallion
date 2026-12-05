-- RESUMEN POR CICLO Y SEMESTRE, CALCULADO SOBRE EL HECHO.
SELECT
    CAST(F.CICLO AS VARCHAR)                                                 AS CICLO,
    CAST(F.SEMESTRE AS NUMBER(38, 0))                                        AS SEMESTRE,
    CAST(COUNT(*) AS NUMBER(38, 0))                                          AS TOTAL_MATRICULAS,
    CAST(COUNT_IF(F.ESTADO = 'MATRICULADO') AS NUMBER(38, 0))                AS TOTAL_ACTIVOS,
    CAST(COUNT_IF(F.ESTADO = 'RETIRADO') AS NUMBER(38, 0))                   AS TOTAL_RETIRADOS,
    CAST(ROUND(100 * COUNT_IF(F.ESTADO = 'RETIRADO') / NULLIF(COUNT(*), 0), 2)
         AS NUMBER(5, 2))                                                    AS PCT_RETIRO,
    CAST(ROUND(AVG(F.PROMEDIO), 2) AS NUMBER(5, 2))                          AS PROMEDIO_NOTAS,
    CAST(SUM(F.MONTO_PAGO) AS NUMBER(18, 2))                                 AS INGRESOS
FROM {{ ref('fct_matricula') }} AS F
GROUP BY F.CICLO, F.SEMESTRE
