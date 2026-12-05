"""Job y programación semanal del pipeline."""

from dagster import AssetSelection, DefaultScheduleStatus, ScheduleDefinition, define_asset_job

pipeline_matricula = define_asset_job(
    name="pipeline_matricula",
    selection=AssetSelection.all(),
    description="BRONZE → SILVER/GOLD (dbt build) → CONTROL de calidad.",
)

programacion_semanal = ScheduleDefinition(
    name="programacion_semanal",
    job=pipeline_matricula,
    cron_schedule="0 7 * * 1",  # lunes a las 07:00
    execution_timezone="America/Lima",
    default_status=DefaultScheduleStatus.RUNNING,
)
