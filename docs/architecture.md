# Architecture

This document defines the target pipeline architecture, the responsibility of each component,
and the interfaces between components. It is the output of roadmap task M1.2.
Later tasks fill in the details of each interface. The owner task of each interface is
named in the [interface table](#interfaces).

[![Architecture diagram. exo1 brings TLC Parquet into nyc_raw in the RustFS bucket nyc-taxi through verified local staging or verified direct retrieval. It publishes reference snapshots into nyc_reference, and provenance and run receipts into nyc_metadata. The exo2 Spark job validates once, sends rejected rows to nyc_quarantine, and feeds cleaned Parquet and PostgreSQL branches. The dashboard reads the warehouse, while prediction trains on cleaned files and saves a model artifact.](diagrams/architecture.svg)](diagrams/architecture.svg)

[Editable Excalidraw source](diagrams/architecture.excalidraw).

## Data Flow

1. `exo1_data_retrieval` retrieves the monthly TLC yellow taxi Parquet files into the RustFS
   `nyc_raw/` prefix. Exercise 1 requires two retrieval modes:
   - **Direct:** the files are downloaded straight into `nyc_raw/`.
   - **Local staging:** the files are downloaded to local `data/raw`, then uploaded to `nyc_raw/`.
2. `exo2_data_ingestion` runs as one Spark job. It reads `nyc_raw/` and validates the records
   once against the TLC data dictionary. Rejected rows go to `nyc_quarantine/` with their
   reasons and reach neither branch.
3. Branch 1 of the job writes the validated data as cleaned Parquet to `nyc_cleaned/`, when the
   job runs with `--publish-cleaned`.
4. Branch 2 of the job transforms the same validated data in memory and writes it to the
   PostgreSQL warehouse through JDBC, when the job runs with `--load-warehouse`.
5. `exo3_sql_olap` creates the warehouse tables and inserts reference data before branch 2 runs.
6. `exo4_dashboard` reads the warehouse. Its exploratory analysis reads `nyc_cleaned/`.
7. `exo5_ml_prediction_service` trains on `nyc_cleaned/` and saves a model artifact.
   Its inference script loads that artifact.
8. `exo6_orchestration` optionally runs the direct retrieval of step 1, the scripts of step 5,
   and the job of steps 2 to 4 with both flags, in this order, as one Airflow DAG.

Both branches consume the same validated dataset. Neither branch reads the output of the other.

Execution dependencies for one complete run:

```text
infrastructure up -> creation.sql -> insertion.sql -> exo2
infrastructure up -> exo1 -> exo2
exo2 branch 1 -> exo5, exo4 exploration
exo2 branch 2 -> exo4 dashboard
exo6: exo1 direct -> creation.sql -> insertion.sql -> exo2 with both branches
```

## Components

| Component | Responsibility | Out of scope | Technology | Tasks |
|---|---|---|---|---|
| TLC trip record data | External source of monthly trip files, data dictionary, and zone lookup | Controlled by the project | HTTPS download | M2.1 |
| `exo1_data_retrieval` | Retrieve the selected months and store them unchanged in `nyc_raw/` | Validation, cleaning, schema changes | Scala, Hadoop S3A | M2.2–M2.4 |
| RustFS | Data lake storing raw files, cleaned files, quarantined rows, and reference snapshots | Business logic | S3-compatible object storage | M1.3 |
| Spark cluster | Execute the Spark jobs in the cluster profile | Storage | Spark 4.2.0, one master, two workers | M1.3 |
| `exo2_data_ingestion` | Validate raw data once, then run branch 1 and branch 2 in one job | Creating warehouse tables | Scala, Spark SQL, JDBC | M3.2, M3.3, M4.3 |
| `exo3_sql_olap` | Define the dimensional model, its tables, constraints, reference data, and analytical queries | Loading trip data | PostgreSQL SQL | M4.1, M4.2, M4.4 |
| PostgreSQL | Data warehouse serving analytical queries | Storing raw files | PostgreSQL | M1.3, M4.2 |
| `exo4_dashboard` | Explore cleaned data and visualize warehouse indicators | Writing to the warehouse | Streamlit, Marimo for notebooks | M5.1–M5.3 |
| `exo5_ml_prediction_service` | Train and evaluate the fare prediction model as the [prediction specification](prediction-specification.md) defines, save it, and run inference | Reading the warehouse | Python scripts with UV, Streamlit page | M6.1–M6.3, M7.2 |
| `exo6_orchestration` | Schedule and supervise the direct retrieval, the warehouse scripts, and the validation job with both branches, in this order | Business rules and checks, training, the dashboard | Airflow 3.4.1 in Docker Compose, `spark-submit`, `psql` | M7.1 |

## Interfaces

Each interface has one owner task. The owner defines the remaining details and keeps
this table accurate. Consumers depend only on what the interface states.

| ID | Producer to consumer | Contract | Owner |
|---|---|---|---|
| I1 | TLC to `exo1` | May, June, and July 2026 files named `yellow_tripdata_YYYY-MM.parquet`. The [source catalog](data-sources.md) records verified URLs, reported sizes, the dictionary, and the zone lookup. | M2.1 |
| I2 | `exo1` to local disk | Repository-root `data/raw/`, overridable through `RAW_DIR`. Original filenames and bytes, with adjacent version 1 JSON provenance sidecars recording URLs, timestamps, size, SHA-256, schemas, row count, and verification runtimes. Downloads are promoted after a complete local Spark read. Normal reruns verify and reuse matching pairs, while explicit refresh replaces them and retains previous metadata. All staging artifacts are ignored by Git. See the [retrieval workflow](../exo1_data_retrieval/README.md). | M2.2 |
| I3 | `exo1` to RustFS | Bucket `nyc-taxi`. Trip files at `s3a://nyc-taxi/nyc_raw/yellow_tripdata_YYYY-MM.parquet`, with the same keys and original bytes from both retrieval modes. Conditional creation prevents overwrites. Every created or reused object requires a remote SHA-256 read and complete Spark decoding. Local staging compares them with local provenance. Direct retrieval compares them with the committed [trip pins](../exo1_data_retrieval/src/main/resources/tlc-trip-pins.json). Versioned provenance and successful-run receipts live under `nyc_metadata/tlc/`, with direct-run receipts under `nyc_metadata/tlc/direct-runs/`. Later stages must not modify accepted objects. | M2.3, M2.4 |
| I4 | RustFS to `exo2` | `exo2` reads exactly `s3a://nyc-taxi/nyc_raw/yellow_tripdata_YYYY-MM.parquet` for each requested month, and the zone lookup of reference snapshot `20260919T204934Z` (I11). A missing object, another lookup checksum, a repeated `LocationID`, or a schema outside the contract variant of the month blocks the month before any object changes. See the [validation guide](../exo2_data_ingestion/README.md). | M3.2 |
| I5 | `exo2` branch 1 to RustFS | Cleaned Parquet dataset at `s3a://nyc-taxi/nyc_cleaned/yellow_tripdata/`, partitioned by `source_month=YYYY-MM` and written only with `--publish-cleaned`. The files hold every accepted row with 23 columns, and the partition path carries `source_month`. The [cleaned data contract](cleaned-data-contract.md) defines column names, types, validation rules, and quality flags. Rejected rows stay outside both branch outputs, at `s3a://nyc-taxi/nyc_quarantine/yellow_tripdata/` with the same partitioning. The validation summary of each month is written last, at `s3a://nyc-taxi/nyc_metadata/tlc/validation/v1/source_month=YYYY-MM/summary.json`. A month without a summary has no valid result. The publication receipt of a cleaned partition is written just before the summary, at `s3a://nyc-taxi/nyc_metadata/tlc/cleaned/v1/source_month=YYYY-MM/publication.json`. Rows are staged outside the datasets, under `s3a://nyc-taxi/nyc_quarantine/_staging_YYYY-MM/` and `s3a://nyc-taxi/nyc_cleaned/_staging_YYYY-MM/`. A run that stops while it stages or replaces a partition can leave files there. The next run that stages the same output of the month removes them first. | M3.1 (contract), M3.2 (quarantine, summary), M3.3 (cleaned files, receipt) |
| I6 | `exo3` to PostgreSQL | Database `nyc_taxi`, schema `dw`. Scripts `exo3_sql_olap/creation.sql` then `exo3_sql_olap/insertion.sql`. Tables and constraints follow the [dimensional model](dimensional-model.md) of M4.1. | M4.1 (model), M4.2 (scripts) |
| I7 | `exo2` branch 2 to PostgreSQL | JDBC writes into the existing `dw` tables only, and only with `--load-warehouse`. Branch 2 never creates, alters, or empties a table and never adds a dimension member. For each month, it deletes the rows of `dw.fact_trip` whose `source_month` is the month, appends the accepted rows from the executors, and checks that their count equals `rows.accepted` of the summary. This runs after the public partitions are verified and before the publication receipt and the summary. A reader queries a month only when its summary is the same before and after the queries, and when, in one snapshot, `dw.fact_trip` counts `rows.accepted` rows of the month, none without the key of a date that `dw.dim_date` holds. See the [warehouse rule](../exo2_data_ingestion/README.md#branch-2-warehouse-load). | M4.3 |
| I8 | PostgreSQL to `exo4` | Read-only access to `dw` with the connection settings below. Analytical queries are stored in `exo3_sql_olap/queries/`, one read-only `SELECT` statement per business question, named `bqNN_<topic>.sql`. A reader runs them under the I7 rule. See the [analytical queries](../exo3_sql_olap/README.md#analytical-queries). `exo4_dashboard/warehouse_access.py` applies the rule to every month of `TAXI_MONTHS` in one read: one short connection whose session is read-only, one `REPEATABLE READ, READ ONLY` transaction whose first statement checks the months, trusted query files loaded by name only, refused unless `PG_SCHEMA` is `dw`, and run as one prepared statement each, whose result must be a `SELECT`, then `ROLLBACK` and the same summary bytes. See the [warehouse access](../exo4_dashboard/README.md#warehouse-access). | M5.2 (connection), M4.4 (queries) |
| I9 | RustFS to `exo4` and `exo5` | Read-only access to `nyc_cleaned/yellow_tripdata/` following the I5 contract. A month is usable only when four checks pass. Its `summary.json` and its `publication.json` both exist. They agree on `contractVersion`, `source.sha256`, and `reference.lookupSha256`. `rows.accepted` of the summary equals `cleaned.rows` of the receipt. The files stored under the cleaned partition of the month are exactly the `cleaned.objects` of the receipt, with the same keys and sizes. A summary alone never certifies a cleaned partition. The checks hold only when they run, so a reader reads exactly the files that the receipt lists, never the partition directory, and runs the checks again after reading. See [how to read a cleaned month](../exo2_data_ingestion/README.md#reading-a-cleaned-month). | M3.3 (reader rule), M5.1, M6.2 (access) |
| I10 | `exo5` training to inference | `train.py --save-model` writes the ZIP archive `exo5_ml_prediction_service/build/fare-v1.zip`, or the path given to the option. It holds exactly `model.pkl`, the pickled model that the July test scored, and `manifest.json`, with the format version, the frozen selection, the runtime versions, the July scores, and the SHA-256 of `model.pkl`. The archive replaces an earlier one only after it loads back with the same estimates. `predict.py` loads `models/fare-v1.zip` by default, relative to the current directory. Before unpickling, it checks the two members, the manifest, format version 1, the runtime versions, and the digest of `model.pkl`. The repository versions `models/fare-v1.zip`, so a clone and the source ZIP of the submission hold it. A run replaces it only when given its path. The optional page `app.py` of M7.2 loads the same archive through `artifacts.load`, in the directory of the page. See the [saved model](../exo5_ml_prediction_service/README.md#saved-model). | M6.3 |
| I11 | Reference staging to RustFS | Original dictionary PDF and zone CSV staged at `data/reference/tlc/<snapshot-id>/`, then published unchanged to `s3a://nyc-taxi/nyc_reference/tlc/<snapshot-id>/` with source filenames. The catalog and machine-readable reference descriptor identify the snapshot and SHA-256 checksums. The exact snapshot was published and remotely verified in M2.3. Its descriptor lives under `nyc_metadata/tlc/references/`. | M2.1 (inventory), M2.3 (publication) |
| I12 | `exo6` to `exo1`, `exo3`, and `exo2` | DAG `nyc_taxi_integration` in `exo6_orchestration/dags/`, run by the `airflow` service of the Compose profile `orchestration`. Its tasks `retrieve_direct`, `prepare_warehouse`, and `validate_and_load` run in this order, each only after the previous one succeeds. They run the documented commands unchanged: `spark-submit --class nyctaxi.cli.RetrieveDirect` on `/opt/jobs/exo1.jar`, `psql -X -q -v ON_ERROR_STOP=1` on `/opt/exo3_sql_olap/creation.sql`, then `insertion.sql`, and one `spark-submit --class nyctaxi.cli.Validate` on `/opt/jobs/exo2.jar` with `--publish-cleaned --load-warehouse`, both `spark-submit` commands in client mode with the driver host `airflow`. The jars are the sbt builds of exercises 1 and 2, copied with `cp -L` into the ignored `exo6_orchestration/build/jobs/` and mounted read-only, as is `exo3_sql_olap/`. The months come from `TAXI_MONTHS` and the connection values from the cluster profile. A command that exits with a status other than 0 fails its task, and the next tasks do not start. See the [orchestration guide](../exo6_orchestration/README.md). | M7.1 |

## Configuration

Components read the connection values below from environment variables, with the local
defaults shown. The local profile runs on the host. The cluster profile runs inside the
Docker Compose network.

| Variable | Local profile | Cluster profile | Used by |
|---|---|---|---|
| `TAXI_MONTHS` | `2026-05,2026-06,2026-07` | same | `exo1`, `exo2`, `exo4`, `exo6` |
| `SPARK_MASTER` | `local[2]`, except `local[*]` for `retrieve` | `spark://spark-master:7077` | `exo1`, `exo2`, `exo6` |
| `S3_ENDPOINT` | `http://localhost:9000` | `http://rustfs:9000` | `exo1`, `exo2`, `exo4`, `exo5` |
| `S3_ACCESS_KEY`, `S3_SECRET_KEY` | `rustfsadmin` | same | `exo1`, `exo2`, `exo4`, `exo5` |
| `S3_BUCKET` | `nyc-taxi` | same | `exo1`, `exo2`, `exo4`, `exo5` |
| `RAW_DIR` | `data/raw` at the repository root | not used | `exo1` |
| `PG_HOST` | `localhost` | `postgres` | `exo2`, `exo3`, `exo4`, `exo6` |
| `PG_PORT` | `5432` | same | `exo2`, `exo3`, `exo4`, `exo6` |
| `PG_DATABASE` | `nyc_taxi` | same | `exo2`, `exo3`, `exo4`, `exo6` |
| `PG_USER` | `nyc_taxi` | same | `exo2`, `exo3`, `exo4`, `exo6` |
| `PG_PASSWORD` | no default | same | `exo2`, `exo3`, `exo4`, `exo6` |
| `PG_SCHEMA` | `dw` | same | `exo2`, `exo4` |

Both M2.2 entry points use the same retrieval engine. The `retrieve` task accepts
optional positional months and directory, overriding the process environment.
The `runMain` entry point uses the environment only. Neither loads `.env`.
Both accept nonempty subsets of the three catalog months and local Spark masters
only. Both sbt launches pass the repository root as `nyctaxi.repositoryRoot`, so
relative `RAW_DIR` values have the same meaning when launched inside the module.
HTTP transfer, JSON provenance, Spark verification, and command orchestration
are separate components. The JDK HTTP client downloads candidates, Spark reads
all columns without transformations, and the provenance store promotes accepted
file/sidecar pairs. A pending marker detects interrupted promotion.

M2.3 adds `upload [months] [rawDir]` and the environment-based
`runMain nyctaxi.publication.RustFsUpload` entry point. Both use the same strict
selection and root-relative staging paths, with `local[2]` as the upload default.
Each run includes the fixed M2.1 reference snapshot. Neither loads `.env`.
The existing SDK handles bucket creation, S3A streams unchanged bytes, and the
shared Spark verifier checks individual remote Parquet objects. HTTP(S) endpoint
settings use path-style access and signing region `us-east-1`. SDK and S3A retry
loops are disabled so publication owns the three-attempt policy.

Publication holds the raw-directory lock and accepts only matching local
provenance. Matching remote objects are verified and reused. Different bytes
fail without replacement. There is no transaction across objects, so a failed
run may leave successfully published objects available for a later rerun.
Only a completely verified run receives a new immutable receipt. The
[publication guide](../exo1_data_retrieval/docs/publication.md) defines metadata
keys, receipt fields, failure behavior, and recovery.

M2.4 adds `retrieveDirect [months]` and `runMain nyctaxi.cli.RetrieveDirect [months]`.
`spark-submit` launches the same main class. It reads `TAXI_MONTHS`,
`SPARK_MASTER`, and the `S3_*` variables, ignores `RAW_DIR`, and does not load
`.env`. Its default master is `local[2]`. `SPARK_MASTER` accepts
`spark://host:port` only through `spark-submit`. `retrieve` and `upload` keep local
masters. The command streams each absent trip file from TLC into a conditional
create checked against its pin and reuses present objects without a TLC request.
Upload parts are buffered in memory instead of on disk. In the cluster profile,
`spark-submit` runs in client mode inside the `spark-master` container. The
driver transfers and re-reads each object, and the workers decode it. The
[direct retrieval guide](../exo1_data_retrieval/docs/direct-retrieval.md) defines
pins, receipt fields, failure behavior, and the cluster commands.

M3.2 adds `validate [months]` and `runMain nyctaxi.cli.Validate [months]` to `exo2`.
`spark-submit` launches the same main class. It reads `TAXI_MONTHS`,
`SPARK_MASTER`, and the `S3_*` variables, and does not load `.env`. Its default
master is `local[2]`. In the cluster profile, `spark-submit` runs in client mode
inside the `spark-master` container and ships the application jar to the
executors, which a `spark://` master requires. Outside `spark-submit`, a
`spark://` master is rejected.

M3.3 adds the `--publish-cleaned` flag to the same commands. The run then also
replaces the cleaned partition of each month and writes its publication receipt.
Without the flag, nothing under `nyc_cleaned/` changes. The
[validation guide](../exo2_data_ingestion/README.md) defines the order of the
writes, replay, the output layout, the fields of both markers, and the cluster
commands.

M4.3 adds the `--load-warehouse` flag to the same commands, alone or with
`--publish-cleaned`. The `PG_*` variables are read only with this flag. The run
checks the contract version and reads the dates of `dw.dim_date` once, then replaces
the rows of each month in `dw.fact_trip` before its markers are written. In the cluster
profile, `spark-submit` receives the PostgreSQL JDBC driver through `--packages`, which
also lists the S3A package, because the option replaces `spark.jars.packages`. The
[warehouse load](../exo2_data_ingestion/README.md#branch-2-warehouse-load) defines the
mapping, the checks, replay, and the cluster command.

M5.2 adds `exo4_dashboard/warehouse_access.py` and the Streamlit page `exo4_dashboard/dashboard.py`.
They read the `PG_*` variables, `TAXI_MONTHS`, and, through `exo4_dashboard/cleaned_months.py`,
the `S3_*` variables, and do not load `.env`. `PG_PASSWORD` has no default. Each read opens one
psycopg 3 connection whose session is read-only. The
[warehouse access](../exo4_dashboard/README.md#warehouse-access) defines the checks, the errors, and
the query files that a read accepts.

M5.3 adds `exo4_dashboard/indicators.py`, which selects the rows of the indicators K01 to K22 from
the results of the twelve M4.4 query files and imports no Streamlit, and the charts and filters of
`exo4_dashboard/dashboard.py`. Each run of the page reads the validation summaries without a
database connection and calls `read` with the twelve files only when the key of
[D20](#decisions) changes. The [charts and filters](../exo4_dashboard/README.md#charts-and-filters)
define the layout, the filters, the labels, and the cache.

M6.2 adds `exo5_ml_prediction_service/train.py`, run with `uv run --locked python train.py`.
Through `exo5_ml_prediction_service/cleaned_months.py`, it reads the `S3_*` variables, and it
does not load `.env`. It reads no `TAXI_MONTHS`, because the
[prediction specification](prediction-specification.md) fixes the three months. It writes its JSON
report to `exo5_ml_prediction_service/build/m6-2-evaluation.json`, or to the path of `--report`,
and saves no model without `--save-model`. The [model evaluation](model-evaluation.md)
records the results, and the [prediction service guide](../exo5_ml_prediction_service/README.md)
defines the run, the report, and the tests.

M6.3 adds the `--save-model [PATH]` option of `train.py` and
`exo5_ml_prediction_service/predict.py`, run with
`uv run --locked python predict.py --input PATH [--model PATH]`. With the option, `train.py` writes
the artifact of I10 after its report, to `build/fare-v1.zip` or to the given path. `predict.py`
reads one JSON request and the artifact, and prints one JSON result. It reads no `S3_*` variable,
does not load `.env`, and needs no RustFS, PostgreSQL, or Spark. The
[saved model](../exo5_ml_prediction_service/README.md#saved-model) and the
[inference](../exo5_ml_prediction_service/README.md#inference) sections of the guide define the
artifact, the request, the refusal reasons, and the exit statuses.

M7.1 adds the `airflow` service, started only with `--profile orchestration`. It receives the
cluster profile values and `TAXI_MONTHS` from Docker Compose. Its task commands read
`SPARK_MASTER` and the `PG_*` variables when they run, and the jobs read `TAXI_MONTHS` and the
`S3_*` variables as in the cluster profile. The DAG file reads no variable when Airflow parses
it. The [orchestration guide](../exo6_orchestration/README.md) defines the tasks, the
schedule, the run, the supervision, and the limits.

The Spark JDBC URL is `jdbc:postgresql://${PG_HOST}:${PG_PORT}/${PG_DATABASE}`.
The dashboard passes the same connection values to psycopg.
The RustFS credentials are the development values of the local stack. `PG_PASSWORD` is read
from `.env`, which each collaborator creates from the committed `.env.example` and never
commits. Docker Compose refuses to start when it is unset.

## Design Requirements

These requirements apply to every stage. They follow from the repeatable execution asked in
M2.4 and the full reproduction in M8.1. Each owner task implements them, and M8.1 verifies them.

- A month is written `YYYY-MM` in configuration and file names.
- Rerunning a stage for a month must not duplicate data in `nyc_cleaned/`, in `nyc_quarantine/`, or in the warehouse.
- Raw objects in `nyc_raw/` must not be modified after retrieval.

## Decisions

| ID | Decision | Rationale |
|---|---|---|
| D1 | The assignment's `nyc_raw` folder is the `nyc_raw/` prefix of the bucket `nyc-taxi`, which also holds `nyc_cleaned/` and `nyc_quarantine/` | S3 storage has no real folders, only key prefixes inside a bucket, and S3 bucket names cannot contain `_`. |
| D2 | Raw objects are unchanged copies of the source | Later stages can be rebuilt from the lake without downloading again. |
| D3 | One Spark job validates once and feeds both branches | The assignment requires a single branching job, and both branches must share the same validated data. |
| D4 | Warehouse tables are created only by the `exo3` SQL scripts | The assignment requires the tables from Exercise 3 to exist before branch 2 runs. |
| D5 | The prediction service reads cleaned Parquet, not the warehouse | The assignment places ML training data on RustFS, which keeps ML independent of the dimensional model. |
| D6 | The dashboard has read-only access to the warehouse | Branch 2 stays the only writer of trip data, so warehouse content is traceable to the ingestion job. |
| D7 | Shared environment variable names across components | Local runs, cluster runs, and optional orchestration in M7.1 use the same configuration. |
| D8 | Each Python component is its own UV project | The exercise READMEs require UV for any Python component. |
| D9 | The versioned model artifact lives in `exo5_ml_prediction_service/models/` | Training and inference are separate scripts that exchange a saved model, as required by the assignment and M6.3. |
| D10 | Dictionary and zone lookup snapshots live in `nyc_reference/tlc/<snapshot-id>/` in the RustFS bucket `nyc-taxi`. Snapshot IDs use UTC `YYYYMMDDTHHMMSSZ`. | Timestamped, unchanged references preserve provenance for contract design and warehouse reference data. Updates create new snapshots. The repository versions the local staging, because TLC no longer serves the dictionary of the snapshot. |
| D11 | The warehouse is a snowflake: one trip fact table, a zone dimension normalized into borough and service zone, a calendar, and four dictionary code dimensions. The [dimensional model](dimensional-model.md) of M4.1 defines it, and M4.2 creates it. | The assignment asks for snowflake tables, the zone lookup holds the only hierarchy of the reference data, and every business question counts or sums trips. |
| D12 | `exo2` writes cleaned Parquet only when `validate` runs with `--publish-cleaned` | A run without the flag keeps the M3.2 behavior, and it can restore a missing summary without touching cleaned files that a receipt certifies. |
| D13 | A publication receipt, separate from the validation summary, certifies each cleaned partition | Runs without the flag also write the summary, so only a receipt written after the cleaned files are verified can list them. |
| D14 | `exo2` loads the warehouse only when `validate` runs with `--load-warehouse` | A run without the flag needs no PostgreSQL service or password and keeps the M3.2 and M3.3 behavior, and both flags combine in one job. |
| D15 | A load replaces every row of one `source_month` in `fact_trip` and checks their count before the summary is written | `source_month` ties each row to one file and one summary, so a replay removes earlier rows without a trip identifier, and the summary gives readers the row count that the month must hold. |
| D16 | The prediction service estimates the recorded `total_amount` at pickup, from the local pickup date and time, the pickup zone, the announced destination zone, and an optional passenger count. The [prediction specification](prediction-specification.md) of M6.1 defines it, and M6.2 and M6.3 implement it. | The assignment targets the price paid, and an estimate requested at pickup can use only what is known before the trip starts. |
| D17 | Marimo notebooks live in `exo4_dashboard/notebooks/`, and they read a cleaned month only through `exo4_dashboard/cleaned_months.py` | The notebooks share the UV project and lockfile of `exo4`, and one tested reader applies the four checks of I9 to every read. |
| D18 | The dashboard is a Streamlit page started with `streamlit run`, and Marimo remains the notebook tool of D17 | The statement of exercise 4 and M7.2 name Streamlit, and it runs in the existing UV project of `exo4` without a new Compose service. |
| D19 | A warehouse read is one `REPEATABLE READ, READ ONLY` transaction whose first statement certifies every `source_month` of `dw.fact_trip`, followed by the queries in the same snapshot and by a second reading of the summaries, which must hold the same bytes | The query files aggregate the whole fact table, so only a check of every month in the snapshot that they read, between two identical readings of the summaries, ties each result to the loads that the summaries record. |
| D20 | The dashboard keeps one result of `read` with the twelve query files in `st.cache_data`, keyed by host, port, database, user, and schema, by the month, `rows.accepted`, and `completedAt` of each summary, which each run reads without a database connection and checks as a read does, and by each query text. The password and the filesystem are not hashed, the read must certify the summaries of its key, and a failed read is not cached | A filter change runs no query file, and a run of a month withdraws its summary and writes it again with a new `completedAt`, so a changed load changes the key. |
| D21 | K04 shows, for each role, bars of the geographic zones ranked by trips, not a map | The references of D10 hold no zone geometry, and a source of zone boundaries would be a new data source. |
| D22 | A global filter selects returned rows, its options come from those rows with `(missing)` and `(unrecognized)`, every option is selected by default, and every indicator states which filters reach it | No measure is recomputed, and a reader sees which indicators a filter leaves unchanged. |
| D23 | `exo4_dashboard/indicators.py` imports no Streamlit, `indicators.check` requires on each read every column and `grouping` value that the indicators and filters read, one row of each count grouping and of the airport `total`, and one `source_month` row per certified month with accepted trips, and names the file and the column or the grouping, and the live tests compare only returned values, or values derived by a stated operation, with the reference values | A changed query file fails the read instead of drawing a wrong chart, and a value that only the notebook measures is never compared with a query row. |
| D24 | `exo5_ml_prediction_service` keeps its own copy of `cleaned_months.py` and its tests, the same as those of `exo4_dashboard` | Each Python component is its own UV project under D8, and no shared package holds the tested reader of I9. |
| D25 | An eligible trip without an estimate takes the first refusal reason in this order: a missing zone key, an unmatched zone key, zone 264 at either end, and zone 265 at both ends | Each refused trip is counted once, so the refusals reconcile with the eligible trips. |
| D26 | M6.2 opens only the May and June partitions until the selection is frozen. The July test then reads them again, requires the same receipts and May trips, refits the frozen selection on May, and opens the July partition last. The July dataset holds the July pickups of the three partitions | No June decision can depend on a July row, and the July test scores the model that the June decisions froze. |
| D27 | The candidates are a smoothed zone-pair mean in NumPy and gradient boosting in scikit-learn on target-encoded zones, in this preference order, with settings and seed 20260501 fixed before any June score, and both read the local pickup hour and weekday as time | Two candidates of different kinds keep the comparison small, and fixed settings keep the June decisions free of tuning. |
| D28 | An unknown passenger count is its own category in the zone-pair mean and a NaN with an indicator in gradient boosting, never zero. Gradient boosting reads the zones only through a target encoding cross-fitted on May, not as native categories | In the three files, only Flex Fare trips have an unknown count, by observation and not by rule, and cross-fitting keeps the total of a trip out of its own encoded zones. |
| D29 | The prediction project pins NumPy 2.5.5, PyArrow 26.0.1, scikit-learn 1.10.0, and tzdata 2026.6 as runtime dependencies | NumPy, PyArrow, and scikit-learn provide the reader, the arrays, and the models with wheels for CPython 3.14.7, and exact pins keep a run repeatable. tzdata gives inference the New York time zone rules on a system without a time zone database. The saved model does not use it, so the manifest of I10 does not record its version. |
| D30 | A Step 1 group without trips fails its criterion, and Step 2 fits no extended model when no direction reaches its minimums | A group without trips gives no evidence for the count, and an extended model that no direction can enable changes no estimate. |
| D31 | The saved model is the instance that the July test fitted and scored, which `train.py --save-model` saves after the report, and it is never fitted a second time | The report alone cannot rebuild the fitted target encoder, and a second fit would not be the model that July scored. |
| D32 | The artifact is one ZIP archive with `model.pkl` and `manifest.json`, versioned in Git at `exo5_ml_prediction_service/models/fare-v1.zip`. A run saves it to the ignored `build/fare-v1.zip` unless given that path. It is published only after it loads back with the same estimates, and it is loaded only when its members, manifest, format version, runtime versions, and `model.pkl` digest match | Pickle holds the fitted scikit-learn and NumPy objects without a new dependency. It executes code when it loads and is tied to the versions of D29, so the checks come before it. At 2.8 MB, a versioned artifact lets a clone run inference without RustFS or a new training run. A new run can write other bytes for the same estimates, so by default it never replaces the verified archive. |
| D33 | A request is a JSON object whose only fields are `pickup_datetime`, `pickup_zone`, `destination_zone`, and `passenger_count`. Any other field makes the document not a request, and a zone key or a passenger count is never converted. The text is strict JSON, so a name repeated in one object and the constants `NaN`, `Infinity`, and `-Infinity` are refused | The specification refuses converted values, and an outcome such as `total_amount` must never enter inference. The `json` module of Python keeps the last value of a repeated name and accepts these constants, so one text could be read as two different requests. |
| D34 | A refused request takes the first reason that applies. The order is the four zone reasons of D25, then `invalid_pickup_datetime`, `invalid_passenger_count`, `inbound_disabled`, and `outbound_disabled` | Each refusal has one reason, and a direction is judged only on a request that is otherwise valid. |
| D35 | Inference is the command `predict.py`, which handles one request per run, offline, and exits with status 0 for an estimate or a refusal, 1 for an artifact that cannot be loaded, and 2 for a command line or a document that is not valid. It checks the command line and the document before it loads the artifact. Status 1 also covers a pickup date and time that passed its other checks when no time zone data holds `America/New_York` | The assignment asks for scripts, and a refusal is a valid answer of the service, so it ends like an estimate. An invalid document is an error of the caller whatever the artifact, and missing time zone data is a fault of the installation, not of the request. |
| D36 | M7.1 orchestrates with Apache Airflow, not Argo Workflows | Argo needs a Kubernetes cluster, and Airflow runs as one more Docker Compose service beside the existing stack. |
| D37 | The `airflow` service builds from the exact tag `apache/airflow:3.4.1-python3.14`, and the UV project of `exo6` pins `apache-airflow==3.4.1` and `apache-airflow-providers-standard==1.22.1`, locked with the official constraints file of Airflow 3.4.1 for Python 3.14. The image installs no package. The DAG imports only `airflow.sdk` and `airflow.providers.standard` | 3.4.1 is the latest stable release of Airflow 3 on 19 December 2026, an exact tag rebuilds the same image, and the offline tests parse the DAG with the versions that the scheduler runs. |
| D38 | The service runs only with the Compose profile `orchestration`, on `spark-net` with the host name `airflow`, the cluster environment, and `TAXI_MONTHS`, and publishes only its UI, on `127.0.0.1:8085` | `docker compose up` keeps starting the five existing services unchanged, host port 8080 belongs to the Spark master UI, and the development UI stays off the network. |
| D39 | Airflow runs as `airflow standalone`, with its LocalExecutor and its SQLite metadata database in the named volume `airflow-home`, and the Ivy cache in the named volume `airflow-ivy` | Airflow 3.4.1 accepts SQLite with LocalExecutor, the DAG runs one task at a time, and no run writes into the repository. |
| D40 | At the first start, `start_airflow.py` writes a random admin password, mode 0600, to a temporary file that it renames to the password file of the Airflow home, then starts `airflow standalone` | `airflow standalone` prints the password that it generates and prints none when the file exists, so no versioned file and no log holds it. The rename leaves no partial file after an interrupted start. |
| D41 | Each Spark task runs `spark-submit` in client mode in the `airflow` container, with the driver host `airflow` and the executors on the two workers. The image copies the JDK and `/opt/spark` of `apache/spark:4.2.0`, `spark-defaults.conf` is mounted read-only, and `psql` is the client of the base image | The driver uses the Spark, Scala, and Java builds of the workers without a Docker socket or `docker exec`, and the base image already holds `psql` 18.7. |
| D42 | The jars are built on the host and copied with `cp -L` into the ignored `exo6_orchestration/build/jobs/`, mounted read-only at `/opt/jobs/`, and a task whose jar is missing fails before `spark-submit` | The image needs no sbt, and the tasks run the builds that the guides of exercises 1 and 2 document. |
| D43 | The DAG `nyc_taxi_integration` runs `retrieve_direct`, `prepare_warehouse`, and `validate_and_load` strictly in this order, and the last task is one `Validate` run with `--publish-cleaned` and `--load-warehouse` | D3 keeps one job for both branches, D4 requires the tables before branch 2, and only one run may write a month at a time. |
| D44 | The schedule is `@monthly` from 1 December 2026 UTC, without catchup, paused at creation, with one active run, one active task, no retry, and timeouts of 30, 5, and 45 minutes | Each run replays every month of `TAXI_MONTHS` without duplicates, a retry or a second run could write a month that a stopped task still writes, and each timeout is at least three times the longest measured duration of its task. |
| D45 | Supervision uses the Airflow grid, graph, Gantt, durations, and task logs, and the Spark master and worker UIs, with no metrics service and no published application UI | Both jobs set `spark.ui.enabled=false`, so no application UI listens on port 4040, and enabling it would change exercises 1 and 2. |
| D46 | The optional prediction page of M7.2 is the Streamlit script `exo5_ml_prediction_service/app.py`, in the UV project of `exo5` | The page loads the artifact of I10 with the modules of `exo5`, so no inference code is copied into another project. |
| D47 | The page passes a request with exactly the fields of `inference.FIELDS` to `inference.estimate` with the directions of the manifest, and rounds an estimate to the cent only for display, as `predict.py` does. The zones are Python integers. The count is a Python integer when its typed text is a JSON integer and the typed text otherwise, never converted | A second implementation of the request rules could disagree with the tested command. |
| D48 | The page loads only `models/fare-v1.zip` in its own directory through `artifacts.load`, with no upload and no path field. `st.cache_resource` keeps one model, keyed by the SHA-256 of the archive, and keeps no failed load and no model whose archive changed during its load | Unpickling executes code (D32), and a key on the bytes loads a replaced archive again. |
| D49 | The page offers the zone keys of `datasets.ZONE_KEYS` without names | The names are in the zone lookup on RustFS or in `data/reference/`, and the page would need a second data source. |
| D50 | `exo5` pins Streamlit 1.68.0 as a runtime dependency, the version of `exo4`. Its lock keeps the versions of D29 and allows Python `>=3.14.7, <3.15`, and `.python-version` holds 3.14.7 | `artifacts.load` refuses a model saved with other runtime versions, so the page must not move them. |
| D51 | The page is started with `streamlit run` on `127.0.0.1:8502`, without a Compose service | Port 8501 is the default of the dashboard, and the page that unpickles the model stays off the network. |

## Open Points

No point is open. Each earlier point was resolved by its owner task.
