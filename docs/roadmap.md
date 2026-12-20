# Project Roadmap

[![Detailed project Gantt showing 26 tasks across M1–M8 and illustrative dependency steps 00–10. As of 20 December 2026, milestones M1 and M2 with tasks M1.1 to M1.3 and M2.1 to M2.4 are complete, as are tasks M3.1 to M3.3, M4.1 to M4.4, M5.1 to M5.3, M6.1 to M6.3, M8.1 to M8.3, and the optional tasks M7.1 and M7.2. The other optional extensions and three transversal activities remain on the roadmap.](diagrams/roadmap-gantt.svg)](diagrams/roadmap-gantt.svg)

[Editable Excalidraw source](diagrams/roadmap-gantt.excalidraw).

The chart shows the earliest dependency sequence using equal illustrative steps. Each task occupies one step, and the delivery diamond marks completion of M8.3. The task tables below are authoritative for prerequisites.

Overlapping bars identify work that dependencies allow to proceed in parallel. This is not a capacity-balanced schedule for two people, and equal bar lengths do not represent equal effort. Step numbers are neither dates nor duration estimates. Optional tasks remain outside the required delivery path.

T1 and T2 span foundations through completion of final acceptance in M8.1. T3 continues through delivery preparation. These bands describe ongoing activities, rather than additional prerequisites that must finish before every task.

Build a reproducible pipeline using yellow taxi records for **May, June, and July 2026**.

The tasks below provide a basis for allocation between both collaborators. Each task has a stable ID, an expected output, and explicit prerequisites. A prerequisite's accepted output must be available before the dependent task can be completed. Planned dates, effort estimates, and owners remain unset.

As of **20 December 2026**, **M1, M2, M4, M5, M6, M8, tasks M3.1 to M3.3, and the optional
tasks M7.1 and M7.2 are complete**.
M2 covers source identification, local retrieval, RustFS publication, and direct retrieval.
M3.1 defines the cleaned data contract, and M3.2 applies it to the raw files in Spark.
M3.3 publishes the accepted rows as cleaned Parquet.
M4.1 defines the business questions and the dimensional model of the warehouse, M4.2
creates its tables and reference data in PostgreSQL, M4.3 loads the accepted rows into
its fact table, and M4.4 answers the twelve business questions with read-only queries.
M4 covers tasks M4.1 to M4.4.
M5.1 selects the dashboard indicators from the cleaned Parquet, M5.2 connects the
dashboard to the warehouse with certified, read-only reads, and M5.3 shows the indicators
with charts and filters. M5 covers tasks M5.1 to M5.3.
M6.1 defines the target, the inputs, and the evaluation protocol of the fare estimate,
M6.2 trains, compares, and tests the models as it requires, and M6.3 saves the tested model and
estimates the fare of one request with it. M6 covers tasks M6.1 to M6.3.
M7.1 schedules the direct retrieval, the warehouse scripts, and the validation job with both
branches in one Airflow DAG.
M7.2 estimates one request with the versioned model on an optional interactive page.
M8.1 reproduces the complete workflow on the three months and accepts it.
M8.2 consolidates the results, the dashboard screenshots, and the limits in the final report.
M8.3 prepares the repository, the source ZIP, and the Teams deposit of the submission.
Completion labels in the Gantt record this status without changing its dependency steps.
Other tasks remain uncompleted.

## Milestones

### M1. Project Foundations — Complete

| ID | Task / expected output | Depends on | Status |
|---|---|---|---|
| M1.1 | Establish development tools and verify Scala, UV, and Marimo setup | None | Complete |
| M1.2 | Define architecture, component responsibilities, and interfaces | None | Complete |
| M1.3 | Prepare and verify RustFS, Spark, and PostgreSQL | M1.1, M1.2 | Complete |

M1.1 is complete. The [Scala toolchain](scala-toolchain.md) and
[Python toolchain](python-toolchain.md) provide pinned terminal workflows and
verified smoke checks, including Marimo execution. Python checks also pass in
fresh environments without changing either lockfile.

M1.2 is complete. The [architecture](architecture.md) defines component
responsibilities, data flow, interfaces, configuration, and design decisions.

M1.3 was verified locally on **21 September 2026**, using Docker Desktop with
Docker Engine **29.7.2** on macOS ARM64 with Linux containers. The tested versions were
PostgreSQL **18.6**, RustFS **1.0.0**, Spark **4.2.0**, Scala **2.13.18**, and
Java **21.0.11** inside the Spark containers.

- PostgreSQL accepted the configured password, rejected an incorrect password,
    and retained a disposable record across a container restart.
- Two Spark workers registered with 2 cores and 2 GB each. The master and both
    workers resolved and connected to RustFS, PostgreSQL, and the Spark master.
- A job on `spark://spark-master:7077` used the mounted `spark-defaults.conf` to
    write and read Parquet through S3A in a temporary `m1-smoke-<unique-id>` bucket.
    It returned **10 rows with a sum of 45**. The test bucket, objects, and database
    fixture were removed afterward.

All five project services were running at the end of verification. A temporary
Compose override changed only this project's RustFS container name to avoid a
collision with an unrelated stopped container. The `rustfs` service name and
network endpoint stayed unchanged. Credentials were kept in an ignored local
`.env` with owner-only permissions.

The production bucket and source objects were outside M1.3 verification.
They were subsequently created and verified in M2.3 on 22 September 2026. Warehouse tables and Spark JDBC integration belong to later tasks.

### M2. Data Retrieval — Exercise 1 — Complete

| ID | Task / expected output | Depends on | Status |
|---|---|---|---|
| M2.1 | Identify the three monthly files, dictionaries, and lookup data | None | Complete |
| M2.2 | Implement local retrieval of the selected Parquet files | M1.1, M2.1 | Complete |
| M2.3 | Upload local trip files and reference snapshots to RustFS and verify availability | M2.2, M1.3 | Complete |
| M2.4 | Automate direct retrieval into RustFS with repeatable execution | M2.3 | Complete |

M2.1 source identification is complete. The [source catalog](data-sources.md)
records successful availability checks for all three monthly files and verified
local snapshots of the dictionary and zone lookup.

**M2.2 is complete.** The [local retrieval command](../exo1_data_retrieval/README.md)
downloaded and fully decoded all three files on **21 September 2026** using
Spark **4.2.0** with `local[2]`, Scala **2.13.18**, JDK **21.0.12**, and sbt
**2.0.9** on macOS ARM64. It verified 4,090,836 May rows, 3,837,248 June rows,
and 3,530,109 July rows. The source catalog records actual bytes, SHA-256,
retrieval times, schemas, and the additional `request_source` column in June
and July. No cleaning or schema harmonization was performed.

The upgrade was verified on **22 September 2026**. All **20 Scala tests** passed
twice in fresh sbt processes, covering HTTP failure, retry, timeout, interruption,
corrupt-column, reuse, refresh, and positional command validation. Both
`retrieve` and `runMain` fully reread the accepted files using `local[2]` without
downloading them again. Independent checksum checks confirmed unchanged
Parquet files and sidecars, including modification times. Existing downloads
without matching metadata require explicit refresh.

**M2.3 is complete.** On **22 September 2026**, the
[publication workflow](../exo1_data_retrieval/docs/publication.md) created
`nyc-taxi` and published the three original trip files and the unchanged M2.1
reference snapshot. Remote SHA-256 checks and full Spark reads passed for
**11,458,193 rows**, with unchanged monthly schemas. Trip sidecars, the reference
descriptor, and immutable publication receipts preserve provenance separately
from raw files.

All **31 ordinary tests** passed twice in fresh sbt processes. All **3 explicit
RustFS tests** passed, including conditional single and multipart creation,
competing writers, abort cleanup, and remote corrupt-column rejection. Both
command entry points verified the real files. Independent hashing confirmed
unchanged local files and remote accepted objects on reuse, with one new receipt.
The [source catalog](data-sources.md#verified-rustfs-publication--m23) records
receipt keys, actual versions, platform, and limitations. RustFS 1.0.0 remains
running for this project. Other project services were not started for M2.3.

**M2.4 is complete.** On **5 December 2026**, the
[direct retrieval command](../exo1_data_retrieval/docs/direct-retrieval.md)
streamed all three trip files from TLC into an empty bucket. It ran from a module
copy without any `data/` directory. Each object matched its pinned size, SHA-256,
schemas, and row count, for **11,458,193 rows**. A rerun with TLC unreachable
reused all three objects and added one receipt. A run against `nyc-taxi` reused
the M2.3 objects, and its only change was one new receipt. An interrupted
transfer exited with status 130 and left no object or pending multipart upload.
`spark-submit` ran the same command on the Compose cluster, where both workers
decoded the objects through S3A.

All **70 ordinary tests** and all **8 explicit RustFS tests** passed. The
[source catalog](data-sources.md#verified-direct-retrieval--m24) records receipt
keys, versions, and limitations. M3.2 also depended on the M3.1 data contract,
which was accepted on **6 December 2026**. The trip files staged in `data/raw/`
remain ignored by Git, while the repository versions the reference snapshot of
`data/reference/`. Other operating systems have not been tested.

### M3. Data Validation and Cleaning — Exercise 2, Branch 1

| ID | Task / expected output | Depends on |
|---|---|---|
| M3.1 | Define the shared data contract and cleaning rules | M1.2, M2.1 |
| M3.2 | Implement shared validation and cleaning in Spark | M3.1, M2.3 |
| M3.3 | Publish cleaned historical Parquet files for prediction | M3.2 |

**M3.1 is complete.** Version 1 of the [cleaned data contract](cleaned-data-contract.md)
was accepted on **6 December 2026**. It defines the published row, field rules,
quality flags, row outcome, and quarantine, with a measured baseline from a full
read-only profile of the **11,458,193 rows**.

**M3.2 is complete.** The [validation command](../exo2_data_ingestion/README.md), accepted
on **7 December 2026**, applies the contract once per month, writes rejected rows to
quarantine, and publishes a monthly summary. Runs with `local[2]` and on the Compose
cluster accepted all **11,458,193 rows**, rejected none, and raised exactly the flags that
the contract expected. The [source catalog](data-sources.md#verified-shared-validation--m32)
records the results, versions, and limitations.

**M3.3 is complete.** With `--publish-cleaned`, the same command writes the accepted rows
to RustFS as cleaned Parquet for branch 1, and certifies each month with a
[publication receipt](../exo2_data_ingestion/README.md#publication-receipt). It was verified
on **8 December 2026**. Runs with `local[2]` and on the Compose cluster published the same
**11,458,193 rows**, and an independent reader found the expected counts, flags, and
amounts. A replay of June left every object of May and July unchanged. The
[source catalog](data-sources.md#verified-cleaned-publication--m33) records the results,
versions, and limitations.

### M4. Warehouse and SQL Analytics — Exercises 3 and 2, Branch 2

| ID | Task / expected output | Depends on |
|---|---|---|
| M4.1 | Define business questions and the dimensional model | M1.2, M2.1 |
| M4.2 | Create warehouse tables, constraints, and reference data | M4.1, M1.3 |
| M4.3 | Implement warehouse ingestion from the shared validated data | M4.2, M3.2 |
| M4.4 | Implement analytical SQL queries and expected results | M4.3 |

**M4.1 is complete.** The [dimensional model](dimensional-model.md), accepted on
**8 December 2026**, defines twelve business questions and a snowflake model: one fact
table at the grain of an accepted trip, a zone dimension normalized into borough and
service zone, a generated calendar, and four dictionary code dimensions. It fixes the
join policy, the date and time policy, the logical schema, and the column mapping that
M4.2 and M4.3 implement.

**M4.2 is complete.** The [warehouse scripts](../exo3_sql_olap/README.md), accepted on
**8 December 2026**, create the schema `dw` of `nyc_taxi` with its nine tables and named
constraints, and insert the members of every dimension: 8 boroughs, 5 service zones, the
265 zones of the reference snapshot, 20 dictionary codes, and 92 calendar days. Both
scripts can run again on a loaded warehouse without changing an existing member or trip
row. A test run on a disposable database passed **123 checks**, and the local `nyc_taxi`
database holds the schema with an empty fact table.

**M4.3 is complete.** With `--load-warehouse`, the
[validation command](../exo2_data_ingestion/README.md#branch-2-warehouse-load), verified on
**10 December 2026**, maps the accepted rows of each month to `dw.fact_trip` in memory, in the
same Spark job as the quarantine and the cleaned Parquet. It replaces the rows of the
`source_month` and checks their count against the validation summary before the markers are
written. The load of the three months put **11,458,193 rows** into `nyc_taxi`, with 68 rows
without a date key and 271 flags on 271 trips, as the dimensional model predicts. Dimensions and
tables did not change.

**M4.4 is complete.** The [analytical queries](../exo3_sql_olap/README.md#analytical-queries),
verified on **13 December 2026**, answer BQ1 to BQ12 with one read-only SQL file each in
`exo3_sql_olap/queries/`, the interface I8 that M5.3 reads. A test run on a disposable
database passed **164 checks** on the query files, and the full suite **287 checks**. On
`nyc_taxi`, `check_results.sh` ran the twelve files in one `REPEATABLE READ, READ ONLY`
transaction ended by `ROLLBACK`, and **30 checks** matched the reference values of the load:
11,458,125 trips with a date key and 68 without, 271 flags, and the `total_amount` sum of each
file. The validation summaries were the same before and after. No index was added.

### M5. Dashboard — Exercise 4

| ID | Task / expected output | Depends on |
|---|---|---|
| M5.1 | Explore cleaned data in Marimo and select dashboard indicators | M3.3, M4.1 |
| M5.2 | Establish the dashboard's PostgreSQL connection and data access | M4.3 |
| M5.3 | Build charts and filters using the agreed indicators and queries | M5.1, M5.2, M4.4 |

**M5.1 is complete**. It explores the cleaned Parquet of M3.3 in a Marimo notebook, after the
[four reader checks](../exo2_data_ingestion/README.md#reading-a-cleaned-month), and selects the
[dashboard indicators](dashboard-indicators.md) for the business questions of M4.1.

**M5.2 is complete.** The [warehouse access](../exo4_dashboard/README.md#warehouse-access), verified
on **14 December 2026**, connects a Streamlit page to `dw` with psycopg 3, through the
[warehouse rule](../exo2_data_ingestion/README.md#branch-2-warehouse-load). Each read opens one
read-only session, certifies every month of `TAXI_MONTHS` with the first statement of one
`REPEATABLE READ, READ ONLY` transaction, runs the query files in the same snapshot, and requires
the same validation summaries afterwards. On `nyc_taxi`, it certified **4,090,836**, **3,837,248**,
and **3,530,109** trips, none missing a required date key, in about 1.4 seconds, and refused a
`DELETE`. On **15 December 2026**, with the M4.4 files merged, the access ran the twelve files of
`exo3_sql_olap/queries/` from its default directory in one certified snapshot, in about
64 seconds. `bq01` returned 11,458,125 trips with a date key and 68 without, whose pickup date
is outside the calendar, and `bq12` returned 271 flagged trips.

**M5.3 is complete.** The [charts and filters](../exo4_dashboard/README.md#charts-and-filters),
verified on **15 December 2026**, show the indicators K01 to K22 of the catalog in nine tabs, from
one certified read of the twelve M4.4 files, with seven global filters that select returned rows
and recompute no measure. The page keeps the read under the cache rule
[D20](architecture.md#decisions) and reads again when a summary or a query file changes. On
`nyc_taxi`, the first load took **65.807 seconds**, and a filter change took between **0.549 and
0.606 seconds** without a new read. The live tests matched the reference values of the catalog
and the expected results of M4.4: **4,090,823**, **3,837,239**, and **3,530,063** trips per pickup
month with 68 without a date key, and **4,090,836**, **3,837,248**, and **3,530,109** trips per
source file. On 16 December 2026, **308 tests** passed offline, and the **32 live tests** passed
with `-m live`.

### M6. Fare Prediction — Exercise 5

| ID | Task / expected output | Depends on |
|---|---|---|
| M6.1 | Define the prediction target, usable features, and evaluation method | M3.1 |
| M6.2 | Train a baseline, compare models, and record evaluation results | M6.1, M3.3 |
| M6.3 | Deliver inference scripts and saved model artifacts | M6.2 |

**M6.1 is complete.** The [prediction specification](prediction-specification.md), accepted on
**16 December 2026**, estimates the recorded `total_amount` at pickup from the local pickup
date and time, the pickup zone, the announced destination zone, and an optional passenger count. It
fixes the trips that enter the May training, June validation, and July test datasets, the
constant baselines, and RMSE as the only selection metric. It also orders the June decisions on
the passenger count, the trips with one end outside NYC, and the selection of one model.

**M6.2 is complete.** The [model evaluation](model-evaluation.md), recorded on
**16 December 2026**, reads the cleaned Parquet of M3.3 after the
[four reader checks](../exo2_data_ingestion/README.md#reading-a-cleaned-month), fits the constant
baselines and two candidates on May, and applies the June decisions. Neither candidate keeps the
passenger count, both directions with one end outside NYC stay disabled, and gradient boosting on
target-encoded zones is selected. Tested once on July, the frozen model serves
**3,487,800 trips** with an RMSE of **10.0389 USD**, above the 10 USD target, an MAE of
5.3536 USD, and an R² of 0.7633, against an RMSE of 20.6441 USD for the constant baseline. It
serves 0.9944 of the servable trips and 0.9922 of the eligible trips.

**M6.3 is complete.** With `--save-model`, the training script saves the model that the July test
scored as one ZIP archive with the pickled model and a manifest, and publishes it only after it
loads back with the same estimates. The repository versions it at
`exo5_ml_prediction_service/models/fare-v1.zip`. The
[inference script](../exo5_ml_prediction_service/README.md#inference), verified on
**18 December 2026**, loads it after checking its runtime versions and its digest, applies the
request rules of the specification to one JSON request, and returns an estimate of `total_amount`
in USD or the first of eight refusal reasons, without RustFS, PostgreSQL, or Spark. Loaded in a
new process, the saved model gave the same **3,487,800** July estimates as the model in memory.
Applied to the 3,515,364 eligible July trips, the request rules served the same trips and refused
**27,564**, as the [model evaluation](model-evaluation.md#july-test) records. Training and
inference use Python scripts.

### M7. Optional Extensions

| ID | Task / expected output | Depends on |
|---|---|---|
| M7.1 | Optionally orchestrate retrieval and both ingestion branches | M2.4, M3.3, M4.3 |
| M7.2 | Optionally build an interactive prediction interface | M6.3 |
| M7.3 | Optionally document metadata and lineage with DataHub | M3.3, M4.3 |

M7.1 covers optional exercise 6 using Airflow or Argo Workflows. M7.2 can use Streamlit. Each extension is independent and remains secondary to the required exercises.

**M7.1 is complete.** The [orchestration guide](../exo6_orchestration/README.md), verified on
**19 December 2026**, runs the Airflow DAG `nyc_taxi_integration` in an optional Docker Compose
service. Its three tasks run in order: the direct retrieval of M2.4, the warehouse scripts of
M4.2, and one validation job with `--publish-cleaned` and `--load-warehouse`, which covers M3.3
and M4.3. The commands are those of the exercise guides, and no exercise changed. The DAG runs
monthly without catchup, paused at creation, with one run and one task at a time and no retry.
Three runs on the Compose cluster loaded **4,090,836**, **3,837,248**, and **3,530,109** trips for
May, June, and July, and the replays reused the raw objects without a TLC request and added no
duplicate. A run without the exercise 1 jar failed in its first task and started no other
task. The Airflow UI and the Spark master UI show each run, and the
[architecture](architecture.md#decisions) records the decisions D36 to D45.

**M7.2 is complete.** The [interactive page](../exo5_ml_prediction_service/README.md#interactive-page),
verified on **20 December 2026**, estimates one request from a Streamlit form at
`127.0.0.1:8502` with the versioned model `exo5_ml_prediction_service/models/fare-v1.zip`, without
RustFS, PostgreSQL, Spark, or network. It passes the four request fields to the inference code of
M6.3 and shows the estimate rounded to the cent, **98.36 USD** for the internal example as
`predict.py` prints it, or the refusal reason without an amount. It shows the candidate and the July
scores of the manifest, with an RMSE of 10.0389 USD, above the 10 USD target. It has no upload and
no path field, and an unusable archive shows an error without an amount. The
[architecture](architecture.md#decisions) records the decisions D46 to D51.

### M8. Final Delivery

| ID | Task / expected output | Depends on |
|---|---|---|
| M8.1 | Reproduce and accept the complete workflow across all three months | M2.4, M3.3, M4.4, M5.3, M6.3 |
| M8.2 | Consolidate the final report, screenshots, results, and limitations | M8.1 |
| M8.3 | Prepare the GitHub, source ZIP, and Teams submission package | M8.2 |

**M8.1 is complete.** The [workflow acceptance](workflow-acceptance.md), verified on
**19 December 2026**, reproduced the complete workflow from an export of commit `eb8cbf5`, on a
new Compose stack with empty volumes. Retrieval, validation with both branches, the warehouse
queries, the dashboard, training, and inference passed on the three months, and retrieval and the
Spark job gave the same results on the Compose cluster. The warehouse held **11,458,193 rows**
after every run, and a replay of June changed only the objects and rows of June. Branch 1 and
branch 2 agreed in 132 comparisons, and each of the interfaces I1 to I11 was exercised. A rerun
on commit `60b0eff`, which holds the fixes of this delivery, replayed June with `local[2]` without
a memory error and found the 11,458,193 rows of both branches equal row by row. The July RMSE
stays **10.0389 USD**, above the 10 USD target, and the M8.2 report presents the miss as a
limitation. The acceptance found no blocking or major defect, and it
records two minor findings, two observations, and this open point.

**M8.2 is complete.** The [final report](report/report.pdf), verified on **20 December 2026**,
describes the five required exercises in seven sections, from data retrieval to fare prediction.
It presents the architecture, the choices of each exercise, dashboard screenshots, the measured
results, and the limits. It keeps RMSE as the metric and presents the July RMSE of
**10.0389 USD**, above the 10 USD target, as a limitation. Its three appendices hold more
dashboard views, the evaluation protocol, and the two optional extensions M7.1 and M7.2.

**M8.3 is complete.** The [submission package](submission.md), verified on **20 December 2026**,
defines the public repository, the source ZIP, and the deposit of the report on Teams, with an
email. An archive of the M8.3 branch held the 350 tracked files and no `.env`, trip data, or
build output, and, extracted alone, passed the ordinary suites of the six modules. The submitted
ZIP is built with `git archive` from the tag `submission` of the merge commit. The tag, this
ZIP, and both deposits follow the merge, before 06:00 on 21 December 2026.

## Transversal Activities

These activities run alongside the milestones rather than forming a final development phase.

### T1. Integration

**Related milestones: M1–M7, consolidated in M8.1.**

Agree on interfaces during foundations and verify connections as their inputs and outputs become available. Check retrieval into shared validation, both ingestion branches, warehouse access from the dashboard, and cleaned Parquet access from prediction. Consolidate these checks during the complete workflow demonstration in M8.1.

### T2. Testing & Quality

**Related milestones: M1–M7, final acceptance in M8.1.**

Establish testing tools during foundations and validate each deliverable within its task. Check ingestion rules, processing behavior, SQL results, dashboard consistency, and training/inference inputs. Evaluate prediction against the assignment target of RMSE below 10, or justify an alternative metric in the report. Complete final acceptance in M8.1.

### T3. Documentation & Reproducibility

**Related milestones: M1–M8.**

Maintain setup instructions, execution commands, code documentation, diagrams, and technical decisions throughout development. Collect evidence and screenshots as each task is completed. Consolidate these materials into the report and submission package in M8.2–M8.3.

## Sequencing and Completion

- Milestone numbers group work. They do not impose complete sequential execution.
- Cleaning can begin after the initial RustFS upload in M2.3. It does not depend on direct retrieval in M2.4.
- Warehouse modeling in M4.1 can begin before cleaning implementation finishes.
- Both ingestion branches use shared validation from M3.2. Warehouse loading requires the schema from M4.2, but does not wait for the Parquet export in M3.3.
- Dashboard and prediction tasks can proceed independently once their respective inputs are available.
- Optional extensions do not block required delivery. Any extension included in the submission must also be verified and documented before delivery.

A task is complete when its expected output exists, relevant checks pass, affected connections work, and necessary documentation is updated. Dependent tasks rely on that accepted output. A milestone is complete when its tasks and relevant transversal activities are satisfied.

For later work allocation, consider parallel opportunities such as development setup and architecture, retrieval automation and cleaning, warehouse modeling and validation, or dashboard and prediction development. Agree on shared interfaces and handoff outputs before dividing the work. These opportunities do not assign either collaborator or assume their availability.
