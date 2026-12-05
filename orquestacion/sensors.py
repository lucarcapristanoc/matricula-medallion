"""Sensor opcional (apagado por defecto) que detecta un CSV nuevo en data/landing/."""

from pathlib import Path

from dagster import (
    DefaultSensorStatus,
    RunConfig,
    RunRequest,
    SensorEvaluationContext,
    SkipReason,
    sensor,
)

from orquestacion.assets import ConfigBronze
from orquestacion.schedules import pipeline_matricula

LANDING = Path(__file__).resolve().parents[1] / "data" / "landing"


@sensor(
    name="sensor_archivo_nuevo",
    job=pipeline_matricula,
    minimum_interval_seconds=60,
    default_status=DefaultSensorStatus.STOPPED,
    description="Lanza el pipeline cuando aparece un CSV nuevo y su _resumen.json está completo.",
)
def sensor_archivo_nuevo(context: SensorEvaluationContext):
    resumen = LANDING / "_resumen.json"
    if not resumen.exists():
        return SkipReason("No existe _resumen.json en data/landing/")
    solicitudes = []
    for archivo in sorted(LANDING.glob("*.csv")):
        modificado = archivo.stat().st_mtime
        # Solo dispara si _resumen.json es más reciente que el CSV (escritura terminada).
        if resumen.stat().st_mtime < modificado:
            context.log.info(f"{archivo.name} aún se está escribiendo")
            continue
        solicitudes.append(
            RunRequest(
                run_key=f"{archivo.name}:{int(modificado)}",
                run_config=RunConfig(ops={"bronze_matricula": ConfigBronze(archivo=str(archivo))}),
            )
        )
    return solicitudes or SkipReason("Sin archivos nuevos listos")
