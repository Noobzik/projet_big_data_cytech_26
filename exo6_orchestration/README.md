# Pipeline Orchestration

Optional exercise 6 (M7.1). The Airflow DAG `nyc_taxi_integration` runs the data
integration of exercises 1 to 3 on the Docker Compose stack, on a schedule, and shows each
run in the Airflow UI. It chains three existing commands without changing them: the
[direct retrieval](../exo1_data_retrieval/docs/direct-retrieval.md) of M2.4, the
[warehouse scripts](../exo3_sql_olap/README.md) of exercise 3, and the single
[validation job](../exo2_data_ingestion/README.md) of exercise 2 with both branches of
M3.3 and M4.3. The DAG holds no business rule and no check of its own.

[![Pipeline orchestration with Airflow. On the host, before a run, sbt clean and package builds the jars of exo1 and exo2, and cp -L copies them to build/jobs, mounted read-only at /opt/jobs. The exo3_sql_olap scripts are mounted read-only, and .env holds PG_PASSWORD for Compose. In the airflow service of the Compose profile orchestration, the DAG nyc_taxi_integration runs monthly at 00:00 UTC, without catchup, paused at creation, with one run and one task at a time and no retry. 1. retrieve_direct runs spark-submit RetrieveDirect on exo1.jar into RustFS, with a timeout of 30 minutes. 2. prepare_warehouse runs psql on creation.sql, then insertion.sql, on PostgreSQL, with a timeout of 5 minutes. 3. validate_and_load runs one spark-submit Validate on exo2.jar with --publish-cleaned and --load-warehouse, with a timeout of 45 minutes. The Spark driver stays in airflow, and the executors on the two workers write RustFS and PostgreSQL. The named volumes airflow-home and airflow-ivy hold the SQLite database, the logs, the password, and the Spark packages. Supervision uses the Airflow UI on 127.0.0.1:8085 and the Spark master UI on port 8080, where the jobs disable the application UI. On 19 December 2026, each replay validated the three months, and a failed task stopped the run.](../docs/diagrams/m7-1-pipeline-orchestration.svg)](../docs/diagrams/m7-1-pipeline-orchestration.svg)

[Editable Excalidraw source](../docs/diagrams/m7-1-pipeline-orchestration.excalidraw).

The offline tests use CPython 3.14.7 and UV 0.12.17, as the shared
[Python toolchain guide](../docs/python-toolchain.md) describes. They need no service. Run
from this directory:

```bash
uv sync --locked
uv run --locked pytest
uv run --locked flake8 .
```

## Files

| File | Role |
|---|---|
| `dags/nyc_taxi_integration.py` | The DAG and the command of each task |
| `start_airflow.py` | Creates the admin password file in the Airflow home when it is missing, through a temporary file renamed into place, then starts `airflow standalone` |
| `Dockerfile` | The image of the `airflow` service |
| `tests/` | Offline tests of the DAG, the Compose service, the image, and the start script |

The UV project pins `apache-airflow==3.4.1` and `apache-airflow-providers-standard==1.22.1`,
the versions of the image. `uv.lock` was resolved with the
[constraints file of Airflow 3.4.1 for Python 3.14](https://raw.githubusercontent.com/apache/airflow/constraints-3.4.1/constraints-3.14.txt),
and the locked versions equal those of the image for every package that both hold. The image
installs no package.

## DAG

The three tasks run in this order, each only after the previous one succeeds:

| Task | Command | Task of the roadmap |
|---|---|---|
| `retrieve_direct` | `spark-submit --class nyctaxi.cli.RetrieveDirect /opt/jobs/exo1.jar` | M2.4 |
| `prepare_warehouse` | `psql -X -q -v ON_ERROR_STOP=1 -f /opt/exo3_sql_olap/creation.sql`, then the same command with `insertion.sql` | M4.2 |
| `validate_and_load` | `spark-submit --packages org.apache.spark:spark-hadoop-cloud_2.13:4.2.0,org.postgresql:postgresql:42.7.15 --class nyctaxi.cli.Validate /opt/jobs/exo2.jar --publish-cleaned --load-warehouse` | M3.3, M4.3 |

Both `spark-submit` commands also pass `--master "$SPARK_MASTER" --deploy-mode client
--conf spark.driver.host=airflow`. The driver runs in the `airflow` container, and the
executors run on the two workers. The classes, jars, and packages are those of the cluster
commands of the exercise guides, and the tests compare them. `prepare_warehouse` connects
over TCP with the `PG_*` values of the environment, passed to `psql` as `PGHOST`,
`PGPORT`, `PGDATABASE`, `PGUSER`, and `PGPASSWORD`.

The jobs read the months from `TAXI_MONTHS` and their connection values from the
environment of the service, as in the cluster profile of each exercise. Compose gives the
service the three months only when `TAXI_MONTHS` is unset. An empty value reaches the jobs,
which refuse it, so `retrieve_direct` fails. The DAG file reads no environment variable, so
Airflow parses it without any service and without `PG_PASSWORD`. Each command starts with
`set -eu` and prints no variable. A task fails when its command exits with a status other
than 0, and the guide of each exercise gives the meaning of its statuses.

| Setting | Value |
|---|---|
| `schedule` | `@monthly`, the cron expression `0 0 1 * *` in UTC |
| `start_date` | 1 December 2026, 00:00 UTC |
| `catchup` | `False` |
| `is_paused_upon_creation` | `True` |
| `max_active_runs`, `max_active_tasks` | 1, 1 |
| `retries` | 0 |
| `skip_on_exit_code` | `None`, so the status 99 fails the task instead of skipping it |
| `execution_timeout` | 30 minutes for `retrieve_direct`, 5 for `prepare_warehouse`, 45 for `validate_and_load` |

Each timeout is at least three times the longest measured duration of its task: 177
seconds, 1.3 seconds, and 845 seconds. Each run replays every month of `TAXI_MONTHS`. The
retrieval reuses the objects present in `nyc_raw/` without a TLC request, the scripts run
again on a loaded warehouse, and the job replaces the quarantine, cleaned partition, fact
rows, and markers of each month. A run that succeeds leaves the state of the previous run
that succeeded.

## Run

The prerequisites are those of the cluster profiles of exercises 1 and 2: `.env` created
from `.env.example` with `PG_PASSWORD`, the reference snapshot of M2.3 in RustFS, and the
Scala toolchain of the [Scala toolchain guide](../docs/scala-toolchain.md) on the host. The
image holds no sbt. Build both jars and copy them from the repository root:

```bash
(cd exo1_data_retrieval && sbt --batch 'clean; package; shutdown')
(cd exo2_data_ingestion && sbt --batch 'clean; package; shutdown')
mkdir -p exo6_orchestration/build/jobs
cp -L exo1_data_retrieval/target/out/jvm/scala-2.13.18/ex01_data_retrieval/ex01_data_retrieval_2.13-0.1.0-SNAPSHOT.jar exo6_orchestration/build/jobs/exo1.jar
cp -L exo2_data_ingestion/target/out/jvm/scala-2.13.18/exo2_data_ingestion/exo2_data_ingestion_2.13-0.1.0-SNAPSHOT.jar exo6_orchestration/build/jobs/exo2.jar
docker compose --profile orchestration up -d --build
```

sbt writes each jar as a symbolic link, so `cp -L` copies the file it points to. On
19 December 2026, an incremental `package` wrote an `exo1` jar of 76 entries without
`nyctaxi.cli.RetrieveDirect`, and `clean; package` wrote the complete jar of 142 entries.
A task whose jar is missing fails at once with a message that names the jar.

Without the profile, `docker compose up` starts the five existing services only. The
`airflow` service mounts `dags/`, `build/jobs/`, `exo3_sql_olap/`, and
`spark-defaults.conf` read-only. Its Airflow home, with the SQLite metadata database, the
logs, the configuration, and the password file, is the named volume `airflow-home`, and
the packages that `spark-defaults.conf` makes Spark resolve into `/tmp/.ivy` are kept in
the named volume `airflow-ivy`, which held 1.5 GiB after the runs. A run writes nothing
into the repository.

The UI is at <http://localhost:8085>, with the user `admin`. At the first start,
`start_airflow.py` writes a random password, readable by the `airflow` user only, to the
password file of the Airflow home, so `airflow standalone` does not print it. To read it:

```bash
docker compose exec airflow cat /opt/airflow/simple_auth_manager_passwords.json.generated
```

The DAG starts paused. Unpause it in the UI or with:

```bash
docker compose exec airflow airflow dags unpause nyc_taxi_integration
```

Unpausing starts the run of the month that began on 1 December 2026 at once, when it has
not run yet. The next scheduled run starts on 1 January 2027 at 00:00 UTC. The Trigger
button of the UI, or `airflow dags trigger nyc_taxi_integration` in the same container,
starts a manual run. `airflow dags pause nyc_taxi_integration` stops the schedule, and
`docker compose --profile orchestration stop airflow` stops the service.

Only one run may write a month at a time, and no lock enforces it. `max_active_runs`
orders the runs of the DAG only. Do not trigger the DAG while another exercise 2 job or a
retrieval of the same months runs, from the host, from `spark-master`, or from another
workflow.

## Supervision

| View | Shows |
|---|---|
| Airflow grid and graph, <http://localhost:8085> | The state of each task in each run, the order of the tasks, the schedule, and the next run |
| Airflow Gantt and durations | The start, end, and duration of each task |
| Airflow task logs | The output of each command, with the month lines of exercise 1 and the `Report:` and `Summary:` lines of exercise 2 |
| Spark master UI, <http://localhost:8080> | The applications `tlc-source-verification` and `shared-validation`, submitted by the user `airflow`, and their executors on both workers |
| Worker UIs, ports 8081 and 8082 | The executors and their logs |

The application UI on port 4040 is not available. Both jobs set `spark.ui.enabled=false`,
and the Spark master shows `Application UI: Disabled`, so the service publishes no port 4040.
No metrics service is added.

![Airflow DAG overview with the grid of five runs, the schedule 0 0 1 * *, and the next run on 1 January 2027.](../docs/screenshots/m7-1-grid.png)

![Airflow Gantt of the replay run, with retrieve_direct, prepare_warehouse, and validate_and_load in sequence.](../docs/screenshots/m7-1-gantt.png)

![Log of validate_and_load in the replay run, with the OK line of each month, the Report and Summary lines, and return code 0.](../docs/screenshots/m7-1-log.png)

![Spark master UI with two alive workers, the running shared-validation application of the user airflow, and the completed applications of the earlier runs.](../docs/screenshots/m7-1-spark-master.png)

![Spark application page of shared-validation, with the application UI disabled and one executor on each worker.](../docs/screenshots/m7-1-spark-application.png)

## Failures and Limits

- A failed task fails the run. The next tasks take the state `upstream_failed` and do not
    start. After the cause is fixed, a new run replays every month.
- If the host sleeps during a run, the task loses its heartbeat. On 19 December 2026,
    Airflow marked `validate_and_load` failed after the host woke, while the Spark driver
    went on for about 2 minutes 20 seconds, until Airflow stopped it. June was left
    without its summary and receipt, with part of its rows in `dw.fact_trip`, and the next
    run replaced them. Keep the host awake during a run. After such a failure, wait until
    the Spark master lists no running application before a new run.
- `airflow standalone` and its simple auth manager are for local development only. The UI
    port is bound to `127.0.0.1`.
- During `validate_and_load`, the stack used up to 6.48 GiB of the 7.65 GiB of the Docker
    virtual machine, of which 2.27 GiB for the `airflow` container and its Spark driver.
- The image runs Python 3.14.10, the Python of its tag. The offline tests run on
    CPython 3.14.7, with the same Airflow packages.

## Tests and Verified Platform

| File | Checks |
|---|---|
| `tests/test_dag.py` | The DAG loads without import errors, its three tasks run in order with no parallel task, the schedule, catchup, start date, pause at creation, one run and one task, no retry, the timeouts, the status 99 that fails each task instead of skipping it, one `Validate` with both flags, the classes, jars, and packages of the exercise guides, the jar sources of this guide, the `psql` options and order, months only from `TAXI_MONTHS`, no secret and no printed variable, the same commands with and without the service variables, no environment read when the file is parsed, each `spark-submit` run once on a temporary jar with its failure status returned, a missing jar that stops before `spark-submit`, and a `psql` failure or a missing `PG_PASSWORD` that stops the task |
| `tests/test_compose.py` | The five existing services without a profile, the `airflow` service under `orchestration` with its build, host name, network, dependencies, port, environment with the three months only when `TAXI_MONTHS` is unset, and mounts, and no Docker socket, privileged mode, or user override |
| `tests/test_image.py` | The exact image tag, equal to the Airflow and Python versions of the project, the JDK and Spark copied from the Spark image of the stack, the start command, and no package installation |
| `tests/test_start_airflow.py` | A password file of mode 0600 with one random password, written once, printed nowhere, never left partial by a failed write, and the start of `airflow standalone` |

On 20 December 2026, `uv run --locked pytest` passed the 39 tests in 4.48 seconds, and
`uv run --locked flake8 .` reported no error.

On **19 December 2026**, on macOS on Apple silicon (Darwin 27.2.0, arm64) with 16 GB of
memory, Docker Engine 29.10.1, Docker Compose 5.8.1, and a Docker virtual machine of 8 CPUs
and 7.65 GiB, these checks passed:

- `docker compose config --services` listed the five existing services, and the same
    command with `--profile orchestration` added `airflow`.
- The image `apache/airflow:3.4.1-python3.14` was found with `docker manifest inspect`. In
    the built image, `spark-submit --version` gave Spark 4.2.0 with Scala 2.13.18,
    `java -version` gave OpenJDK 21.0.11 (Temurin 21.0.11+10), and `psql --version` gave
    18.7. The jars were built with sbt 2.0.9 on Temurin 21.0.12.
- The DAG loaded paused without import errors, the start log did not print the password,
    and the mounts refused writes.

The runs of the DAG on the Compose cluster, with the three months:

| Run | Start and end (UTC) | `retrieve_direct` | `prepare_warehouse` | `validate_and_load` | State |
|---|---|---|---|---|---|
| Scheduled run of 1 December 2026, started when the DAG was unpaused | 11:07:10 to 11:38:59 | 177 s | 0.47 s | Failed after the host slept | Failed |
| Manual run | 11:42:11 to 11:56:52 | 32 s | 1.3 s | 845.3 s | Success |
| Manual run, replay | 11:58:32 to 12:09:17 | 27.7 s | 0.4 s | 614.5 s | Success |
| Manual run without `exo1.jar` | 12:10:22 to 12:10:25 | Failed in 0.23 s | Not started | Not started | Failed |
| Manual run with the jar restored | 12:10:51 to 12:20:14 | 24.5 s | 0.3 s | 536 s | Success |

- In each run that succeeded, the log of `validate_and_load` gave `OK` for 2026-05,
    2026-06, and 2026-07 with `fact_trip rows` **4090836**, **3837248**, and **3530109**,
    then `Summary: 3/3 months validated`. After each of them, `dw.fact_trip` held these
    counts, and each month held as many distinct `trip_id` values as rows.
- The four runs that reached `retrieve_direct` wrote a direct-run receipt each, and each
    receipt recorded `reused` for the three months, so no run made a TLC request. The three
    objects of `nyc_raw/` kept the ETag and modification time of 8 December 2026. After the
    replay, the cleaned dataset held the same 12 objects.
- The first run started with an empty `airflow-ivy` volume, so its `retrieve_direct`
    includes the first resolution of the S3A package.
- Without `exo1.jar`, `retrieve_direct` printed `Missing /opt/jobs/exo1.jar. Build the jar
    on the host and copy it with cp -L, see exo6_orchestration/README.md.` and exited with
    status 1. The next tasks took the state `upstream_failed`.
- During the replay, 131 samples of `docker stats` gave a peak of 6,640 MiB for the stack:
    2,320 MiB for `airflow`, 1,674 and 1,640 MiB for the workers, 538 MiB for `rustfs`,
    485 MiB for `postgres`, and 250 MiB for `spark-master`.
- After the runs, `uv run --locked pytest -m live` passed 32 tests in `exo4_dashboard`,
    in 151.52 seconds, and 4 tests in `exo5_ml_prediction_service`, in 122.08 seconds.
