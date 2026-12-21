"""
Exercice 6 : orchestration de l'intégration NYC Taxi.

Le 15 de chaque mois : collecte (ex.1) puis nettoyage et ingestion (ex.2)
du mois publié par la TLC deux mois plus tôt, puis contrôle des volumes.
Pour rejouer des mois précis : Trigger DAG avec {"months": ["2025-01"]}.
"""
import logging
from datetime import timedelta
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pendulum
from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import Param, dag, task

from nyc_pipeline import quality, storage
from nyc_pipeline.months import resolve_months, source_url

log = logging.getLogger(__name__)

# les jobs sbt lisent les mois dans cette variable
MONTHS_ENV = {
    "MONTHS": "{{ ti.xcom_pull(task_ids='resolve_months') | join(' ') }}"
}


@dag(
    dag_id="nyc_taxi_integration",
    schedule="0 6 15 * *",
    start_date=pendulum.datetime(2025, 1, 1, tz="UTC"),
    catchup=False,
    max_active_runs=1,  # jamais deux jobs Spark en même temps
    default_args={"retries": 1, "retry_delay": timedelta(minutes=5)},
    params={"months": Param([], type="array",
                            description="Mois AAAA-MM (vide = planning)")},
    tags=["nyc-taxi", "exercice6"],
    doc_md=__doc__,
)
def nyc_taxi_integration():

    @task(task_id="resolve_months")
    def get_months(params=None, logical_date=None, dag_run=None):
        # un run manuel n'a pas toujours de logical_date
        day = (logical_date or dag_run.run_after).date()
        months = resolve_months(params.get("months"), day, lag_months=2)
        log.info("Mois à traiter : %s", months)
        return months

    @task
    def ensure_bucket():
        if storage.ensure_bucket():
            log.info("Bucket datalake créé")

    @task
    def ensure_dwh_schema():
        if storage.ensure_dwh_schema():
            log.info("Flocon créé (creation.sql + insertion.sql)")

    # vérifie toutes les 6 h, abandonne au bout de 10 jours
    @task.sensor(poke_interval=6 * 3600, timeout=10 * 24 * 3600,
                 mode="reschedule")
    def wait_for_tlc_files(months):
        missing = []
        for month in months:
            req = Request(source_url(month), method="HEAD",
                          headers={"User-Agent": "Mozilla/5.0"})
            try:
                urlopen(req, timeout=30).close()
            except HTTPError as err:
                if err.code not in (403, 404):
                    raise
                missing.append(month)
        if missing:
            log.info("Pas encore publiés : %s", missing)
        return not missing

    collect = BashOperator(
        task_id="collect_to_datalake",
        bash_command='cd "$PROJECT_DIR/spark_data_integration_exercice1" '
                     '&& sbt -batch "run $MONTHS"',
        env=MONTHS_ENV,
        append_env=True,
        retries=2,  # téléchargement depuis le site TLC
        execution_timeout=timedelta(minutes=45),
    )

    clean_and_ingest = BashOperator(
        task_id="clean_and_ingest",
        bash_command='cd "$PROJECT_DIR/spark_data_integration_exercice2" '
                     '&& sbt -batch "runMain fr.cytech.integration.Main '
                     '$MONTHS"',
        env=MONTHS_ENV,
        append_env=True,
        execution_timeout=timedelta(hours=1, minutes=30),
    )

    @task
    def quality_check(months, dag_run=None):
        errors = []
        for month in months:
            file = f"yellow_tripdata_{month}.parquet"
            counts = {
                "month": month,
                "raw_rows": storage.count_parquet_rows(f"nyc_raw/{file}"),
                "clean_rows": storage.count_parquet_rows(f"nyc_clean/{file}"),
                "fact_rows": storage.count_fact_rows(month),
            }
            problems = quality.check_month(counts)
            storage.record_run(dag_run.run_id, counts, problems)
            log.info("%s", counts)
            errors += problems
        if errors:
            raise ValueError(" | ".join(errors))

    months = get_months()
    wait_for_tlc_files(months) >> collect
    ensure_bucket() >> collect
    [collect, ensure_dwh_schema()] >> clean_and_ingest
    clean_and_ingest >> quality_check(months)


nyc_taxi_integration()
