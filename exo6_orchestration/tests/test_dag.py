"""Structure, schedule, and commands of the integration DAG."""

import ast
import datetime
import os
import re
import shlex
import subprocess

import pytest

from conftest import DAG_ID, DAGS, PROJECT, REPOSITORY, TASKS
from conftest import parse_in_process

EXPECTED_TIMEOUTS = {
    "retrieve_direct": datetime.timedelta(minutes=30),
    "prepare_warehouse": datetime.timedelta(minutes=5),
    "validate_and_load": datetime.timedelta(minutes=45),
}
EXO1_GUIDE = REPOSITORY / "exo1_data_retrieval/docs/direct-retrieval.md"
EXO2_GUIDE = REPOSITORY / "exo2_data_ingestion" / "README.md"
EXO6_GUIDE = PROJECT / "README.md"


def spark_submit(command):
    """Return the tokens of the only spark-submit line of a command."""
    lines = [
        line for line in command.splitlines()
        if line.startswith("spark-submit ")
    ]
    assert len(lines) == 1
    return shlex.split(lines[0])


def documented(path, pattern):
    """Return the only value that a pattern captures in a guide."""
    values = set(re.findall(pattern, path.read_text()))
    assert len(values) == 1, (path, pattern, values)
    return values.pop()


def test_dag_folder_loads_without_import_errors(dagbag):
    assert dagbag.import_errors == {}
    assert list(dagbag.dag_ids) == [DAG_ID]


def test_three_tasks_run_one_after_another(dag):
    assert [task.task_id for task in dag.topological_sort()] == TASKS
    for index, task in enumerate(dag.topological_sort()):
        assert task.upstream_task_ids == set(TASKS[max(index - 1, 0):index])
        assert task.downstream_task_ids == set(TASKS[index + 1:index + 2])
        assert task.trigger_rule == "all_success"


def test_no_run_or_task_runs_in_parallel(dag):
    assert dag.max_active_runs == 1
    assert dag.max_active_tasks == 1


def test_schedule_is_monthly_without_catchup(dag):
    assert dag.schedule == "@monthly"
    assert dag.timetable.expression == "0 0 1 * *"
    assert str(dag.timetable.timezone) == "UTC"
    assert dag.catchup is False
    assert dag.start_date == datetime.datetime(
        2026, 12, 1, tzinfo=datetime.timezone.utc)
    assert dag.is_paused_upon_creation is True


def test_tasks_never_retry_and_stop_at_their_timeout(dag):
    for task in dag.tasks:
        assert task.retries == 0
        assert task.execution_timeout == EXPECTED_TIMEOUTS[task.task_id]


def test_one_validation_feeds_both_branches(commands):
    every = "\n".join(commands.values())
    assert every.count("nyctaxi.cli.Validate") == 1
    assert every.count("--publish-cleaned") == 1
    assert every.count("--load-warehouse") == 1
    tokens = spark_submit(commands["validate_and_load"])
    assert tokens[-2:] == ["--publish-cleaned", "--load-warehouse"]
    assert "spark-submit" not in commands["prepare_warehouse"]


def test_spark_commands_match_the_documented_ones(commands):
    retrieve_class = documented(
        EXO1_GUIDE, r"--class (\S+) /tmp/exo1\.jar")
    validate_class = documented(
        EXO2_GUIDE, r"--class (\S+) /tmp/exo2\.jar")
    packages = documented(EXO2_GUIDE, r"--packages (\S+)")
    head = [
        "spark-submit", "--master", "$SPARK_MASTER", "--deploy-mode",
        "client", "--conf", "spark.driver.host=airflow",
    ]
    assert spark_submit(commands["retrieve_direct"]) == head + [
        "--class", retrieve_class, "/opt/jobs/exo1.jar",
    ]
    assert spark_submit(commands["validate_and_load"]) == head + [
        "--packages", packages, "--class", validate_class,
        "/opt/jobs/exo2.jar", "--publish-cleaned", "--load-warehouse",
    ]
    assert retrieve_class == "nyctaxi.cli.RetrieveDirect"
    assert validate_class == "nyctaxi.cli.Validate"
    assert packages == (
        "org.apache.spark:spark-hadoop-cloud_2.13:4.2.0,"
        "org.postgresql:postgresql:42.7.15"
    )


@pytest.mark.parametrize("guide, jar", [
    (EXO1_GUIDE, "exo1.jar"),
    (EXO2_GUIDE, "exo2.jar"),
])
def test_jobs_are_the_documented_builds(guide, jar):
    source = documented(guide, rf"cp -L (\S+) /tmp/{re.escape(jar)}")
    copy = documented(
        EXO6_GUIDE, rf"cp -L (\S+) exo6_orchestration/build/jobs/{jar}")
    assert copy == source


def test_warehouse_scripts_run_in_order_over_tcp(commands):
    lines = commands["prepare_warehouse"].splitlines()
    assert lines[0] == "set -eu"
    assert lines[-2:] == [
        "psql -X -q -v ON_ERROR_STOP=1 -f /opt/exo3_sql_olap/creation.sql",
        "psql -X -q -v ON_ERROR_STOP=1 -f /opt/exo3_sql_olap/insertion.sql",
    ]
    exported = " ".join(lines[1:-2])
    for name in ("HOST", "PORT", "DATABASE", "USER", "PASSWORD"):
        assert f'PG{name}="$PG_{name}"' in exported


def test_months_come_from_taxi_months(commands):
    for command in commands.values():
        assert re.search(r"\d{4}-\d{2}", command) is None
        assert "TAXI_MONTHS" not in command


def test_commands_hold_no_secret(commands):
    every = "\n".join(commands.values())
    for forbidden in (
        "rustfsadmin", "S3_ACCESS_KEY", "S3_SECRET_KEY", "set -x",
        "--verbose", "echo $", "printenv", "declare -p",
    ):
        assert forbidden not in every
    assert every.count("PG_PASSWORD") == 1
    assert 'PGPASSWORD="$PG_PASSWORD"' in every
    for command in commands.values():
        assert command.splitlines()[0] == "set -eu"


def test_parsing_reads_no_service_variable(tmp_path):
    bare = parse_in_process(tmp_path / "bare", {})
    sentinel = "sentinel-value-never-parsed"
    seeded = parse_in_process(tmp_path / "seeded", {
        "PG_PASSWORD": sentinel,
        "PG_HOST": sentinel,
        "S3_SECRET_KEY": sentinel,
        "SPARK_MASTER": sentinel,
        "TAXI_MONTHS": "2026-05",
    })
    assert bare["errors"] == {} and seeded["errors"] == {}
    assert list(bare["commands"]) == TASKS
    assert seeded["commands"] == bare["commands"]
    assert sentinel not in str(seeded)


def test_dag_file_reads_no_environment_or_stored_setting():
    tree = ast.parse((DAGS / "nyc_taxi_integration.py").read_text())
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module)
        elif isinstance(node, (ast.Name, ast.Attribute)):
            name = node.id if isinstance(node, ast.Name) else node.attr
            assert name not in {
                "environ", "getenv", "Variable", "Connection", "BaseHook",
            }
    assert imported == {
        "datetime", "airflow.providers.standard.operators.bash", "airflow.sdk",
    }


def run_bash(command, tmp_path, environment, failing=()):
    """Run a task command with stub tools that record their calls.

    Parameters
    ----------
    command : str
        Bash command of a task.
    tmp_path : pathlib.Path
        Directory for the stubs and the call log.
    environment : dict of str to str
        Variables given to the command, in addition to PATH.
    failing : tuple of str
        Arguments for which the psql stub exits with status 3.

    Returns
    -------
    tuple
        The completed process and the recorded calls, one per line.
    """
    stubs = tmp_path / "bin"
    stubs.mkdir()
    calls = tmp_path / "calls"
    for tool in ("spark-submit", "psql"):
        stub = stubs / tool
        stub.write_text(
            "#!/bin/sh\n"
            f'echo "{tool} $* | $PGHOST $PGPORT $PGDATABASE $PGUSER'
            f' $PGPASSWORD" >> {calls}\n'
            + "".join(
                f'case "$*" in *{argument}*) exit 3;; esac\n'
                for argument in failing
            )
        )
        stub.chmod(0o755)
    process = subprocess.run(
        ["bash", "-c", command],
        env={"PATH": f"{stubs}:{os.environ['PATH']}", **environment},
        capture_output=True, text=True,
    )
    recorded = calls.read_text().splitlines() if calls.exists() else []
    return process, recorded


@pytest.mark.parametrize("task_id, jar", [
    ("retrieve_direct", "/opt/jobs/exo1.jar"),
    ("validate_and_load", "/opt/jobs/exo2.jar"),
])
def test_missing_jar_stops_the_task_before_spark(
        commands, tmp_path, task_id, jar):
    if os.path.exists(jar):
        pytest.skip(f"{jar} exists on this machine")
    process, calls = run_bash(
        commands[task_id], tmp_path, {"SPARK_MASTER": "spark://x:7077"})
    assert process.returncode == 1
    assert f"Missing {jar}." in process.stderr
    assert "cp -L" in process.stderr
    assert calls == []


WAREHOUSE = {
    "PG_HOST": "postgres",
    "PG_PORT": "5432",
    "PG_DATABASE": "nyc_taxi",
    "PG_USER": "nyc_taxi",
    "PG_PASSWORD": "stub-password",
}


def test_warehouse_scripts_receive_the_password_from_the_environment(
        commands, tmp_path):
    process, calls = run_bash(
        commands["prepare_warehouse"], tmp_path, WAREHOUSE)
    assert process.returncode == 0
    connection = "postgres 5432 nyc_taxi nyc_taxi stub-password"
    assert calls == [
        "psql -X -q -v ON_ERROR_STOP=1 -f /opt/exo3_sql_olap/creation.sql"
        f" | {connection}",
        "psql -X -q -v ON_ERROR_STOP=1 -f /opt/exo3_sql_olap/insertion.sql"
        f" | {connection}",
    ]
    assert "stub-password" not in process.stdout + process.stderr


def test_failed_creation_script_stops_before_insertion(commands, tmp_path):
    process, calls = run_bash(
        commands["prepare_warehouse"], tmp_path, WAREHOUSE,
        failing=("creation.sql",))
    assert process.returncode == 3
    assert len(calls) == 1 and "creation.sql" in calls[0]


def test_missing_password_stops_before_psql(commands, tmp_path):
    settings = {k: v for k, v in WAREHOUSE.items() if k != "PG_PASSWORD"}
    process, calls = run_bash(
        commands["prepare_warehouse"], tmp_path, settings)
    assert process.returncode != 0
    assert "PG_PASSWORD" in process.stderr
    assert calls == []
