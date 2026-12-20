# End-to-End Workflow Acceptance

This document records roadmap task [M8.1](roadmap.md#m8-final-delivery). It gives the commands
that reproduce the complete workflow on the May, June, and July 2026 files, in the order they ran,
with the expected and the measured result of each step. Each command comes from the guide of its
module, which explains its settings and its failures.

The acceptance ran on **19 December 2026**, on an export of commit
`eb8cbf57f20f44220a45415f7cddfb9035c6e61d`, the merge of pull request 41 into `main`. The export
held 316 files and nothing from a working copy. The host was an Apple M3 Max with 14 cores and
36 GB of memory, under macOS 26.5 ARM64, with Docker Engine 29.7.2 and Docker Compose 5.5.0. It
ran JDK 21.0.6, sbt 2.0.9, UV 0.12.17, CPython 3.14.7, and scalafmt 3.11.5. The images gave
RustFS 1.0.0, PostgreSQL 18.6, and Spark 4.2.0 with Scala 2.13.18 and Java 21.0.11.

The five services started in a new Compose project, with new empty volumes and a new network.
A local override bound their ports to 127.0.0.1, and `.env` was a copy of `.env.example` with a
random `PG_PASSWORD`. The existing volumes of the project were never mounted. The acceptance shows
that each exercise runs on the published output of the previous one, that a replay duplicates
nothing, that both branches of the Spark job hold the same rows, and that the Spark cluster gives
the results of the host. It found no blocking or major defect. The July RMSE stays above the
target of the assignment, as finding [F5](#findings) records.

[![End-to-end workflow acceptance in four blocks. 1. Retrieval in exercise 1. retrieve copies the TLC files to data/raw and upload publishes them to nyc_raw, while retrieveDirect streams them from TLC to nyc_raw on the host and on the Spark cluster, and the three buckets hold identical bytes. 2. One Spark job in exercises 2 and 3. The exercise 3 scripts create the warehouse, the shared validation reads nyc_raw and the zone lookup, branch 1 writes nyc_cleaned with its receipt, branch 2 loads dw.fact_trip, and rejected rows go to the quarantine, 0 rows for these three months, with 11,458,193 rows accepted. 3. Consumers. The dashboard reads the warehouse read-only through twelve queries and shows 22 indicators, and the prediction trains on the cleaned Parquet, saves the model, and answers offline. 4. Acceptance checks. A replay adds no duplicate, the two branches are equal, the cluster equals the host, and the July RMSE of 10.0389 USD stays above the target.](diagrams/m8-1-workflow-acceptance.svg)](diagrams/m8-1-workflow-acceptance.svg)

[Editable Excalidraw source](diagrams/m8-1-workflow-acceptance.excalidraw).

## Prerequisites

- JDK 21 through `JAVA_HOME`, sbt 2.0.9, and scalafmt 3.11.5
    ([Scala toolchain](scala-toolchain.md)).
- UV 0.12.17 with CPython 3.14.7 ([Python toolchain](python-toolchain.md)).
- Docker with Docker Compose, and `.env` copied from `.env.example` with `PG_PASSWORD` set
    ([setup](../README.md#setup)).
- HTTPS access to the TLC download host, from the host and from the `spark-master` container.
- The dictionary PDF and the zone lookup CSV of snapshot `20260919T204934Z` in
    `data/reference/tlc/20260919T204934Z/`, with the SHA-256 of the
    [source catalog](data-sources.md#reference-snapshot). A clone of the accepted commits did
    not hold them, and the repository now versions them.

## Suites Without Services

The ordinary suites ran in fresh environments. They use no service. Inside each Scala module:

```bash
sbt --batch 'compile; testFull; shutdown'
scalafmt --check
```

`./exo3_sql_olap/tests/runner_test.sh` ran from the repository root. Inside each Python
project, with `marimo check` in `exo4_dashboard` only and `uv lock --check` in
`exo5_ml_prediction_service` only:

```bash
uv sync --locked
uv run --locked pytest
uv run --locked flake8 .
uv run --locked marimo check notebooks/cleaned_exploration.py notebooks/toolchain_smoke.py
uv lock --check
```

| Module | Check | Expected | Measured |
|---|---|---|---|
| exo1 | `testFull` | 70 tests pass | 70 passed, 0 failed |
| exo1 | `scalafmt --check` | No file to format | All 58 files formatted |
| exo2 | `testFull` | 180 tests pass | 180 passed, 0 failed |
| exo2 | `scalafmt --check` | No file to format | 1 of 89 files not formatted, finding [F2](#findings) |
| exo3 | `runner_test.sh` | `runner_test.sh: 12 cases passed` | The same line |
| exo4 | `pytest` | 308 tests pass, 32 live tests deselected | 308 passed, 32 deselected |
| exo4 | `flake8`, `marimo check` | No output, exit status 0 | No output, exit status 0 |
| exo5 | `pytest` | 482 tests pass, 4 live tests deselected | 482 passed, 4 deselected |
| exo5 | `flake8`, `uv lock --check` | No output, exit status 0 | No output, exit status 0 |

## Infrastructure

From the repository root, copy the template, set `PG_PASSWORD` in `.env`, and start the services:

```bash
cp .env.example .env
docker compose up -d
```

RustFS, PostgreSQL, the Spark master, and two workers with 2 cores and 2 GB each started. The
containers receive the cluster profile of the [configuration](architecture.md#configuration), and
the host commands below read the local profile.

## Exercise 1. Retrieval

The [retrieval guide](../exo1_data_retrieval/README.md#run), the
[publication guide](../exo1_data_retrieval/docs/publication.md#prerequisites-and-run), and the
[direct retrieval guide](../exo1_data_retrieval/docs/direct-retrieval.md#prerequisites-and-run)
give the host commands. Steps 1 to 6 ran from an empty `data/raw` and an empty bucket
`nyc-taxi`. Steps 2 and 4 repeat the command before them:

```bash
cd exo1_data_retrieval
sbt shutdown
export TAXI_MONTHS='2026-05,2026-06,2026-07'
export RAW_DIR='data/raw'
export SPARK_MASTER='local[2]'
export S3_ENDPOINT='http://localhost:9000'
export S3_BUCKET='nyc-taxi'
sbt --batch 'retrieve; shutdown'
sbt --batch 'upload; shutdown'
sbt --batch 'retrieveDirect; shutdown'
export S3_BUCKET='<empty-bucket>'
sbt --batch 'retrieveDirect; shutdown'
```

Before step 3, the reference PDF and CSV were copied from a kept staging, and their SHA-256 was
checked against the catalog. The
[cluster profile](../exo1_data_retrieval/docs/direct-retrieval.md#cluster-profile) gives steps 7
and 8, from the repository root. Step 8 repeats `spark-submit` before the jar is removed:

```bash
(cd exo1_data_retrieval && sbt --batch 'package; shutdown')
cp -L exo1_data_retrieval/target/out/jvm/scala-2.13.18/ex01_data_retrieval/ex01_data_retrieval_2.13-0.1.0-SNAPSHOT.jar /tmp/exo1.jar
docker compose cp /tmp/exo1.jar spark-master:/tmp/exo1.jar
docker compose exec -T -e S3_BUCKET=<empty-bucket> spark-master /opt/spark/bin/spark-submit \
    --master spark://spark-master:7077 --deploy-mode client \
    --class nyctaxi.cli.RetrieveDirect /tmp/exo1.jar
docker compose exec -T -u root spark-master rm -f /tmp/exo1.jar
```

The two integration suites of the last two rows below then ran inside `exo1_data_retrieval`.

| Step | Command and target | Expected | Measured | Time |
|---|---|---|---|---|
| 1 | `retrieve` into an empty `data/raw` | Each month downloaded, fully decoded, and promoted with its sidecar | 3 months `downloaded and fully verified`, 69,699,174, 65,465,637, and 61,685,033 bytes, 4,090,836, 3,837,248, and 3,530,109 rows, SHA-256 equal to the catalog | 29 s |
| 2 | `retrieve` again | Reuse without an HTTP request | 3 months `reused and fully verified`, files, sidecars, and modification times unchanged | 11 s |
| 3 | `upload` into the empty bucket `nyc-taxi` | 3 trip files and 2 reference files created and verified, then a receipt | 5 of 5 sources `uploaded`, remote SHA-256 verified, rows fully decoded, 10 objects | 14 s |
| 4 | `upload` again | Reuse and one new receipt | 5 of 5 `reused`, one new receipt under `publications/`, nothing else changed | 13 s |
| 5 | `retrieveDirect` on the host against `nyc-taxi` | Objects of `upload` reused without a TLC request | 3 months `reused`, one receipt under `direct-runs/` | 13 s |
| 6 | `retrieveDirect` on the host into an empty bucket | Files streamed from TLC, no local file | 3 months `downloaded`, no local file | 26 s |
| 7 | `spark-submit` on the cluster into an empty bucket | Files streamed by the driver and decoded by the workers | 3 months `downloaded`, master `spark://spark-master:7077`, 4 cores on two workers, endpoint `http://rustfs:9000` in the receipt | 25 s after the 774 MB of jars were resolved |
| 8 | The same `spark-submit` again | Reuse and one new receipt | 3 months `reused`, one new receipt | 12 s |
| Suite | `sbt --batch 'testOnly nyctaxi.shared.RustFsUploadIntegrationSpec; shutdown'` | 3 tests pass | 3 passed | |
| Suite | `sbt --batch 'testOnly nyctaxi.direct.DirectIntegrationSpec; shutdown'` | 5 tests pass | 5 passed | |

The raw objects of the three buckets hold the same bytes, with the SHA-256 of the catalog
(`9aa5a160…`, `f340c62a…`, `3260bb62…`). The first cluster submission failed with
`Failed to load class nyctaxi.cli.RetrieveDirect`, because the copied jar had mode 600 and
the container user `spark` could not read it. With a readable jar, the documented command passed
unchanged, as finding [F3](#findings) records. The integration suites left no bucket behind.

## Exercises 3 and 2. One Spark Job

Exercise 3 creates the warehouse before branch 2 loads it. From the repository root, as the
[warehouse guide](../exo3_sql_olap/README.md#prerequisites-and-run) gives:

```bash
docker compose exec -T postgres sh -c 'psql -X -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < exo3_sql_olap/creation.sql
docker compose exec -T postgres sh -c 'psql -X -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < exo3_sql_olap/insertion.sql
./exo3_sql_olap/tests/run_tests.sh
```

The two scripts left nine tables, 265 zones, 92 dates, and 0 trips, as the warehouse guide
describes. `run_tests.sh` passed its 287 checks on a disposable database.

The [validation guide](../exo2_data_ingestion/README.md#prerequisites-and-run) gives runs A to C:

```bash
cd exo2_data_ingestion
sbt shutdown
export SPARK_MASTER='local[2]'
export PG_PASSWORD="$(sed -n 's/^PG_PASSWORD=//p' ../.env)"
sbt --batch 'validate 2026-05,2026-06,2026-07 --publish-cleaned --load-warehouse; shutdown'
sbt --batch 'validate 2026-06 --publish-cleaned --load-warehouse; shutdown'
```

Runs A and B used `SPARK_MASTER=local[*]`, loaded from `.env`, and run C used the export above.
The [cluster profile](../exo2_data_ingestion/README.md#cluster-profile) gives run D:

```bash
(cd exo2_data_ingestion && sbt --batch 'package; shutdown')
cp -L exo2_data_ingestion/target/out/jvm/scala-2.13.18/exo2_data_ingestion/exo2_data_ingestion_2.13-0.1.0-SNAPSHOT.jar /tmp/exo2.jar
docker compose cp /tmp/exo2.jar spark-master:/tmp/exo2.jar
docker compose exec -T spark-master /opt/spark/bin/spark-submit \
    --master spark://spark-master:7077 --deploy-mode client \
    --packages org.apache.spark:spark-hadoop-cloud_2.13:4.2.0,org.postgresql:postgresql:42.7.15 \
    --class nyctaxi.cli.Validate /tmp/exo2.jar --publish-cleaned --load-warehouse
docker compose exec -T -u root spark-master rm -f /tmp/exo2.jar
```

| Run | Where and master | Expected | Measured | Time |
|---|---|---|---|---|
| A | Host, three months, `SPARK_MASTER=local[*]` from `.env.example` at that commit | 3 of 3 months `OK`, rows read equal to rows accepted, `fact_trip rows` equal to them | 3 of 3 months `OK`, read and accepted 4,090,836, 3,837,248, and 3,530,109, rejected 0, `fact_trip rows` equal | 390 s |
| B | Host, June replay with `local[*]`, twice | June `OK` | `FAILED`, exit status 1, `SparkOutOfMemoryError: [UNABLE_TO_ACQUIRE_MEMORY] Unable to acquire 262144 bytes of memory, got 140625` in a hash aggregation. No object and no warehouse row changed, finding [F1](#findings) | 27 s each |
| C | Host, June replay with `local[2]`, as the guide exports it | June `OK`, other months untouched | `OK`, 3,837,248 rows | 186 s |
| D | Cluster, three months, `spark-submit` with `--packages` | 3 of 3 months `OK`, same rows as on the host | 3 of 3 months `OK`, same counts, 4 cores on two workers | 328 s |
| Suite | `sbt --batch 'testOnly nyctaxi.validation.ValidationIntegrationSpec; shutdown'` | 6 tests pass | 6 passed | |
| Suite | `sbt --batch 'testOnly nyctaxi.validation.RealDataBaselineSpec; shutdown'` | 3 tests pass | 3 passed | |
| Suite | `sbt --batch 'testOnly nyctaxi.warehouse.WarehouseIntegrationSpec; shutdown'` | 8 tests pass | 8 passed | |

The three explicit suites ran after run D, inside `exo2_data_ingestion`, as its
[guide](../exo2_data_ingestion/README.md#tests-and-verified-platform) gives them.

Each replay was checked with an order-independent checksum of every row of `dw.fact_trip`,
computed in PostgreSQL with and without `trip_id`, and of every row of the eight dimension
tables. [`verification/checksums.sql`](verification/checksums.sql) holds the query, which ran
from the repository root after runs A, C, and D:

```bash
docker compose exec -T postgres sh -c 'psql -X -q -A -t -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < docs/verification/checksums.sql
```

It prints one line per source month, with its rows, its lowest and highest `trip_id`, its
content checksum without `trip_id`, and its checksum with `trip_id`, then one line with the
checksum of each dimension table. Two outputs with the same counts and the same content
checksums hold the same rows, unless two different sets of rows give the same sum of 64-bit row
hashes.

After run C, June held the same 3,837,248 rows with the same content checksum and new `trip_id`
values, from 11,458,194 to 15,295,441. May and July kept their `trip_id` values and their content,
and the eight dimension tables did not change. In RustFS only objects of June changed, which were
its cleaned files, 5 replaced by 2, its quarantine file, its summary, and its receipt.

After run D, each month held the same row count and the same content checksum as after run A. The
dimensions did not change, and no raw object, reference object, or exercise 1 receipt changed. The
bucket `nyc-taxi` held 33 objects after run C and after run D. The number of cleaned files of a
month depends on the master, 5 with `local[*]`, 2 with `local[2]`, and 4 on the cluster, and the
receipt records them, as finding [F4](#findings) notes.

## Warehouse Checks

After run A and after run D, the
[query check](../exo3_sql_olap/README.md#tests-and-verified-platform) ran from the repository root:

```bash
./exo3_sql_olap/tests/check_results.sh
```

Both runs printed `results_test.sql: 30 checks passed`, and the summaries did not change. The
warehouse always held 11,458,193 rows. Its values below equal the
[expected results](../exo3_sql_olap/README.md#expected-results) of the twelve queries.

| Measure | 2026-05 | 2026-06 | 2026-07 | Total |
|---|---:|---:|---:|---:|
| Rows of `dw.fact_trip` | 4,090,836 | 3,837,248 | 3,530,109 | 11,458,193 |
| Rows without a date key | 13 | 16 | 39 | 68 |
| Sum of `total_amount` in USD | 124,709,721.43 | 117,093,902.13 | 106,056,209.55 | 347,859,833.11 |

## Branch 1 Against Branch 2

For each source month, the certified cleaned Parquet, read with the reader of `exo4_dashboard`,
was compared with `dw.fact_trip` in a read-only session. The 132 comparisons, 44 per month, found
0 differences. They covered the sum and non-NULL count of the ten amounts, of five codes, of the
passenger count, and of the distance, then the rows, the flagged rows (78, 85, 108), the flag
occurrences, and the non-NULL count of `request_source` and of `store_and_fwd_flag`. They also
covered the first and last pickup and drop-off, and the trips and summed `total_amount` of each
pickup day and pickup zone. These 7,548, 7,137, and 7,463 groups, 22,148 in all, were equal to the
cent. On the warehouse side, each code comes from its key or its `_unrecognized` column, and no
`_unrecognized` column holds a value in these three months.

[`verification/branches.py`](verification/branches.py) makes these comparisons. It ran inside
`exo4_dashboard`, with the services running:

```bash
set -a; . ../.env; set +a
PYTHONPATH="$PWD" uv run --locked python ../docs/verification/branches.py
```

It prints one line per month, then `checks 132 failed 0`, and exits with status 1 when a
comparison differs.

## Rerun on the Published Branch

On 19 December 2026, the whole workflow was repeated on a fresh stack using an export of
`60b0eff1f94591e38741dfeddf57d1c8771500db`. `.env` was a copy of `.env.example` with only
`PG_PASSWORD` changed. It was loaded in the shell, so both local ingestion runs used `local[2]`.

Every step of this document ran again. They are the suites without services, the eight steps
of exercise 1 with a new download of the three months from the TLC, the exercise 3 scripts and
their checks, the three-month load, the June replay, and the cluster load of exercise 2, the
explicit suites, the warehouse checks, the 132 branch comparisons, the dashboard page with its
22 indicators, the training with `--save-model`, the offline inference, and the refusals. Each
gave the result recorded in its section, with two differences that the fixes explain.
`scalafmt --check` passed in both modules, and the host wrote 2 cleaned files per month with
`local[2]`.

The three-month load took 527 s. The June replay took 182 s without a memory error or additional
rows. The cluster load took 314 s. The monthly content checksums of `dw.fact_trip` without
`trip_id` and the checksums of all eight dimensions matched across both environments.

After the local June replay and again after the cluster load,
[`verification/rows.py`](verification/rows.py) compared the two branches by `source_month`. It
ran inside `exo4_dashboard`, with the services running:

```bash
set -a; . ../.env; set +a
PYTHONPATH="$PWD" uv run --locked python ../docs/verification/rows.py
```

Each coded value was reconstructed from its key or its `_unrecognized` column. Both datasets
were sorted on the 23 published columns other than `source_month`, and every row was compared.
All 11,458,193 rows matched, including duplicates. The script prints one line per month that
ends with `EQUAL` or `DIFFERENT`, then `months that differ 0`, and exits with status 1 when a
month differs. It exports each month to a temporary CSV file, in the directory given as an
optional argument, and holds both branches in memory, 5.6 GB at its peak on this host.

On a disposable copy of the warehouse, one July tip was increased by 0.01 USD. The comparison
exited with status 1 and reported exactly one difference in `tip_amount`.

## Dashboard

Inside `exo4_dashboard`, with the services running, the commands of the
[dashboard guide](../exo4_dashboard/README.md#running-the-dashboard) ran, and the page was then
opened in a headless browser at a width of 1440 px:

```bash
set -a; . ../.env; set +a
uv run --locked pytest -m live
uv run --locked marimo export html notebooks/cleaned_exploration.py -o build/cleaned_exploration.html
uv run --locked streamlit run dashboard.py --server.headless true
```

| Check | Expected | Measured |
|---|---|---|
| `pytest -m live` | 32 live tests pass against the indicator catalog and the M4.4 results | 32 passed in 95.46 s |
| Marimo export | Exit status 0, or 1 on a reconciliation difference | Exit status 0 |
| Page | Every month certified, then K01 to K22 in nine tabs | `All 3 months are certified`, with 4,090,836, 3,837,248, and 3,530,109 accepted rows and trips and 0 trips missing a required date key. Nine tabs, the 22 indicators in their documented tabs, seven global filters, and no error element. K22 was shown 47.7 s after a cold load |
| Filters | A filter selects returned rows | Without `2026-06` in the pickup month filter, the K01 line breaks between 31 May and 1 July and K02 shows two bars. With only `2026-05` in the source file filter, K22 shows `No row` because the May file has no `request_source` column, and K21 keeps the May rows |
| Session | The read closes its connection | No session named `nyc-taxi-dashboard` remained after the dashboard was stopped |

## Prediction

Inside `exo5_ml_prediction_service`, as the
[prediction service guide](../exo5_ml_prediction_service/README.md#running-the-evaluation) gives:

```bash
uv run --locked pytest -m live
uv run --locked python train.py --save-model
```

`train.py --save-model` ended with exit status 0 in 92 s, with 3.67 GB of peak memory, and printed:

```text
Selected gradient_boosting, passenger count not kept, directions enabled: none.
July: 3487800 served trips, RMSE 10.0389, MAE 5.3536, R2 0.7633.
Report written to build/m6-2-evaluation.json in 91 s.
Model written to build/fare-v1.zip.
```

With every service stopped, the two
[inference](../exo5_ml_prediction_service/README.md#inference) examples ran on the versioned
archive, then again with `--model build/fare-v1.zip`:

```bash
uv run --locked python predict.py --input examples/internal.json
uv run --locked python predict.py --input examples/refused.json --model models/fare-v1.zip
```

| Check | Expected | Measured |
|---|---|---|
| `pytest -m live` | 4 live tests pass | 4 passed in 113.26 s |
| Report | The same as the M6.2 report apart from `runDate` and `runSeconds` | Equal to the reference report of 17 December in every other field |
| Versioned archive | Unchanged, because the run did not name its path | `models/fare-v1.zip` kept SHA-256 `e97716fe936e3c372c95f45a69cad0c49249fa6acdf57c904c2cbe2661fb90d3` |
| New `model.pkl` | The model that July scored | Byte for byte the one saved on 18 December on this host (`fe26b4af…`). It differs from the versioned `model.pkl` by one byte, the thread count that scikit-learn records, 14 here and 8 on the machine that saved the versioned archive |
| July estimates | The estimates of the model that July scored | The new, the versioned, and the 18 December archives gave the same 3,487,800 estimates, with a largest absolute difference of 0.0 USD. The recomputed RMSE 10.038894038935744 and MAE 5.3535984314270495 equal the manifest |
| Request rules on July | 3,487,800 served and 27,564 refused among 3,515,364 eligible trips | The same counts, with one negative estimate, -2.1249694901131213 |
| `predict.py` | The two results of the inference guide, exit status 0 | `{"status": "estimated", "estimate_usd": 98.36, "reason": null}` and `{"status": "refused", "estimate_usd": null, "reason": "outbound_disabled"}` from both archives, exit status 0 |

### RMSE Target

The assignment asks for an RMSE below 10 USD. The July RMSE is 10.0389 USD, above this target.
Nothing was tuned, and the [model evaluation](model-evaluation.md#july-test) records the test.
The workflow therefore does not meet this target, as finding [F5](#findings) records.
[T2](roadmap.md#t2-testing--quality) accepts another metric only when the report justifies it. The
M8.2 report keeps RMSE and presents the miss as a limitation.

## Refusals

These refusals were checked on disposable buckets and a disposable database.

| Case | Observed |
|---|---|
| `retrieveDirect 2026-07` on a bucket whose July key holds the May bytes | Exit status 1, `FAILED Remote size conflict: nyc_raw/yellow_tripdata_2026-07.parquet`, object not replaced, no receipt |
| `validate 2026-07 --publish-cleaned` on that object | Exit status 1, `BLOCKED 2026-07 differs from schema variant B: request_source string missing`, bucket unchanged |
| `validate 2026-07 --publish-cleaned` on a bucket without the zone lookup | Exit status 1, `BLOCKED Zone lookup rejected: missing nyc_reference/tlc/20260919T204934Z/taxi_zone_lookup.csv` |
| Cleaned month without its publication receipt | Both readers, of exo4 and exo5, refuse the month. `train.py` exits with status 1 in 1 s, with no report and no model |
| One cleaned file removed from a certified month | Reader refusal `2026-06 is not usable` |
| Summary and receipt that disagree on the accepted rows | Both readers refuse with `2026-07 is not usable` |
| Copy of the warehouse missing one July trip | Dashboard read refused with `dw.fact_trip holds 3530108 rows of 2026-07, not the 3530109 accepted rows of its summary. Replay the month with --load-warehouse` |
| Wrong `PG_PASSWORD` | Dashboard read refused with a connection error, with no password in the message |
| Model archive absent, or with one flipped byte | `predict.py` exit status 1, `cannot load the model` |
| Request with an unknown field | `predict.py` exit status 2, `not a request: a request has no field 'tip'` |
| Request without destination, request to zone 264 | Exit status 0, refused with `missing_zone_key` and `zone_264` |

After the three altered objects were restored, the three months of the disposable bucket were
certified again. The disposable database was dropped, and `nyc_taxi` kept its 11,458,193 rows.

## Stop

From the repository root, as the [setup](../README.md#setup) gives:

```bash
docker compose down
```

With every service stopped, `train.py` exited with status 1 and wrote no report, the dashboard
read was refused, and `predict.py` answered as above. `docker compose down` keeps the volumes.
The acceptance stack was then removed, and the Docker inventory was the same as before the run.

## Interfaces

At least one step exercised each interface of the [architecture](architecture.md#interfaces).

| ID | Producer to consumer | Exercised by |
|---|---|---|
| I1 | TLC to `exo1` | Steps 1, 6, and 7 of [exercise 1](#exercise-1-retrieval), SHA-256 equal to the catalog |
| I2 | `exo1` to local disk | Steps 1 and 2, files, sidecars, and modification times unchanged on reuse |
| I3 | `exo1` to RustFS | Steps 3 to 8, three buckets with the same bytes, and the size conflict of the [refusals](#refusals) |
| I4 | RustFS to `exo2` | Runs A to D, and the schema and lookup refusals |
| I5 | `exo2` branch 1 to RustFS | `--publish-cleaned` in runs A, C, and D, with summaries and receipts |
| I6 | `exo3` to PostgreSQL | `creation.sql`, `insertion.sql`, and `run_tests.sh` |
| I7 | `exo2` branch 2 to PostgreSQL | `--load-warehouse` in runs A, C, and D, the replay checksums, and the [branch comparison](#branch-1-against-branch-2) |
| I8 | PostgreSQL to `exo4` | `check_results.sh`, the live dashboard tests, the page, and the warehouse refusals |
| I9 | RustFS to `exo4` and `exo5` | The Marimo export, the branch comparison, `train.py`, and the reader refusals |
| I10 | `exo5` training to inference | `train.py --save-model`, `predict.py` offline, and the archive refusals |
| I11 | Reference staging to RustFS | Step 3, which published the PDF and the CSV, and the lookup that runs A to D read |

## Findings

| ID | Level | Finding | Change in this delivery |
|---|---|---|---|
| F1 | Minor | `.env.example` and the [configuration](architecture.md#configuration) gave `SPARK_MASTER=local[*]` as the local profile, while `exo2` defaults to `local[2]` and forks a 2 GB JVM. On 14 cores, run B failed twice out of two with `UNABLE_TO_ACQUIRE_MEMORY`, although run A had passed once with the same master. Nothing was written. The exo2 guide exports `local[2]`, which passed | `.env.example` and the configuration table give `local[2]`, and the [validation guide](../exo2_data_ingestion/README.md#prerequisites-and-run) describes the failure |
| F2 | Minor | Lines 34-35 of `exo2_data_ingestion/src/test/scala/nyctaxi/validation/ValidationWarehouseSpec.scala` were not formatted with scalafmt 3.11.5, so `scalafmt --check` failed in exo2 | The two lines are formatted, and `scalafmt --check` passes in exo2 |
| F3 | Observation | The cluster guides copy the jar with `cp -L` and `docker compose cp`. A jar that the container user cannot read fails with `Failed to load class`, with no hint at the cause | Both cluster guides state that the copied jar must be readable by the container user |
| F4 | Observation | The number of cleaned files of a month depends on the Spark master. Readers follow the receipt, so no reader is affected | None |
| F5 | Open | The July RMSE of 10.0389 USD misses the assignment target of an RMSE below 10 USD by 0.0389 USD. The acceptance reproduced the score of M6.2 and tuned nothing | None. The M8.2 report keeps the RMSE target of [T2](roadmap.md#t2-testing--quality) and presents the miss as a limitation |

## Not Covered

- The Windows and PowerShell commands did not run.
- The dashboard was checked in one browser, at one width.
- `retrieve --refresh` and the Ctrl-C paths were not replayed on real data. The ordinary and
    integration suites cover them.
- The reference PDF and CSV came from a kept staging. Their download from the TLC, which the
    [source catalog](data-sources.md#reference-snapshot) describes, was not repeated.
- The optional orchestration of M7.1 and the prediction interface of M7.2 are not covered,
    because neither `eb8cbf5` nor `60b0eff` holds them.
- Each duration was measured once per run, on one host, so the times hold for this host only.
