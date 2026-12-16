"""Structure du DAG (lancé dans le conteneur Airflow, voir README)."""
from pathlib import Path

import pytest

pytest.importorskip("airflow")

DAGS_DIR = Path(__file__).resolve().parents[1] / "dags"
DAG_ID = "nyc_taxi_integration"


@pytest.fixture(scope="module")
def dag():
    from airflow.models import DagBag

    bag = DagBag(dag_folder=str(DAGS_DIR))
    assert bag.import_errors == {}
    return bag.dags[DAG_ID]


def test_dag_is_loaded(dag):
    assert dag is not None
    assert dag.max_active_runs == 1
    assert not dag.catchup


def test_tasks(dag):
    assert set(dag.task_ids) == {
        "resolve_months", "ensure_bucket", "ensure_dwh_schema",
        "wait_for_tlc_files", "collect_to_datalake", "clean_and_ingest",
        "quality_check"}


def test_order_collect_then_ingest(dag):
    collect = dag.get_task("collect_to_datalake")
    ingest = dag.get_task("clean_and_ingest")
    assert "clean_and_ingest" in collect.downstream_task_ids
    assert {"collect_to_datalake", "ensure_dwh_schema"} <= \
        ingest.upstream_task_ids
    assert "quality_check" in ingest.downstream_task_ids


def test_collect_waits_for_source_and_bucket(dag):
    upstream = dag.get_task("collect_to_datalake").upstream_task_ids
    assert {"wait_for_tlc_files", "ensure_bucket"} <= upstream


def test_spark_jobs_use_project_commands(dag):
    collect = dag.get_task("collect_to_datalake").bash_command
    ingest = dag.get_task("clean_and_ingest").bash_command
    assert "spark_data_integration_exercice1" in collect
    assert 'run $MONTHS' in collect
    assert "spark_data_integration_exercice2" in ingest
    assert "runMain fr.cytech.integration.Main $MONTHS" in ingest
