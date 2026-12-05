"""Punto de entrada de Dagster: `dagster dev -m orquestacion.definitions`."""

from dagster import Definitions
from dagster_dbt import DbtCliResource

from orquestacion.assets import (
    DBT_TARGET,
    bronze_matricula,
    calidad_matricula,
    dbt_matricula,
    dbt_project,
)
from orquestacion.schedules import pipeline_matricula, programacion_semanal
from orquestacion.sensors import sensor_archivo_nuevo

defs = Definitions(
    assets=[bronze_matricula, dbt_matricula, calidad_matricula],
    jobs=[pipeline_matricula],
    schedules=[programacion_semanal],
    sensors=[sensor_archivo_nuevo],
    resources={"dbt": DbtCliResource(project_dir=dbt_project, target=DBT_TARGET)},
)
