# ADR 002: dbt para SILVER y GOLD

- **Estado:** aceptado
- **Fecha:** 2026-12-05

## Contexto

Las transformaciones deben ser versionables, probadas como código y documentadas, con PK/FK declaradas.

## Decisión

Usar `dbt-core` y `dbt-snowflake` (≥ 1.10, < 1.12) con `dbt_utils`:

- `stg_matricula` (vista) parte la línea cruda.
- `int_matricula_validada` (tabla) tipa, normaliza y asigna `MOTIVO_RECHAZO`.
- `matricula` (incremental `merge`) y `matricula_rechazada` (tabla) con contratos.
- GOLD como tablas con contratos, PK/FK y tests.
- Macro `generate_schema_name` para usar los nombres de esquema exactos (`SILVER`, `GOLD`).

Se fija `dbt-core < 1.12` porque la 1.12 depende de `dbt-core-experimental-parser`, cuya rueda se descarga en tiempo de instalación y falló en el entorno de desarrollo (error de certificado SSL). La 1.11 cumple el requisito de sintaxis `arguments:` y FK con `to:`/`to_columns:`.

## Consecuencias

- Los tests de calidad viven junto a los modelos y se ejecutan con `dbt build`.
- Los contratos obligan a castear explícitamente cada columna.
- La lógica de parseo existe dos veces (SQL y Python, `parsear_contenido`); los tests de Python fijan su comportamiento.
