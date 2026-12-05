# ADR 006: Modelo estrella en GOLD

- **Estado:** aceptado
- **Fecha:** 2026-12-05

## Decisión

Un hecho y tres dimensiones:

- `fct_matricula`: grano = una matrícula válida. `id_matricula` es dimensión degenerada y PK. FK: `sk_estudiante`, `sk_carrera` y `sk_fecha_matricula` (rol "fecha de matrícula" sobre `dim_fecha`).
- `dim_carrera`: se construye desde el seed `ref_carrera`, con `facultad` desnormalizada (estrella, no copo de nieve).
- `dim_estudiante`: SCD tipo 1; conserva los atributos de la matrícula válida más reciente de cada estudiante.
- `dim_fecha`: `dbt_utils.date_spine` de 2000-01-01 a 2035-12-31; `sk_fecha` con formato `YYYYMMDD` (NUMBER(8,0)).

Las claves sustitutas de texto se calculan con `dbt_utils.generate_surrogate_key` (MD5) y se castean a `VARCHAR(32)`. Al ser deterministas, el hecho calcula sus FK sin unirse a las dimensiones.

Agregados (`agg_resumen_carrera`, `agg_resumen_semestre`, `agg_matricula_diaria`) se calculan sobre el hecho unido a sus dimensiones.

## Restricciones

PK y FK se declaran en contratos dbt con nombre (`pk_<tabla>`, `fk_<tabla>_<tabla_referenciada>`) y `warn_unenforced: false`. Snowflake no las fuerza: la integridad real la garantizan los tests `unique`, `not_null` y `relationships`.

## Consecuencias

- Con un solo hecho no hay galaxia. Si se agregan hechos de pagos o notas que compartan dimensiones, el modelo pasa a ser constelación.
- La FK declarada en `fct_matricula` hace que dbt construya las dimensiones antes que el hecho.
