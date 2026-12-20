"""Tests de l'Ex 6 (le DAG, son paramètre, son bilan et l'image Docker).

Dans le conteneur, depuis la racine du dépôt

    docker compose exec airflow pytest /opt/airflow/tests
"""
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
from airflow.dag_processing.dagbag import DagBag
from airflow.sdk.exceptions import ParamValidationError

DAGS = Path(__file__).resolve().parent.parent / "dags"
sys.path.insert(0, str(DAGS))

import nyc_taxi_integration as module  # noqa: E402

JOBS = Path("/opt/jobs")


@pytest.fixture(scope="module")
def dag():
    """Le DAG, chargé comme le fait Airflow."""
    bag = DagBag(dag_folder=str(DAGS))
    assert bag.import_errors == {}
    return bag.get_dag("nyc_taxi_integration")


def test_tasks_run_in_order(dag):
    assert set(dag.task_ids) == {"ex1_collecte", "ex2_ingestion", "bilan"}
    assert dag.get_task("ex1_collecte").downstream_task_ids == {
        "ex2_ingestion"}
    assert dag.get_task("ex2_ingestion").downstream_task_ids == {"bilan"}
    assert dag.get_task("bilan").downstream_task_ids == set()


def test_schedule(dag):
    assert dag.catchup is False
    assert dag.max_active_runs == 1
    assert dag.is_paused_upon_creation is True


@pytest.mark.parametrize("task_id, job", [("ex1_collecte", "exo1"),
                                          ("ex2_ingestion", "exo2")])
def test_each_task_runs_its_job(dag, task_id, job):
    task = dag.get_task(task_id)
    assert f'"/opt/jobs/{job}/*:/opt/jobs/common/*"' in task.bash_command
    assert "fr.cytech.integration.Main $MOIS" in task.bash_command
    assert task.env == {"MOIS": "{{ params.mois }}"}
    assert task.append_env is True


def test_ingestion_returns_its_start_time(dag):
    command = dag.get_task("ex2_ingestion").bash_command
    assert command.startswith("debut=$(date -u +%Y-%m-%dT%H:%M:%SZ) && java ")
    assert command.endswith('Main $MOIS && echo "$debut"')


@pytest.mark.parametrize("value", ["", "2026-10", "2025-11:2026-10"])
def test_month_param_accepts_months(dag, value):
    assert dag.params.get_param("mois").resolve(value=value) == value


@pytest.mark.parametrize("value", ["2026-13", "2026-1", "26-10",
                                   "2026-10;rm -rf /", "$(id)",
                                   "2026-10 2026-11", "2026-10:"])
def test_month_param_rejects_anything_else(dag, value):
    with pytest.raises(ParamValidationError):
        dag.params.get_param("mois").resolve(value=value)


class FakeHook:
    """Remplace PostgresHook et garde les paramètres de la requête."""

    parameters = None

    def __init__(self, connection):
        assert connection.conn_id == "nyc_dw"

    def get_records(self, sql, parameters):
        FakeHook.parameters = parameters
        return [("2026-10", 1000, 980, 20, 980, 51)]


class FakeTaskInstance:
    """Remplace la tâche bilan et renvoie le XCom de ex2_ingestion."""

    def __init__(self, pushed):
        self.pushed = pushed

    def xcom_pull(self, task_ids):
        assert task_ids == "ex2_ingestion"
        return self.pushed


class FakeDagRun:
    """Remplace l'exécution, réduite à sa date de début."""

    start_date = datetime(2026, 12, 15, 9, 30, tzinfo=timezone.utc)


def run_bilan(monkeypatch, pushed):
    for name in ("POSTGRES_HOST", "POSTGRES_DB", "POSTGRES_USER",
                 "POSTGRES_PASSWORD"):
        monkeypatch.setenv(name, "x")
    monkeypatch.setenv("POSTGRES_PORT", "5432")
    monkeypatch.setattr(module, "PostgresHook", FakeHook)
    callable_ = module.dag.get_task("bilan").python_callable
    loads = callable_(ti=FakeTaskInstance(pushed), dag_run=FakeDagRun())
    assert [load["mois"] for load in loads] == ["2026-10"]
    return FakeHook.parameters


def test_bilan_reads_loads_since_ingestion_start(monkeypatch):
    parameters = run_bilan(monkeypatch, "2026-12-14T21:00:00Z")
    assert parameters == (datetime(2026, 12, 14, 21, 0, tzinfo=timezone.utc),)


@pytest.mark.parametrize("pushed", [None, "INFO SparkContext: stopped"])
def test_bilan_falls_back_on_run_start(monkeypatch, pushed):
    assert run_bilan(monkeypatch, pushed) == (FakeDagRun.start_date,)


def test_summarize_reports_each_month():
    loads = module.summarize([("2026-10", 1000, 980, 20, 980, 51)])
    assert loads == [{"mois": "2026-10", "lues": 1000, "valides": 980,
                      "rejetees": 20, "chargees": 980, "secondes": 51,
                      "taux_rejet": 2.0}]


def test_summarize_fails_without_any_load():
    with pytest.raises(RuntimeError, match="aucun chargement"):
        module.summarize([])


def test_summarize_fails_on_incomplete_load():
    with pytest.raises(RuntimeError, match="979 lignes chargées pour 980"):
        module.summarize([("2026-10", 1000, 980, 20, 979, 51)])


def test_image_contains_both_jobs():
    for job, name in [("exo1", "ex01_data_retrieval"),
                      ("exo2", "exo2_data_ingestion")]:
        jars = [path.name for path in (JOBS / job).glob(f"{name}_*.jar")]
        assert len(jars) == 1
    assert list((JOBS / "common").glob("spark-sql_2.13-4.2.0.jar"))
    assert list((JOBS / "exo2").glob("postgresql-*.jar"))


def test_image_runs_java_17():
    version = subprocess.run(["java", "-version"], capture_output=True,
                             text=True, check=True).stderr
    assert 'version "17.' in version
