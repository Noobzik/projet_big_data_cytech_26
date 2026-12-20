"""DAG Airflow : collecte, ingestion distribuée et contrôle des sorties."""

import logging
import os

from airflow.sdk import Param, dag, get_current_context, task
from airflow.timetables.trigger import CronTriggerTimetable

from nyc_pipeline_utils import (
    parse_collection, parse_ingestion, postgres_command, run_command,
    select_month, spark_command, verify_postgres,
)

LOG = logging.getLogger(__name__)


@dag(
    dag_id="nyc_taxi_integration",
    description="Collecte NYC TLC et ingestion Spark avec contrôle de cohérence",
    schedule=CronTriggerTimetable("0 3 15 * *", timezone="UTC", run_immediately=False),
    catchup=False,
    max_active_runs=1,
    max_active_tasks=1,
    is_paused_upon_creation=True,
    default_args={"owner": "cytech", "retries": 0},
    params={"month": Param(None, type=["null", "string"],
                           pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$",
                           description="AAAA-MM ; vide = mois automatique ou défaut .env")},
    tags=["nyc", "spark", "exo6"],
)
def nyc_integration():
    """Orchestration des jobs Scala existants, sans nouveau traitement métier."""

    @task
    def choisir_mois():
        ctx = get_current_context()
        scheduled = ctx["run_id"].startswith("scheduled__")
        when = ctx.get("logical_date") if scheduled else None
        if scheduled and when is None:
            raise ValueError("Date logique du run planifié absente.")
        month = select_month(ctx["params"]["month"], when, os.environ["NYC_DEFAULT_MONTH"])
        LOG.info("Mois à traiter : %s", month)
        return month

    @task
    def collecte_spark(month):
        output, seconds = run_command(spark_command("exo1", month))
        return {"month": month, "raw": parse_collection(output), "collection_seconds": seconds}

    @task
    def ingestion_spark(collection):
        output, seconds = run_command(spark_command("exo2", collection["month"]))
        counts = parse_ingestion(output, collection["raw"])
        return {**collection, **counts, "ingestion_seconds": seconds}

    @task
    def verifier_sorties(metrics):
        output, seconds = run_command(postgres_command(metrics["month"]))
        check = verify_postgres(output, metrics["month"], metrics["valid"])
        result = {**metrics, **check, "verification_seconds": seconds,
                  "rejection_percent": round(100 * metrics["rejected"] / metrics["raw"], 4)}
        LOG.info("Métriques finales : %s", result)
        return result

    verifier_sorties(ingestion_spark(collecte_spark(choisir_mois())))


nyc_integration()
