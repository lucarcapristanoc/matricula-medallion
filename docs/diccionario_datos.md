# Diccionario de datos

Convenciones: **PK** = clave primaria, **FK** = clave foránea. En Snowflake las PK/FK son informativas; los tests de dbt verifican la integridad.

## BRONZE

### `BRONZE.MATRICULA_RAW` (append-only)

| Columna | Tipo | Nulo | Clave | Descripción |
|---|---|---|---|---|
| `CONTENIDO` | STRING | Sí | | Línea cruda del CSV, sin modificar (NULL si la línea estaba vacía) |
| `_ARCHIVO` | STRING | No | PK (1/2) | Archivo de origen en el stage (`<id_ejecucion>/matricula.csv.gz`) |
| `_NUM_FILA` | NUMBER | No | PK (2/2) | Número de fila dentro del archivo |
| `_ID_EJECUCION` | STRING | No | | Ejecución que cargó la fila |
| `_CARGADO_EN` | TIMESTAMP_NTZ | No | | Instante de la carga |

Restricción: `PK_MATRICULA_RAW (_ARCHIVO, _NUM_FILA)`. Stage interno: `BRONZE.MATRICULA_STAGE`.

### Archivo fuente (contrato externo)

CSV separado por `;`, con encabezado, UTF-8 y saltos `\n`: `ID_MATRICULA; COD_ESTUDIANTE; DNI; NOMBRES; APELLIDOS; SEXO; FECHA_NACIMIENTO; FACULTAD; CARRERA; SEMESTRE; CICLO; CREDITOS; PROMEDIO; ESTADO; FECHA_MATRICULA; MONTO_PAGO`.

## SILVER

### `SILVER.STG_MATRICULA` (vista)

Los 16 campos del CSV como texto recortado (`TRIM(SPLIT_PART(CONTENIDO, ';', n))`), en snake_case: `ID_MATRICULA`, `COD_ESTUDIANTE`, `DNI`, `NOMBRES`, `APELLIDOS`, `SEXO`, `FECHA_NACIMIENTO`, `FACULTAD`, `CARRERA`, `SEMESTRE`, `CICLO`, `CREDITOS`, `PROMEDIO`, `ESTADO`, `FECHA_MATRICULA`, `MONTO_PAGO` (todos VARCHAR), más `NUM_CAMPOS` (NUMBER; 0 si `CONTENIDO` es NULL) y los metadatos de BRONZE.

### `SILVER.INT_MATRICULA_VALIDADA` (tabla, todas las líneas de BRONZE)

| Columna | Tipo | Descripción |
|---|---|---|
| `ID_MATRICULA` | VARCHAR | NULL si venía vacío |
| `COD_ESTUDIANTE` | VARCHAR | NULL si venía vacío |
| `DNI` | VARCHAR | Texto original |
| `NOMBRES`, `APELLIDOS` | VARCHAR | `INITCAP` sin espacios dobles |
| `SEXO` | VARCHAR | `UPPER` |
| `FECHA_NACIMIENTO`, `FECHA_MATRICULA` | DATE | `DD/MM/YYYY` o `YYYY-MM-DD` |
| `FACULTAD`, `CARRERA` | VARCHAR | `UPPER` sin espacios dobles |
| `SEMESTRE`, `CREDITOS` | NUMBER | Solo si el texto es entero |
| `CICLO` | VARCHAR | Ciclo académico |
| `PROMEDIO` | NUMBER(5,2) | Acepta coma decimal |
| `ESTADO` | VARCHAR | MATRICULADO, RETIRADO o EGRESADO; NULL si no es canónico |
| `MONTO_PAGO` | NUMBER(12,2) | No acepta separador de miles |
| `EDAD` | NUMBER | Años cumplidos a la fecha de matrícula |
| `NUM_CAMPOS` | NUMBER | Campos de la línea |
| `MOTIVO_RECHAZO` | VARCHAR | Primera regla incumplida o NULL (12 valores, ver README) |
| `CONTENIDO`, `_ARCHIVO`, `_NUM_FILA`, `_ID_EJECUCION`, `_CARGADO_EN` | | Linaje desde BRONZE |

### `SILVER.MATRICULA` (incremental, contrato)

| Columna | Tipo | Clave | Descripción |
|---|---|---|---|
| `ID_MATRICULA` | VARCHAR NOT NULL | PK `pk_matricula` | Matrícula, única tras deduplicar |
| `COD_ESTUDIANTE` | VARCHAR | | Código del estudiante |
| `DNI` | VARCHAR | | 8 dígitos |
| `NOMBRES` | VARCHAR | | Formato título |
| `APELLIDOS` | VARCHAR | | Formato título |
| `SEXO` | VARCHAR | | M o F |
| `FECHA_NACIMIENTO` | DATE | | |
| `FACULTAD` | VARCHAR | | |
| `CARRERA` | VARCHAR | | Debe existir en `REF_CARRERA` |
| `SEMESTRE` | NUMBER(38,0) | | 1 a 12 |
| `CICLO` | VARCHAR | | |
| `CREDITOS` | NUMBER(38,0) | | 0 a 30 |
| `PROMEDIO` | NUMBER(5,2) | | 0 a 20 |
| `ESTADO` | VARCHAR | | MATRICULADO, RETIRADO o EGRESADO |
| `FECHA_MATRICULA` | DATE | | |
| `MONTO_PAGO` | NUMBER(12,2) | | ≥ 0 |
| `EDAD` | NUMBER(38,0) | | 15 a 70 |
| `_ARCHIVO` | VARCHAR | | |
| `_NUM_FILA` | NUMBER(38,0) | | |
| `_ID_EJECUCION` | VARCHAR | | |
| `_CARGADO_EN` | TIMESTAMP_NTZ | | |

### `SILVER.MATRICULA_RECHAZADA` (tabla, contrato)

| Columna | Tipo | Clave |
|---|---|---|
| `CONTENIDO` | VARCHAR | |
| `MOTIVO_RECHAZO` | VARCHAR | |
| `_ARCHIVO` | VARCHAR NOT NULL | PK `pk_matricula_rechazada` (1/2) |
| `_NUM_FILA` | NUMBER(38,0) NOT NULL | PK (2/2) |
| `_ID_EJECUCION` | VARCHAR | |
| `_CARGADO_EN` | TIMESTAMP_NTZ | |

### `SILVER.REF_CARRERA` (seed)

| Columna | Tipo | Clave | Descripción |
|---|---|---|---|
| `FACULTAD` | VARCHAR | | 9 facultades |
| `CARRERA` | VARCHAR | Única | 20 carreras |

## GOLD

### `GOLD.DIM_CARRERA`

| Columna | Tipo | Clave |
|---|---|---|
| `SK_CARRERA` | VARCHAR(32) | PK `pk_dim_carrera` (MD5 de carrera) |
| `CARRERA` | VARCHAR | Clave natural |
| `FACULTAD` | VARCHAR | Desnormalizada |

### `GOLD.DIM_ESTUDIANTE` (SCD 1)

| Columna | Tipo | Clave |
|---|---|---|
| `SK_ESTUDIANTE` | VARCHAR(32) | PK `pk_dim_estudiante` (MD5 de cod_estudiante) |
| `COD_ESTUDIANTE` | VARCHAR | Clave natural |
| `DNI`, `NOMBRES`, `APELLIDOS`, `SEXO` | VARCHAR | |
| `FECHA_NACIMIENTO` | DATE | |

### `GOLD.DIM_FECHA`

| Columna | Tipo | Clave / descripción |
|---|---|---|
| `SK_FECHA` | NUMBER(8,0) | PK `pk_dim_fecha`, `YYYYMMDD` |
| `FECHA` | DATE | 2000-01-01 a 2035-12-31 |
| `ANIO` | NUMBER(4,0) | |
| `TRIMESTRE` | NUMBER(1,0) | 1 a 4 |
| `MES` | NUMBER(2,0) | |
| `NOMBRE_MES` | VARCHAR | ENERO … DICIEMBRE |
| `DIA` | NUMBER(2,0) | |
| `DIA_SEMANA` | NUMBER(1,0) | ISO: 1 = lunes |
| `NOMBRE_DIA` | VARCHAR | LUNES … DOMINGO |
| `ES_FIN_DE_SEMANA` | BOOLEAN | |

### `GOLD.FCT_MATRICULA`

| Columna | Tipo | Clave |
|---|---|---|
| `ID_MATRICULA` | VARCHAR NOT NULL | PK `pk_fct_matricula` (dimensión degenerada) |
| `SK_ESTUDIANTE` | VARCHAR(32) | FK `fk_fct_matricula_dim_estudiante` |
| `SK_CARRERA` | VARCHAR(32) | FK `fk_fct_matricula_dim_carrera` |
| `SK_FECHA_MATRICULA` | NUMBER(8,0) | FK `fk_fct_matricula_dim_fecha` |
| `CICLO` | VARCHAR | |
| `SEMESTRE` | NUMBER(38,0) | |
| `ESTADO` | VARCHAR | |
| `CREDITOS` | NUMBER(38,0) | |
| `PROMEDIO` | NUMBER(5,2) | |
| `MONTO_PAGO` | NUMBER(12,2) | |
| `EDAD` | NUMBER(38,0) | |
| `_ID_EJECUCION` | VARCHAR | |
| `_CARGADO_EN` | TIMESTAMP_NTZ | |

### Agregados

| Tabla | PK | Columnas |
|---|---|---|
| `AGG_RESUMEN_CARRERA` | `SK_CARRERA` (FK a `DIM_CARRERA`) | `FACULTAD`, `CARRERA`, `TOTAL_MATRICULAS`, `TOTAL_ACTIVOS`, `TOTAL_RETIRADOS`, `PCT_RETIRO` NUMBER(5,2) 0-100, `PROMEDIO_NOTAS` NUMBER(5,2), `INGRESOS` NUMBER(18,2) |
| `AGG_RESUMEN_SEMESTRE` | (`CICLO`, `SEMESTRE`) | mismas métricas |
| `AGG_MATRICULA_DIARIA` | `SK_FECHA` (FK a `DIM_FECHA`) | `FECHA_MATRICULA`, `TOTAL_MATRICULAS`, `INGRESOS` |

## CONTROL

### `CONTROL.EJECUCION`

| Columna | Tipo | Clave | Descripción |
|---|---|---|---|
| `ID_EJECUCION` | VARCHAR(64) | PK `PK_EJECUCION` | run_id de Dagster o id manual |
| `INICIADO_EN` | TIMESTAMP_NTZ | | |
| `FINALIZADO_EN` | TIMESTAMP_NTZ | | |
| `ESTADO` | VARCHAR(10) | | INICIADO, EXITOSO, FALLIDO (FALLIDO no se sobrescribe) |

### `CONTROL.PIPELINE_LOG`

| Columna | Tipo | Clave | Descripción |
|---|---|---|---|
| `ID_LOG` | NUMBER IDENTITY | PK `PK_PIPELINE_LOG` | |
| `ID_EJECUCION` | VARCHAR(64) | FK `FK_PIPELINE_LOG_EJECUCION` | |
| `CAPA` | VARCHAR(20) | | BRONZE, SILVER_GOLD, CONTROL |
| `PROCESO` | VARCHAR(50) | | bronze_matricula, copy_into, dbt_build, calidad_matricula |
| `ESTADO` | VARCHAR(10) | | INICIADO, EXITOSO, FALLIDO |
| `FILAS` | NUMBER | | |
| `DURACION_SEG` | NUMBER(12,3) | | |
| `REGISTRADO_EN` | TIMESTAMP_NTZ | | |
| `MENSAJE` | VARCHAR(4000) | | Error o detalle |

### `CONTROL.CALIDAD`

| Columna | Tipo | Clave | Descripción |
|---|---|---|---|
| `ID_CALIDAD` | NUMBER IDENTITY | PK `PK_CALIDAD` | |
| `ID_EJECUCION` | VARCHAR(64) | FK `FK_CALIDAD_EJECUCION` | |
| `MODELO` | VARCHAR(200) | | Modelo, seed o fuente probada |
| `REGLA` | VARCHAR(500) | | `nombre_test(columna)` |
| `RESULTADO` | VARCHAR(4) | | PASS, FAIL, WARN |
| `FILAS_FALLIDAS` | NUMBER | | |
| `REGISTRADO_EN` | TIMESTAMP_NTZ | | |

### `CONTROL.RECHAZO`

| Columna | Tipo | Clave | Descripción |
|---|---|---|---|
| `ID_RECHAZO` | NUMBER IDENTITY | PK `PK_RECHAZO` | |
| `ID_EJECUCION` | VARCHAR(64) | FK `FK_RECHAZO_EJECUCION` | |
| `MOTIVO` | VARCHAR(30) | | Uno de los 12 motivos |
| `FILAS` | NUMBER | | Filas rechazadas de la última carga |
| `REGISTRADO_EN` | TIMESTAMP_NTZ | | |

### `CONTROL.VW_RESUMEN_EJECUCION` (vista)

`ID_EJECUCION`, `INICIADO_EN`, `FINALIZADO_EN`, `DURACION_SEG`, `ESTADO`, `ULTIMA_CAPA`, `ULTIMO_PROCESO`, `ULTIMAS_FILAS`, `ULTIMO_MENSAJE`.
