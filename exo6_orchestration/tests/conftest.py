"""Paths and the DAG, parsed with an Airflow home outside the project."""

import json
import os
import pathlib
import subprocess
import sys

import pytest

PROJECT = pathlib.Path(__file__).resolve().parents[1]
REPOSITORY = PROJECT.parent
DAGS = PROJECT / "dags"
DAG_ID = "nyc_taxi_integration"
TASKS = ["retrieve_direct", "prepare_warehouse", "validate_and_load"]
SERVICE_PREFIXES = ("PG_", "S3_", "SPARK_", "TAXI_")

PARSE = """
import json
import sys

from airflow.dag_processing.dagbag import DagBag

bag = DagBag(dag_folder=sys.argv[1])
dag = bag.dags.get(sys.argv[3])
result = {
    "errors": {path: str(error) for path, error in bag.import_errors.items()},
    "commands": {task.task_id: task.bash_command for task in dag.tasks}
    if dag else {},
}
with open(sys.argv[2], "w") as file:
    json.dump(result, file)
"""


def service_free_environment(home):
    """Return the process environment without any service setting.

    Parameters
    ----------
    home : pathlib.Path
        Airflow home directory used for the parse.

    Returns
    -------
    dict of str to str
        Environment without the PG_, S3_, SPARK_, and TAXI_ variables.
    """
    environment = {
        name: value for name, value in os.environ.items()
        if not name.startswith(SERVICE_PREFIXES)
    }
    environment["AIRFLOW_HOME"] = str(home)
    return environment


def parse_in_process(home, extra):
    """Parse the DAG folder in a new Python process.

    Parameters
    ----------
    home : pathlib.Path
        Directory that holds the Airflow home and the result file.
    extra : dict of str to str
        Variables added to the service-free environment.

    Returns
    -------
    dict
        Import errors by file and Bash command by task identifier.
    """
    result = home / "result.json"
    environment = service_free_environment(home / "airflow")
    environment.update(extra)
    subprocess.run(
        [sys.executable, "-c", PARSE, str(DAGS), str(result), DAG_ID],
        env=environment, check=True, capture_output=True, text=True,
    )
    return json.loads(result.read_text())


@pytest.fixture(scope="session")
def dagbag(tmp_path_factory):
    """Parse the DAG folder once, without any service setting."""
    home = tmp_path_factory.mktemp("airflow-home")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("AIRFLOW_HOME", str(home))
        for name in list(os.environ):
            if name.startswith(SERVICE_PREFIXES):
                patch.delenv(name)
        from airflow.dag_processing.dagbag import DagBag
        return DagBag(dag_folder=str(DAGS))


@pytest.fixture(scope="session")
def dag(dagbag):
    """Return the parsed integration DAG."""
    return dagbag.dags[DAG_ID]


@pytest.fixture(scope="session")
def commands(dag):
    """Return the Bash command of each task, by task identifier."""
    return {task.task_id: task.bash_command for task in dag.tasks}
