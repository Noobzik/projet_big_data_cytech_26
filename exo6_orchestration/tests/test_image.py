"""The derived Airflow image and the version of the UV project."""

import importlib.metadata
import re
import sys
import tomllib

import yaml

from conftest import PROJECT, REPOSITORY

DOCKERFILE = (PROJECT / "Dockerfile").read_text()


def instructions(keyword):
    """Return the arguments of every Dockerfile instruction of one kind."""
    return re.findall(rf"^{keyword} (.+)$", DOCKERFILE, flags=re.MULTILINE)


def test_base_image_is_the_pinned_airflow_release():
    version = importlib.metadata.version("apache-airflow")
    python = f"{sys.version_info.major}.{sys.version_info.minor}"
    assert instructions("FROM") == [f"apache/airflow:{version}-python{python}"]
    pyproject = tomllib.loads((PROJECT / "pyproject.toml").read_text())
    assert f"apache-airflow=={version}" in pyproject["project"]["dependencies"]
    assert "latest" not in DOCKERFILE


def test_spark_client_comes_from_the_cluster_image():
    compose = yaml.safe_load((REPOSITORY / "docker-compose.yml").read_text())
    spark = compose["services"]["spark-master"]["image"]
    assert spark == "apache/spark:4.2.0"
    assert instructions("COPY")[:2] == [
        f"--from={spark} /opt/java/openjdk /opt/java/openjdk",
        f"--from={spark} /opt/spark /opt/spark",
    ]


def test_image_starts_through_the_password_script():
    assert "COPY start_airflow.py /opt/exo6/start_airflow.py" in DOCKERFILE
    assert instructions("CMD") == [
        '["python", "/opt/exo6/start_airflow.py"]']
    assert "pip install" not in DOCKERFILE
