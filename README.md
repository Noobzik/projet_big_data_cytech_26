# NYC Taxi Data Engineering

A CY Tech Big Data coursework project using New York City taxi trip records.
The project covers data retrieval, ingestion and validation, SQL analytics,
a dashboard, and a fare prediction service.

## Status

The five exercises of the assignment and the optional exercise 6 are complete. On
19 December 2026, the complete workflow ran on the May, June, and July 2026 files from an
export of the repository, on the host and on the Spark cluster, as the
[workflow acceptance](docs/workflow-acceptance.md) records. The
[final report](docs/report/report.pdf) presents the choices of each exercise, the dashboard
screenshots, the measured results, and the limits.

| Exercise | Folder | Delivered | Guide |
|---|---|---|---|
| 1. Retrieval | `exo1_data_retrieval/` | Download of the three monthly files to `data/raw/`, upload to `nyc_raw/` in RustFS, and direct retrieval into RustFS | [Retrieval guide](exo1_data_retrieval/README.md) |
| 2. Ingestion | `exo2_data_ingestion/` | One Spark job that validates each month against the TLC dictionary, writes cleaned Parquet to RustFS in branch 1, and loads PostgreSQL in branch 2 | [Validation guide](exo2_data_ingestion/README.md) |
| 3. Warehouse | `exo3_sql_olap/` | Snowflake model, `creation.sql`, `insertion.sql`, and twelve analytical queries | [Warehouse guide](exo3_sql_olap/README.md) |
| 4. Dashboard | `exo4_dashboard/` | Streamlit dashboard of 22 indicators read from the warehouse, and a Marimo exploration notebook | [Dashboard guide](exo4_dashboard/README.md) |
| 5. Prediction | `exo5_ml_prediction_service/` | Training and inference scripts, the versioned model `models/fare-v1.zip`, and an optional Streamlit page | [Prediction guide](exo5_ml_prediction_service/README.md) |
| 6. Orchestration, optional | `exo6_orchestration/` | Airflow DAG that runs the direct retrieval, the warehouse scripts, and the Spark job | [Orchestration guide](exo6_orchestration/README.md) |

The fare model reaches a July RMSE of 10.0389 USD, above the 10 USD target of the assignment.
The final report presents this result as a limitation.

## How to Test

### Prerequisites

| Tool | Version | Setup |
|---|---|---|
| Docker with Docker Compose | Any recent release | [Setup](#setup) |
| JDK | 21, selected through `JAVA_HOME` | [Scala toolchain](docs/scala-toolchain.md) |
| sbt | 2.0.9, pinned by each Scala module | [Scala toolchain](docs/scala-toolchain.md) |
| UV | 0.12.17, required by each Python project, which installs CPython 3.14.7 | [Python toolchain](docs/python-toolchain.md) |

With another UV version installed, replace `uv` with `uvx --from uv==0.12.17 uv` in the
commands below. The first builds download sbt, the Maven and Python dependencies, and CPython,
and can take several minutes. The complete workflow also downloads about 200 MB of trip files
from TLC.

Step 5 of the complete workflow also needs curl 7.75 or later, the first release with
`--aws-sigv4`, which `check_results.sh` uses to read the validation summaries from RustFS.

### Checks Without Services

These checks need no Docker service and no taxi data. From the repository root:

```bash
(cd exo1_data_retrieval && sbt --batch 'compile; testFull; shutdown')
(cd exo2_data_ingestion && sbt --batch 'compile; testFull; shutdown')
./exo3_sql_olap/tests/runner_test.sh
for project in exo4_dashboard exo5_ml_prediction_service exo6_orchestration; do
    (cd "$project" && uv sync --locked && uv run --locked pytest && uv run --locked flake8 .)
done
```

| Module | Expected |
|---|---|
| exo1, exo2 | 70 and 180 tests pass |
| exo3 | `runner_test.sh: 12 cases passed` |
| exo4, exo5, exo6 | 308, 533, and 39 tests pass, with the live tests deselected, and no `flake8` output |

### Complete Workflow

The steps run in this order, from the repository root unless a command enters a module. Each
step uses the output of the previous one.

1. Start the services. Copy the template unless `.env` already exists:

    ```bash
    test -e .env || cp .env.example .env
    ```

    Set `PG_PASSWORD` in `.env` to letters and digits only, without quotes. Compose removes
    quotes and expands `$` in `.env`, and the `sed` command of steps 4 and 6 does neither, so
    both read the same value only for such a password. The PostgreSQL volume keeps the
    password it was created with. If the volume already exists, keep its current password. Do
    not remove the project volumes to change a password. Then start the stack:

    ```bash
    docker compose up -d
    ```

    The services use the fixed container names `rustfs`, `postgres`, `spark-master`,
    `spark-worker-1`, and `spark-worker-2`, and the ports 9000, 9001, 5432, 7077, 8080, 8081,
    and 8082. Step 8 adds the container `airflow` and the port 8085. Stop a container of
    another project that publishes one of these ports for the time of the test. For a name
    already taken, a local Compose override renames the containers of this project, as the
    [publication guide](exo1_data_retrieval/docs/publication.md#prerequisites-and-run)
    describes.

2. Exercise 1. Download the three months to `data/raw/`, publish them with the reference
    snapshot to RustFS, then run the direct retrieval, which reuses the published objects:

    ```bash
    (cd exo1_data_retrieval && sbt --batch 'retrieve; shutdown')
    (cd exo1_data_retrieval && sbt --batch 'upload; shutdown')
    (cd exo1_data_retrieval && sbt --batch 'retrieveDirect; shutdown')
    ```

    Each month is `downloaded and fully verified`, then the five sources are `uploaded`, then
    the three months are `reused`. The bucket `nyc-taxi` is visible in the RustFS console at
    <http://localhost:9001>, with `rustfsadmin` as user and password.

3. Exercise 3. Create the warehouse tables and the reference data, then test the scripts on a
    disposable database:

    ```bash
    docker compose exec -T postgres sh -c 'psql -X -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < exo3_sql_olap/creation.sql
    docker compose exec -T postgres sh -c 'psql -X -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < exo3_sql_olap/insertion.sql
    ./exo3_sql_olap/tests/run_tests.sh
    ```

    The last line printed is `all exo3 SQL tests passed`.

4. Exercise 2. Run the Spark job with both branches, the cleaned Parquet in RustFS and the
    warehouse load:

    ```bash
    export PG_PASSWORD="$(sed -n 's/^PG_PASSWORD=//p' .env)"
    (cd exo2_data_ingestion && sbt --batch 'validate --publish-cleaned --load-warehouse; shutdown')
    ```

    The report ends with `Summary: 3/3 months validated`, with `fact_trip rows` 4090836,
    3837248, and 3530109. The run took 6 to 9 minutes on the acceptance host.

5. Exercise 3. Check the results of the twelve analytical queries on the loaded warehouse:

    ```bash
    ./exo3_sql_olap/tests/check_results.sh
    ```

    The last line printed is `all nyc_taxi result checks passed`.

6. Exercise 4. Open the dashboard at <http://localhost:8501>:

    ```bash
    cd exo4_dashboard
    export PG_PASSWORD="$(sed -n 's/^PG_PASSWORD=//p' ../.env)"
    uv run --locked streamlit run dashboard.py --server.headless true
    ```

    The page shows `All 3 months are certified`, then the 22 indicators in nine tabs. Stop it
    with Ctrl+C, then return to the repository root.

7. Exercise 5. Estimate one request offline with the versioned model, train and test the model
    again on the cleaned Parquet, and open the optional page at <http://127.0.0.1:8502>:

    ```bash
    cd exo5_ml_prediction_service
    uv run --locked python predict.py --input examples/internal.json
    uv run --locked python train.py
    uv run --locked streamlit run app.py --server.port 8502 --server.address 127.0.0.1 --server.headless true --browser.gatherUsageStats false
    ```

    `predict.py` prints `{"status": "estimated", "estimate_usd": 98.36, "reason": null}` and
    needs no service. `train.py` takes about 90 seconds and 4 GB of memory, and prints
    `July: 3487800 served trips, RMSE 10.0389, MAE 5.3536, R2 0.7633.` Stop the page
    with Ctrl+C, then return to the repository root.

8. Optional exercise 6. From the repository root, build the jars of exercises 1 and 2, start
    the `airflow` service, and unpause the DAG, as the
    [orchestration guide](exo6_orchestration/README.md#run) gives.

9. Stop the services. `docker compose down` keeps the RustFS and PostgreSQL volumes, and
    `docker compose down -v` also removes them.

The [workflow acceptance](docs/workflow-acceptance.md) gives the expected result of every step,
the cluster runs, the replays, and the refusals.

## Project Structure

![Project folder map showing data retrieval, ingestion, SQL analytics, dashboard, fare prediction, and orchestration modules.](docs/diagrams/project-structure.svg)

See the [assignment specification](docs/instructions/instructions.pdf) and
[course instructions](docs/instructions/README.md) for requirements and submission details.

## Architecture

[![Pipeline architecture showing trip files reaching RustFS through verified local staging and verified direct retrieval, reference and provenance publication, one Spark ingestion job with cleaned Parquet and PostgreSQL branches and a quarantine for rejected rows, the dashboard, and fare prediction.](docs/diagrams/architecture.svg)](docs/architecture.md)

See the [architecture document](docs/architecture.md) for component responsibilities,
interfaces, configuration, and design decisions.

## Data Source

The base dataset is the [NYC Taxi and Limousine Commission (TLC) Trip Record Data](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page).
TLC publishes monthly Parquet files and provides data dictionaries and taxi zone
lookup tables on that page. The project uses yellow taxi trip records for
**May, June, and July 2026**.

See the [source catalog](docs/data-sources.md) for verified monthly URLs and
actual sizes, checksums, row counts, and schemas, plus dictionary definitions,
zone lookup details, and reference snapshot checksums and destinations.

See the [cleaned data contract](docs/cleaned-data-contract.md) for the published
columns, validation rules, quality flags, and handling of rejected rows.

See the [dimensional model](docs/dimensional-model.md) for the business questions,
warehouse tables, join policy, and column mapping.

See the [prediction specification](docs/prediction-specification.md) for the fare target,
the inputs known at pickup, the training, validation, and test months, and the evaluation protocol.

See the [model evaluation](docs/model-evaluation.md) for the datasets, the June decisions, the
selected model, and its July scores.

See the [workflow acceptance](docs/workflow-acceptance.md) for the commands that reproduce the
complete workflow on the three months, with the expected and measured result of each step.

See the [final report](docs/report/report.pdf) for the architecture, the choices of each exercise,
the dashboard screenshots, the measured results, and the limits.

See the [submission package](docs/submission.md) for the contents of the submission, the commands
that build and check the source ZIP, and the delivery steps.

## Setup

Both Scala modules use **JDK 21 LTS**, **sbt 2.0.9**, **Scala 2.13.18**,
and **Apache Spark 4.2.0**. Follow the [Scala toolchain setup](docs/scala-toolchain.md)
to select `JAVA_HOME`, install the sbt runner, and verify the actual runtime.

Build and test each module independently from the repository root:

```bash
(cd exo1_data_retrieval && sbt --batch 'compile; testFull; shutdown')
(cd exo2_data_ingestion && sbt --batch 'compile; testFull; shutdown')
```

Each module uses ScalaTest **3.2.19** to start Spark with `local[2]`, count ten
generated rows, and stop Spark. These checks require no Docker services or taxi
data. `testFull` executes all tests even after a previous successful run.

For infrastructure work, install Docker with Docker Compose. Copy the committed
template to `.env` and set `PG_PASSWORD`. Compose refuses to start without it, and
`.env` is never committed. Run from the repository root:

```bash
cp .env.example .env
docker compose up -d
```

The configuration defines RustFS, PostgreSQL, one Spark master, and two Spark
workers with 2 cores and 2g each. The RustFS console is at <http://localhost:9001>
and the Spark master UI is at <http://localhost:8080>, with the worker UIs on
`8081` and `8082`. RustFS uses `rustfsadmin` for both the development access key
and secret key. Its S3 API is exposed on port `9000`. PostgreSQL serves the
`nyc_taxi` database on port `5432`.

The containers receive the cluster profile of the
[configuration table](docs/architecture.md#configuration): `http://rustfs:9000`,
`spark://spark-master:7077`, and the `postgres` host. Tools running on the host
keep the local profile values from `.env`. The Spark containers mount
`spark-defaults.conf`, which configures S3A access to RustFS.

Python components in exercises 4 and 5 use **CPython 3.14.7** managed by
**UV 0.12.17**. Each project owns its environment and committed lockfile.
Follow the [Python toolchain setup](docs/python-toolchain.md) to install the
tools, verify the runtime, and open the dashboard's **Marimo** smoke notebook.

Run inside either Python project:

```bash
uv python install 3.14.7
uv sync --locked
uv run --locked pytest
uv run --locked flake8 .
```

These checks require no Docker services or taxi data. The dashboard declares
Altair, PyArrow, psycopg, and Streamlit. The prediction service declares NumPy,
PyArrow, scikit-learn, Streamlit, and tzdata.

Stop the infrastructure while retaining the RustFS and PostgreSQL data volumes:

```bash
docker compose down
```

## Data Retrieval

Exercise 1 stages the three monthly files in repository-root `data/raw/`,
retaining source names and bytes. Each download receives a complete local Spark
read and a JSON provenance sidecar. Existing files require matching metadata,
size, and SHA-256 before another full read. Staging files are ignored by Git.

After selecting JDK 21, run from the repository root:

```bash
(cd exo1_data_retrieval && sbt --batch 'retrieve; shutdown')
```

`TAXI_MONTHS` and `RAW_DIR` override the defaults. Optional positional arguments
have priority over these environment variables:

```bash
(cd exo1_data_retrieval && sbt --batch 'retrieve 2026-05 data/raw; shutdown')
```

See the [retrieval guide](exo1_data_retrieval/README.md) for PowerShell commands,
local Spark configuration, explicit refresh, recovery, and verification.
Existing downloads without sidecars require explicit refresh. The repository versions
the dictionary and the zone lookup of reference snapshot `20260919T204934Z` in
`data/reference/tlc/20260919T204934Z/`, because TLC now serves a newer dictionary that
no longer matches the snapshot. With the project's RustFS service running, publish
verified sources from inside `exo1_data_retrieval`:

```bash
sbt --batch 'upload; shutdown'
```

Matching remote objects are verified and reused. Conflicting objects are never
overwritten. See the [publication guide](exo1_data_retrieval/docs/publication.md)
for configuration, provenance, recovery, and RustFS integration tests.

Direct retrieval needs neither `data/raw/` nor local metadata. With RustFS
running, stream the three trip files from TLC into the bucket from inside
`exo1_data_retrieval`:

```bash
sbt --batch 'retrieveDirect; shutdown'
```

Existing objects are checked against the committed pins and reused without a TLC
request. See the [direct retrieval guide](exo1_data_retrieval/docs/direct-retrieval.md)
for settings, receipts, recovery, and the cluster profile.

## Data Validation

Exercise 2 starts with a validation shared by its two branches. With the trip and
reference files published in RustFS, run from the repository root:

```bash
(cd exo2_data_ingestion && sbt --batch 'validate; shutdown')
```

The command checks each raw month against the
[cleaned data contract](docs/cleaned-data-contract.md), replaces its quarantine
partition, and writes its summary last. To also publish the accepted rows as cleaned
Parquet in `nyc_cleaned/`, add a flag:

```bash
(cd exo2_data_ingestion && sbt --batch 'validate --publish-cleaned; shutdown')
```

Before reading a cleaned month, run the
[four checks](exo2_data_ingestion/README.md#reading-a-cleaned-month) on its summary, its
publication receipt, and its stored files. With `--load-warehouse`, the same job also
loads the accepted rows into the warehouse that exercise 3 creates. See the
[validation guide](exo2_data_ingestion/README.md) for configuration, replay,
interruption, the fields of both markers, the warehouse load, and the cluster profile.

## Warehouse

Exercise 3 creates the PostgreSQL warehouse before branch 2 of exercise 2 loads
trips. With `.env` in place, run from the repository root:

```bash
docker compose up -d postgres
docker compose exec -T postgres sh -c 'psql -X -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < exo3_sql_olap/creation.sql
docker compose exec -T postgres sh -c 'psql -X -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < exo3_sql_olap/insertion.sql
./exo3_sql_olap/tests/run_tests.sh
```

`creation.sql` creates the schema `dw` of `nyc_taxi` and its nine tables with named
constraints. `insertion.sql` inserts the members of every dimension. Both scripts can
run again on a loaded warehouse. Branch 2 of exercise 2 then loads the trips with
`--load-warehouse`.

Each file of `exo3_sql_olap/queries/` answers one business question of the
[dimensional model](docs/dimensional-model.md) with one read-only statement. Run one in a
read-only transaction, then check all of them on the loaded warehouse, with RustFS running:

```bash
{ echo 'BEGIN ISOLATION LEVEL REPEATABLE READ, READ ONLY;'; cat exo3_sql_olap/queries/bq07_payment_types.sql; echo 'ROLLBACK;'; } \
    | docker compose exec -T postgres sh -c 'psql -X -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
./exo3_sql_olap/tests/check_results.sh
```

`run_tests.sh` checks the scripts and the query files on a disposable database, and
`check_results.sh` compares the query results with the reference values of the load. See
the [warehouse guide](exo3_sql_olap/README.md) for the constraints, rerun rules, query
conventions, expected results, decisions, and verified platform.

## Orchestration

Optional exercise 6 runs the direct retrieval, the warehouse scripts, and the validation job with
both branches, in this order, as the Airflow DAG `nyc_taxi_integration`. The `airflow` service
starts only with its Compose profile, and its UI is at <http://localhost:8085>:

```bash
docker compose --profile orchestration up -d --build
```

The jars of exercises 1 and 2 are built on the host first. See the
[orchestration guide](exo6_orchestration/README.md) for the build, the password, the schedule,
supervision, and the limits.

## Roadmap

[![Project roadmap showing eight milestones, parallel dashboard and prediction branches, optional extensions, and transversal activities. A red dot marks M8 Final Delivery as the current stage.](docs/diagrams/roadmap.svg)](docs/roadmap.md)

See the [detailed roadmap](docs/roadmap.md) for the task Gantt, prerequisites, and expected outputs.

## Collaborators

- [Maxime CRAYSSAC](https://github.com/mcrayssac)
- [Paul PITIOT](https://github.com/Paul-Pitiot-Cytech-Grp7-Mi)

## License

Project-authored code and documentation are licensed under the
[Apache License 2.0](LICENSE).

Copyright 2026 Maxime CRAYSSAC and Paul PITIOT.

External TLC datasets and supplied course materials retain their respective
terms and are not covered by this project license.
