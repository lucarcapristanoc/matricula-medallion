# ADR 005: Convención de nomenclatura

- **Estado:** aceptado
- **Fecha:** 2026-12-05

## Decisión

Todo identificador va en **snake_case en español**, sin tildes ni `ñ`, y los nombres de tabla en singular. En SQL, las palabras clave y los identificadores van en MAYÚSCULAS (Snowflake guarda así los identificadores sin comillas). En YAML y en los nombres de archivo de dbt, en minúsculas.

| Elemento | Regla | Ejemplo |
|---|---|---|
| Esquema | capa medallion | `BRONZE`, `SILVER`, `GOLD`, `CONTROL` |
| Tabla cruda | `<entidad>_raw` | `matricula_raw` |
| Stage interno | `<entidad>_stage` | `matricula_stage` |
| Staging (vista dbt) | `stg_<entidad>` | `stg_matricula` |
| Intermedio | `int_<entidad>_<estado>` | `int_matricula_validada` |
| Entidad depurada | `<entidad>` | `matricula`, `matricula_rechazada` |
| Catálogo / seed | `ref_<entidad>` | `ref_carrera` |
| Dimensión | `dim_<entidad>` | `dim_estudiante` |
| Hecho | `fct_<proceso>` | `fct_matricula` |
| Agregado | `agg_<tema>` | `agg_resumen_carrera` |
| Vista | `vw_<tema>` | `vw_resumen_ejecucion` |
| Clave natural | `id_<entidad>` o `cod_<entidad>` | `id_matricula`, `cod_estudiante` |
| Clave sustituta | `sk_<entidad>` | `sk_carrera` |
| FK en hechos | nombre de la PK referenciada (+ rol) | `sk_fecha_matricula` |
| Fecha / instante | `fecha_<evento>` / `<verbo>_en` | `fecha_matricula`, `registrado_en` |
| Booleano | `es_<condición>` | `es_fin_de_semana` |
| Métricas | `total_`, `pct_`, `monto_` | `total_matriculas`, `pct_retiro` |
| Metadatos de linaje | prefijo `_` | `_archivo`, `_num_fila`, `_id_ejecucion`, `_cargado_en` |
| Clave primaria | `pk_<tabla>` | `pk_fct_matricula` |
| Clave foránea | `fk_<tabla>_<tabla_referenciada>` | `fk_fct_matricula_dim_carrera` |
| Rol / warehouse | `rol_<función>` / `wh_<uso>` | `ROL_TRANSFORMACION`, `WH_PRUEBAS` |
| Job / schedule / sensor | snake_case descriptivo | `pipeline_matricula`, `programacion_semanal`, `sensor_archivo_nuevo` |

## Excepciones

- El encabezado del CSV conserva los nombres del sistema fuente (contrato externo): `ID_MATRICULA; COD_ESTUDIANTE; …; MONTO_PAGO`. La estandarización empieza en `stg_matricula`.
- Las métricas `promedio_notas` e `ingresos` de los agregados conservan los nombres que pide la especificación.
- `dim_fecha.anio` sustituye a "año" (sin `ñ`).
