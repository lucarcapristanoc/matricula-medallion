# Arquitectura

## Flujo completo

```mermaid
flowchart LR
    subgraph Local
        G[generador/generar_matricula.py] -->|CSV ; + _resumen.json| L[(data/landing)]
    end
    subgraph Dagster["Dagster: pipeline_matricula (lunes 07:00 America/Lima)"]
        A1[bronze_matricula] --> A2[dbt_matricula<br/>dbt build] --> A3[calidad_matricula]
    end
    L -->|PUT| S[[BRONZE.MATRICULA_STAGE]]
    S -->|COPY INTO| B[(BRONZE.MATRICULA_RAW)]
    A1 -.ejecuta.-> S
    B --> STG[SILVER.STG_MATRICULA<br/>vista]
    STG --> INT[SILVER.INT_MATRICULA_VALIDADA]
    INT --> M[(SILVER.MATRICULA<br/>incremental)]
    INT --> R[(SILVER.MATRICULA_RECHAZADA)]
    SEED[SILVER.REF_CARRERA<br/>seed] --> DC
    M --> DE[GOLD.DIM_ESTUDIANTE]
    M --> F[GOLD.FCT_MATRICULA]
    DC[GOLD.DIM_CARRERA] --> F
    DF[GOLD.DIM_FECHA] --> F
    DE --> F
    F --> AG[GOLD.AGG_*]
    A2 -.ejecuta.-> STG
    A3 -->|run_results.json| C[(CONTROL.CALIDAD)]
    A3 --> CR[(CONTROL.RECHAZO)]
    A1 & A2 & A3 --> LOG[(CONTROL.PIPELINE_LOG<br/>CONTROL.EJECUCION)]
    C & CR & LOG --> UI[Streamlit<br/>monitoreo/app_streamlit.py]
```

Los entornos se separan por base: `MATRICULA_DEV` (target `dev`) y `MATRICULA_PROD` (target `prod`), cada una con los esquemas `BRONZE`, `SILVER`, `GOLD` y `CONTROL`.

## Modelo estrella (GOLD)

```mermaid
erDiagram
    DIM_ESTUDIANTE ||--o{ FCT_MATRICULA : "sk_estudiante"
    DIM_CARRERA ||--o{ FCT_MATRICULA : "sk_carrera"
    DIM_FECHA ||--o{ FCT_MATRICULA : "sk_fecha_matricula"
    DIM_CARRERA ||--|| AGG_RESUMEN_CARRERA : "sk_carrera"
    DIM_FECHA ||--o| AGG_MATRICULA_DIARIA : "sk_fecha"

    DIM_ESTUDIANTE {
        varchar sk_estudiante PK
        varchar cod_estudiante
        varchar dni
        varchar nombres
        varchar apellidos
        varchar sexo
        date fecha_nacimiento
    }
    DIM_CARRERA {
        varchar sk_carrera PK
        varchar carrera
        varchar facultad
    }
    DIM_FECHA {
        number sk_fecha PK
        date fecha
        number anio
        number trimestre
        number mes
        varchar nombre_mes
        number dia
        number dia_semana
        varchar nombre_dia
        boolean es_fin_de_semana
    }
    FCT_MATRICULA {
        varchar id_matricula PK
        varchar sk_estudiante FK
        varchar sk_carrera FK
        number sk_fecha_matricula FK
        varchar ciclo
        number semestre
        varchar estado
        number creditos
        number promedio
        number monto_pago
        number edad
        varchar _id_ejecucion
        timestamp_ntz _cargado_en
    }
    AGG_RESUMEN_CARRERA {
        varchar sk_carrera PK
        varchar facultad
        varchar carrera
        number total_matriculas
        number total_activos
        number total_retirados
        number pct_retiro
        number promedio_notas
        number ingresos
    }
    AGG_RESUMEN_SEMESTRE {
        varchar ciclo PK
        number semestre PK
        number total_matriculas
        number total_activos
        number total_retirados
        number pct_retiro
        number promedio_notas
        number ingresos
    }
    AGG_MATRICULA_DIARIA {
        number sk_fecha PK
        date fecha_matricula
        number total_matriculas
        number ingresos
    }
```

## Modelo CONTROL

```mermaid
erDiagram
    EJECUCION ||--o{ PIPELINE_LOG : "id_ejecucion"
    EJECUCION ||--o{ CALIDAD : "id_ejecucion"
    EJECUCION ||--o{ RECHAZO : "id_ejecucion"

    EJECUCION {
        varchar ID_EJECUCION PK
        timestamp_ntz INICIADO_EN
        timestamp_ntz FINALIZADO_EN
        varchar ESTADO
    }
    PIPELINE_LOG {
        number ID_LOG PK
        varchar ID_EJECUCION FK
        varchar CAPA
        varchar PROCESO
        varchar ESTADO
        number FILAS
        number DURACION_SEG
        timestamp_ntz REGISTRADO_EN
        varchar MENSAJE
    }
    CALIDAD {
        number ID_CALIDAD PK
        varchar ID_EJECUCION FK
        varchar MODELO
        varchar REGLA
        varchar RESULTADO
        number FILAS_FALLIDAS
        timestamp_ntz REGISTRADO_EN
    }
    RECHAZO {
        number ID_RECHAZO PK
        varchar ID_EJECUCION FK
        varchar MOTIVO
        number FILAS
        timestamp_ntz REGISTRADO_EN
    }
```

La vista `CONTROL.VW_RESUMEN_EJECUCION` une `EJECUCION` con el último registro de `PIPELINE_LOG` de cada ejecución.

## Identificador de ejecución

`context.run_id` de Dagster (UUID) se usa como `_ID_EJECUCION` en BRONZE, como subcarpeta del stage y como `ID_EJECUCION` en CONTROL. Las cargas manuales usan `manual_<AAAAMMDD_HHMMSS>`.
