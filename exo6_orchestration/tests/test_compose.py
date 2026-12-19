"""The airflow service of Docker Compose and the services it leaves alone."""

import yaml

from conftest import REPOSITORY

COMPOSE = REPOSITORY / "docker-compose.yml"
EXISTING = {"rustfs", "postgres", "spark-master", "spark-worker-1",
            "spark-worker-2"}


def load():
    """Return the Compose file as parsed YAML, with its merge keys."""
    return yaml.safe_load(COMPOSE.read_text())


def test_existing_services_stay_outside_the_profile():
    services = load()["services"]
    assert set(services) == EXISTING | {"airflow"}
    for name in EXISTING:
        assert "profiles" not in services[name]
    assert services["airflow"]["profiles"] == ["orchestration"]


def test_airflow_joins_the_cluster_network():
    airflow = load()["services"]["airflow"]
    assert airflow["build"] == "./exo6_orchestration"
    assert airflow["hostname"] == "airflow"
    assert airflow["networks"] == ["spark-net"]
    assert set(airflow["depends_on"]) == EXISTING - {"spark-master"}
    assert airflow["ports"] == ["127.0.0.1:8085:8080"]


def test_airflow_receives_the_cluster_environment_and_the_months():
    compose = load()
    environment = compose["services"]["airflow"]["environment"]
    assert environment == {
        **compose["x-cluster-env"],
        "TAXI_MONTHS": "${TAXI_MONTHS:-2026-05,2026-06,2026-07}",
    }
    assert compose["x-cluster-env"]["SPARK_MASTER"] == (
        "spark://spark-master:7077")


def test_airflow_writes_only_to_named_volumes():
    compose = load()
    mounts = compose["services"]["airflow"]["volumes"]
    assert mounts == [
        "./exo6_orchestration/dags:/opt/airflow/dags:ro",
        "./exo6_orchestration/build/jobs:/opt/jobs:ro",
        "./exo3_sql_olap:/opt/exo3_sql_olap:ro",
        "./spark-defaults.conf:/opt/spark/conf/spark-defaults.conf:ro",
        "airflow-home:/opt/airflow",
        "airflow-ivy:/tmp/.ivy",
    ]
    assert {"airflow-home", "airflow-ivy"} <= set(compose["volumes"])
    for name in ("creation.sql", "insertion.sql"):
        assert (REPOSITORY / "exo3_sql_olap" / name).is_file()


def test_no_service_reaches_the_docker_daemon():
    text = COMPOSE.read_text()
    assert "docker.sock" not in text
    for service in load()["services"].values():
        assert "privileged" not in service
        assert "user" not in service
