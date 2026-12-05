# ADR 003: Sin S3 en las fases 1 a 3

- **Estado:** aceptado
- **Fecha:** 2026-12-05

## Contexto

La cuenta es de prueba y no se dispone de almacenamiento externo. El generador produce el archivo localmente.

## Decisión

Ingerir con `PUT` desde el archivo local hacia el stage interno `BRONZE.MATRICULA_STAGE`, en una subcarpeta por `id_ejecucion`, seguido de `COPY INTO` con `FIELD_DELIMITER = NONE` (una línea = una fila) y `ON_ERROR = 'CONTINUE'`. No se usa AWS, S3, Snowpipe ni Snowpark.

## Consecuencias

- La ingesta depende de la máquina donde corre el pipeline (archivo local).
- `PUT` comprime y sube en paralelo (`PARALLEL=8`), suficiente para ~1 M de líneas.
- La migración a stage externo y Snowpipe se documenta en el ADR 007.
