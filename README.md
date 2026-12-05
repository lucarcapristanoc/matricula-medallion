# matricula-medallion

Pipeline automático de matrícula universitaria sintética (1.000.000 de registros con basura intencional) sobre Snowflake, con arquitectura medallion:

```
generador → PUT + COPY INTO → BRONZE → dbt (SILVER: limpieza, validación, deduplicación)
          → dbt (GOLD: esquema estrella y agregados) → CONTROL (bitácora, calidad, rechazos)
          → Dagster (programación semanal) → Streamlit (monitoreo)
```

Los diagramas están en [docs/arquitectura.md](docs/arquitectura.md), las columnas en [docs/diccionario_datos.md](docs/diccionario_datos.md) y las decisiones en [docs/adr/](docs/adr/).

## Requisitos

- Python 3.11 y [uv](https://docs.astral.sh/uv/) (`uv` instala Python 3.11 si falta).
- Una cuenta de Snowflake y un usuario de servicio con autenticación key-pair.
- `openssl` para generar las llaves (incluido en Git for Windows).
- Opcional: Terraform ≥ 1.5 y `make`.

### `make` en Windows

`make` no viene con Windows. Opciones:

- `winget install ezwinports.make` o `choco install make`, y luego usar `make` desde Git Bash.
- Usar el devcontainer (`.devcontainer/`), que ya trae todo.
- Ejecutar directamente los comandos de la tabla de abajo.

| Objetivo | Comando equivalente |
|---|---|
| `make setup` | `uv sync --python 3.11` y `uv run pre-commit install` |
| `make generar` | `uv run python -m generador.generar_matricula --filas 1000000` |
| `make test` | `uv run ruff check .` y `uv run pytest` |
| `make ddl` | `uv run python -m ingesta.cargar_bronze --ddl sql/ddl_control.sql` |
| `make dbt-build` | `uv run dbt deps …` y `uv run dbt build --project-dir transformaciones --profiles-dir transformaciones --target dev` |
| `make run` | `dbt deps`, `dbt parse` y `uv run dagster job execute -m orquestacion.definitions -j pipeline_matricula` |
| `make dashboard` | `uv run streamlit run monitoreo/app_streamlit.py` |
| `make docs` | `uv run dbt docs generate --project-dir transformaciones --profiles-dir transformaciones` |

El `Makefile` carga `.env` y exporta sus variables, porque dbt no lee `.env`. Sin `make`, cargue las variables en la terminal antes de ejecutar dbt (en Git Bash: `set -a; source .env; set +a`).

Ejecute siempre las herramientas con `uv run`. Si llama a `.venv/Scripts/python` directamente, `dbt` no queda en el PATH y `DbtCliResource` falla al validarse.

## 1. Llaves key-pair

```bash
# Llave privada sin cifrar (para cifrarla, quite -nocrypt y use SNOWFLAKE_PRIVATE_KEY_PASSPHRASE)
openssl genrsa 2048 | openssl pkcs8 -topk8 -inform PEM -out rsa_key.p8 -nocrypt
# Llave pública
openssl rsa -in rsa_key.p8 -pubout -out rsa_key.pub
```

Guarde `rsa_key.p8` fuera del repositorio. En Snowflake, con un rol administrador, registre el contenido de `rsa_key.pub` sin las líneas `BEGIN`/`END`:

```sql
CREATE USER IF NOT EXISTS USR_PIPELINE_MATRICULA DEFAULT_ROLE = ROL_TRANSFORMACION TYPE = SERVICE;
ALTER USER USR_PIPELINE_MATRICULA SET RSA_PUBLIC_KEY = 'MIIBIjANBgkqh...';
DESC USER USR_PIPELINE_MATRICULA;  -- verifique RSA_PUBLIC_KEY_FP
```

## 2. Variables de entorno

```bash
cp .env.example .env   # y complete los valores
```

| Variable | Default | Uso |
|---|---|---|
| `SNOWFLAKE_ACCOUNT` | — | Identificador de cuenta (`ORG-CUENTA`) |
| `SNOWFLAKE_USER` | — | Usuario de servicio |
| `SNOWFLAKE_PRIVATE_KEY_PATH` | — | Ruta a la llave `.p8` |
| `SNOWFLAKE_PRIVATE_KEY_PASSPHRASE` | vacío | Solo si la llave está cifrada |
| `SNOWFLAKE_ROLE` | `ROL_TRANSFORMACION` | Rol |
| `SNOWFLAKE_WAREHOUSE` | `WH_PRUEBAS` | Warehouse |
| `DBT_TARGET` | `dev` | `dev` → `MATRICULA_DEV`, `prod` → `MATRICULA_PROD` |
| `SNOWFLAKE_DATABASE` | — | Opcional: sobrescribe la base del target en Python |
| `FILAS` | `1000000` | Filas que genera Dagster si el CSV no existe |

## 3. Infraestructura

### Opción A: Terraform (recomendada)

```bash
cd infra/snowflake
cat > terraform.tfvars <<'EOF'      # ignorado por Git
organizacion       = "MIORG"
cuenta             = "MICUENTA"
usuario_terraform  = "USR_TERRAFORM"
ruta_llave_privada = "C:/llaves/terraform_rsa_key.p8"
usuario_pipeline   = "USR_PIPELINE_MATRICULA"
EOF
terraform init
terraform validate
terraform plan        # revise el plan con cuidado
# terraform apply     # solo después de revisar el plan
```

Crea `MATRICULA_DEV` y `MATRICULA_PROD` con sus 4 esquemas, el warehouse `WH_PRUEBAS` (XSMALL, `AUTO_SUSPEND = 60`), el rol `ROL_TRANSFORMACION` (asignado a SYSADMIN y al usuario del pipeline) y sus grants. Después ejecute `make ddl` para crear el stage y las tablas.

### Opción B: solo DDL

```bash
make ddl
```

Crea el warehouse (si el rol tiene privilegio) y la base del target si faltan, y ejecuta [sql/ddl_control.sql](sql/ddl_control.sql): esquemas, stage, `BRONZE.MATRICULA_RAW`, tablas de CONTROL y `VW_RESUMEN_EJECUCION`.

## 4. Ejecución paso a paso

```bash
make setup                         # dependencias y hooks
make test                          # ruff + pytest (sin Snowflake)
make generar FILAS=10000           # CSV y _resumen.json en data/landing/
make ddl                           # estructura en MATRICULA_DEV
uv run python -m ingesta.cargar_bronze --archivo data/landing/matricula.csv
make dbt-build                     # SILVER + GOLD + tests
make run                           # pipeline completo con Dagster
make dashboard                     # http://localhost:8501
```

Interfaz de Dagster (grafo `bronze_matricula → dbt → calidad_matricula`, schedule `programacion_semanal` los lunes a las 07:00 America/Lima y sensor `sensor_archivo_nuevo`, apagado):

```bash
uv run dagster dev -m orquestacion.definitions     # http://localhost:3000
```

## 5. Dónde ver los resultados

- Snowflake: `MATRICULA_DEV.SILVER.MATRICULA`, `…SILVER.MATRICULA_RECHAZADA`, `…GOLD.*` y `…CONTROL.*`.
- Dagster: historial de runs y metadatos de cada asset.
- Streamlit: última ejecución, filas por capa, comparación con `_resumen.json`, rechazos por motivo, tests por modelo, tendencia y errores.
- dbt: `make docs` y luego `uv run dbt docs serve --project-dir transformaciones --profiles-dir transformaciones`.

## 6. Reglas de calidad

`MOTIVO_RECHAZO` reporta la primera regla incumplida, en este orden: `ESTRUCTURA_INVALIDA`, `ID_NULO`, `DNI_INVALIDO`, `FECHA_NAC_INVALIDA`, `FECHA_MAT_INVALIDA`, `SEXO_INVALIDO`, `ESTADO_INVALIDO`, `SEMESTRE_INVALIDO`, `CREDITOS_INVALIDOS`, `PROMEDIO_INVALIDO`, `MONTO_INVALIDO` y `EDAD_INVALIDA`. Los duplicados por ID conservan la carga más reciente.

## 7. Validación de los criterios de aceptación

```sql
USE DATABASE MATRICULA_DEV;

-- BRONZE recibe las filas de _resumen.json (lineas_totales o lineas_no_vacias)
SELECT _ID_EJECUCION, COUNT(*) AS FILAS FROM BRONZE.MATRICULA_RAW
GROUP BY 1 ORDER BY MAX(_CARGADO_EN) DESC;

-- Tasa de rechazo entre 3 % y 8 % (esperada ~5,3 %)
SELECT COUNT_IF(MOTIVO_RECHAZO IS NOT NULL) / COUNT(*) * 100 AS PCT_RECHAZO
FROM SILVER.INT_MATRICULA_VALIDADA;

-- Rechazos por motivo
SELECT MOTIVO_RECHAZO, COUNT(*) FROM SILVER.MATRICULA_RECHAZADA GROUP BY 1 ORDER BY 2 DESC;

-- Ninguna fila rechazada en SILVER.MATRICULA (debe devolver 0)
SELECT COUNT(*) FROM SILVER.MATRICULA M
JOIN SILVER.INT_MATRICULA_VALIDADA I
  ON I._ARCHIVO = M._ARCHIVO AND I._NUM_FILA = M._NUM_FILA
WHERE I.MOTIVO_RECHAZO IS NOT NULL;

-- Sin IDs duplicados en SILVER.MATRICULA (debe devolver 0 filas)
SELECT ID_MATRICULA, COUNT(*) FROM SILVER.MATRICULA GROUP BY 1 HAVING COUNT(*) > 1;

-- FK de GOLD (deben devolver 0)
SELECT COUNT(*) FROM GOLD.FCT_MATRICULA F LEFT JOIN GOLD.DIM_CARRERA D USING (SK_CARRERA) WHERE D.SK_CARRERA IS NULL;
SELECT COUNT(*) FROM GOLD.FCT_MATRICULA F LEFT JOIN GOLD.DIM_ESTUDIANTE D USING (SK_ESTUDIANTE) WHERE D.SK_ESTUDIANTE IS NULL;
SELECT COUNT(*) FROM GOLD.FCT_MATRICULA F LEFT JOIN GOLD.DIM_FECHA D ON D.SK_FECHA = F.SK_FECHA_MATRICULA WHERE D.SK_FECHA IS NULL;

-- Ejecuciones y calidad
SELECT * FROM CONTROL.VW_RESUMEN_EJECUCION ORDER BY INICIADO_EN DESC;
SELECT RESULTADO, COUNT(*) FROM CONTROL.CALIDAD GROUP BY 1;
```

## 8. Reprocesamiento

BRONZE es append-only y en PROD está prohibido `TRUNCATE`. Para reprocesar se filtra por `_ID_EJECUCION`; `SILVER.MATRICULA` se puede reconstruir con `dbt build --select matricula+ --full-refresh`.

## 9. CI/CD

- `ci.yml` (pull request a `main`): ruff, pytest, `dbt deps` y `dbt parse`, con credenciales ficticias.
- `cd.yml` (push a `main`): `dbt build --target prod` en el environment `prod`.

Antes del primer push, cree el environment `prod` en GitHub (Settings → Environments) con estos secretos:

| Secreto | Valor |
|---|---|
| `SNOWFLAKE_ACCOUNT` | Identificador de cuenta |
| `SNOWFLAKE_USER` | Usuario de servicio |
| `SNOWFLAKE_PRIVATE_KEY` | Contenido completo de `rsa_key.p8` (con `BEGIN`/`END`) |

## 10. Estructura

```
.github/workflows/   ci.yml, cd.yml
docs/                arquitectura, diccionario de datos y ADR
generador/           generar_matricula.py
ingesta/             cargar_bronze.py (PUT + COPY, conexión, bitácora, parseo, DDL)
sql/                 ddl_control.sql
transformaciones/    proyecto dbt (staging, silver, gold, seeds, macros, tests)
orquestacion/        Dagster (assets, job, schedule, sensor)
monitoreo/           app_streamlit.py
infra/snowflake/     Terraform
tests/               pytest
```
