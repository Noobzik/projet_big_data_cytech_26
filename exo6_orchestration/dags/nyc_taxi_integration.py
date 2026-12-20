"""Orchestrate the data integration of exercises 1 to 3 with Airflow.

The DAG ``nyc_taxi_integration`` runs three tasks in order in the ``airflow``
service of Docker Compose: the direct retrieval of exercise 1, the warehouse
scripts of exercise 3, and the single validation job of exercise 2 with both
branches. Each task runs a documented command of its exercise unchanged. The
jobs read the months from ``TAXI_MONTHS`` and the connection values from the
environment of the task. This file reads no environment variable.
"""

import datetime

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

JOBS_DIR = "/opt/jobs"
SQL_DIR = "/opt/exo3_sql_olap"
SPARK_SUBMIT = (
    'spark-submit --master "$SPARK_MASTER" --deploy-mode client'
    " --conf spark.driver.host=airflow"
)
PACKAGES = (
    "org.apache.spark:spark-hadoop-cloud_2.13:4.2.0,"
    "org.postgresql:postgresql:42.7.15"
)
PSQL = "psql -X -q -v ON_ERROR_STOP=1"


def require_jar(name):
    """Return a shell check that stops the task when a job jar is missing.

    Parameters
    ----------
    name : str
        File name of the jar in the jobs directory.

    Returns
    -------
    str
        Shell lines that print the missing path and exit with status 1.
    """
    path = f"{JOBS_DIR}/{name}"
    return (
        f"if [ ! -f {path} ]; then\n"
        f"    echo 'Missing {path}. Build the jar on the host and copy it"
        " with cp -L, see exo6_orchestration/README.md.' >&2\n"
        "    exit 1\n"
        "fi"
    )


RETRIEVE_DIRECT = "\n".join([
    "set -eu",
    require_jar("exo1.jar"),
    f"{SPARK_SUBMIT} --class nyctaxi.cli.RetrieveDirect {JOBS_DIR}/exo1.jar",
])

PREPARE_WAREHOUSE = "\n".join([
    "set -eu",
    'export PGHOST="$PG_HOST" PGPORT="$PG_PORT" PGDATABASE="$PG_DATABASE"',
    'export PGUSER="$PG_USER" PGPASSWORD="$PG_PASSWORD"',
    f"{PSQL} -f {SQL_DIR}/creation.sql",
    f"{PSQL} -f {SQL_DIR}/insertion.sql",
])

VALIDATE_AND_LOAD = "\n".join([
    "set -eu",
    require_jar("exo2.jar"),
    f"{SPARK_SUBMIT} --packages {PACKAGES}"
    f" --class nyctaxi.cli.Validate {JOBS_DIR}/exo2.jar"
    " --publish-cleaned --load-warehouse",
])

with DAG(
    dag_id="nyc_taxi_integration",
    description=(
        "Retrieve TAXI_MONTHS, prepare the warehouse, then validate and load"
        " both branches in one Spark job"
    ),
    schedule="@monthly",
    start_date=datetime.datetime(2026, 12, 1, tzinfo=datetime.timezone.utc),
    catchup=False,
    is_paused_upon_creation=True,
    max_active_runs=1,
    max_active_tasks=1,
    default_args={"retries": 0},
    doc_md=__doc__,
) as dag:
    # skip_on_exit_code=None makes the status 99 fail the task, as any status
    # other than 0, instead of marking it skipped.
    retrieve_direct = BashOperator(
        task_id="retrieve_direct",
        bash_command=RETRIEVE_DIRECT,
        execution_timeout=datetime.timedelta(minutes=30),
        skip_on_exit_code=None,
    )
    prepare_warehouse = BashOperator(
        task_id="prepare_warehouse",
        bash_command=PREPARE_WAREHOUSE,
        execution_timeout=datetime.timedelta(minutes=5),
        skip_on_exit_code=None,
    )
    validate_and_load = BashOperator(
        task_id="validate_and_load",
        bash_command=VALIDATE_AND_LOAD,
        execution_timeout=datetime.timedelta(minutes=45),
        skip_on_exit_code=None,
    )
    retrieve_direct >> prepare_warehouse >> validate_and_load
