# ADR 001: Arquitectura medallion

- **Estado:** aceptado
- **Fecha:** 2026-12-05

## Contexto

La matrícula sintética llega con basura intencional (formatos inconsistentes, valores fuera de rango, líneas truncadas, duplicados y líneas vacías). Hay que conservar el dato original para auditar y reprocesar, y a la vez entregar datos confiables para reportes.

## Decisión

Usar tres capas más una de control, cada una como esquema dentro de la base del entorno:

| Capa | Contenido | Regla |
|---|---|---|
| `BRONZE` | Línea cruda (`CONTENIDO`) más metadatos de linaje | Append-only, sin transformar |
| `SILVER` | Datos tipados, normalizados, validados y deduplicados; cuarentena de rechazos | Construida por dbt |
| `GOLD` | Esquema estrella y agregados | Construida por dbt |
| `CONTROL` | Ejecuciones, bitácora, calidad y rechazos | Escrita por Python y Dagster |

## Consecuencias

- Reprocesar no requiere volver a ingerir: se filtra BRONZE por `_ID_EJECUCION`.
- BRONZE crece con cada carga (sin `TRUNCATE` en PROD), lo que implica costo de almacenamiento.
- Cada capa se puede probar por separado.
