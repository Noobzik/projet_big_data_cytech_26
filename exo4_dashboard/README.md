# Dashboard

Independent UV project for the dashboard and exploratory Marimo notebooks.
M1.1 provides development tools and a notebook smoke check. M5.1 adds the reader
of the cleaned months and the notebook that selects the dashboard indicators.
M5.2 adds the certified, read-only access to the warehouse and a Streamlit page
that checks every month. The charts and filters of the dashboard belong to M5.3.

Use CPython 3.14.7 and UV 0.12.17. Follow the shared
[Python toolchain guide](../docs/python-toolchain.md) for installation,
verification, and dependency updates.

Run from this directory:

```bash
uv sync --locked
uv run --locked pytest
uv run --locked flake8 .
uv run --locked marimo check notebooks/cleaned_exploration.py notebooks/toolchain_smoke.py
uv run --locked marimo edit notebooks/toolchain_smoke.py
```

The notebook generates ten integers and displays their count and sum. It uses
this project's environment and lockfile, without separate notebook dependency
metadata. Use Marimo for future exploratory notebooks, in `notebooks/`.

## Reading a Cleaned Month

`cleaned_months.py` reads the cleaned Parquet of interface I9 of the
[architecture](../docs/architecture.md#interfaces) and never writes.
`certified(month, filesystem, bucket)` applies the
[four reader checks](../exo2_data_ingestion/README.md#reading-a-cleaned-month)
to a month written `YYYY-MM` and returns its publication receipt.
`read_month(month, filesystem, bucket, columns=None)` reads only the files that
the receipt lists, adds `source_month` from the partition path, applies the
checks again, and requires the same receipt. A missing marker raises
`FileNotFoundError`, and every other failure raises `ValueError`.
`from_environment()` returns the RustFS filesystem and bucket from `S3_ENDPOINT`,
`S3_ACCESS_KEY`, `S3_SECRET_KEY`, and `S3_BUCKET`, with the local defaults of
the [configuration](../docs/architecture.md#configuration). `pyproject.toml`
puts this directory on the import path of pytest and Marimo, so tests and
notebooks import the module as `cleaned_months`. The tests use local files only.

## Exploring the Cleaned Months

`notebooks/cleaned_exploration.py` needs RustFS and the three certified months.
Start RustFS from the repository root with `docker compose up -d rustfs`, then
run from this directory:

```bash
uv run --locked marimo edit notebooks/cleaned_exploration.py
uv run --locked marimo export html notebooks/cleaned_exploration.py -o build/cleaned_exploration.html
```

The notebook certifies the three months, reconciles their rows with recorded
values, and profiles the business questions BQ1 to BQ12. A failed check or a
different value stops it, and the export then fails. The
[dashboard indicator catalog](../docs/dashboard-indicators.md) records the
indicators that it selects and their reference values. Exported HTML stays in
`build/`, which Git ignores.

## Warehouse Access

[![M5.2 workflow. The environment gives the PG settings, PG_SCHEMA dw, the three TAXI_MONTHS, and the S3 settings through cleaned_months, with PG_PASSWORD required and never shown. warehouse_access.py reads the validation summaries of each month, then, in one short read-only session, runs BEGIN ISOLATION LEVEL REPEATABLE READ, READ ONLY, certifies the trips and missing date keys of every source_month of dw.fact_trip with its first statement, runs each M4.4 query file, bq01 to bq12, as one prepared SELECT, ends with ROLLBACK, and requires the same summary bytes. dashboard.py shows the certified months or st.error alone, and the M5.3 dashboard reuses the Reading. Offline tests use a recorded fake connection, and live tests run on nyc_taxi.](../docs/diagrams/m5-2-dashboard-connection.svg)](../docs/diagrams/m5-2-dashboard-connection.svg)

[Editable Excalidraw source](../docs/diagrams/m5-2-dashboard-connection.excalidraw).

`warehouse_access.py` reads the warehouse `dw` of interface I8 of the
[architecture](../docs/architecture.md#interfaces) with psycopg 3 and never
writes. `from_environment()` returns the settings of the reads from `PG_HOST`,
`PG_PORT`, `PG_DATABASE`, `PG_USER`, `PG_PASSWORD`, `PG_SCHEMA`, and
`TAXI_MONTHS`, with the local defaults of the
[configuration](../docs/architecture.md#configuration), and the RustFS
filesystem and bucket of `cleaned_months.from_environment()`. `PG_PASSWORD` has
no default, and no `.env` file is loaded. A missing or blank `PG_PASSWORD`, a
`PG_PORT` that is not an integer between 1 and 65535, or a `TAXI_MONTHS` that is
not a list of distinct months written `YYYY-MM` raises `ValueError` before any
connection. The password appears in no representation and in no message.

`read(warehouse, queries=(), directory=QUERY_DIRECTORY)` applies the
[warehouse rule](../exo2_data_ingestion/README.md#branch-2-warehouse-load) of
interface I7 to every month of `TAXI_MONTHS` at once, because the query files
read every row of `dw.fact_trip`:

1. It reads the validation summary of each month and keeps its bytes.
2. It opens one connection with a timeout of 10 seconds, the application name
    `nyc-taxi-dashboard`, and the session option
    `default_transaction_read_only=on`, then runs
    `BEGIN ISOLATION LEVEL REPEATABLE READ, READ ONLY`.
3. Its first statement counts, for each `source_month` of `dw.fact_trip`, the
    trips and the trips without the key of a date that `dw.dim_date` holds,
    with the predicate of the load check. PostgreSQL takes the snapshot of the
    transaction at this statement.
4. The months of the table must be exactly the months of `TAXI_MONTHS`. Each
    month must hold the `rows.accepted` trips of its summary, none of them
    without its date key.
5. The requested query files run in the same transaction, which then ends with
    `ROLLBACK`.
6. The summaries are read again and must hold the same bytes, `completedAt`
    included. Otherwise every result is discarded.

The result is a `Reading`. Its `months` hold one `CertifiedMonth` per month,
with `accepted`, `trips`, `trips_without_date_key`, and `completed_at`, the
`completedAt` of the summary. Its `results` map each query file to a
`QueryResult` with the column names and the rows that psycopg returns:
`numeric` values stay `decimal.Decimal` and dates stay `datetime.date`, without
rounding. Each read opens and closes its own connection. No connection is shared
between Streamlit sessions or cached.

A query file is requested by its name, `bqNN_<topic>.sql` with lowercase
letters, digits, and underscores, and is read from `exo3_sql_olap/queries/` at
the repository root, whatever the working directory. Another name, a path, or a
repeated name raises `ValueError` before any connection, and tests pass another
`directory`. Without parameters, psycopg 3 sends a text that holds several
statements as one query and runs all of them, so each file runs as a prepared
statement, which PostgreSQL refuses to create from more than one statement.
Its command tag must also be `SELECT`, so a file that holds `COMMIT`, another
command, or no statement fails. The transaction and the session refuse every
write. The M4.4 files name the schema `dw` in their text, so they do not
support another `PG_SCHEMA`. The certification quotes `PG_SCHEMA` as an
identifier.

A missing summary or query file raises `FileNotFoundError`, and the database
raises `psycopg.Error`, such as `psycopg.errors.ReadOnlySqlTransaction` for a
write. Every other failure raises `ValueError`, with one message per cause:

| Cause | Remedy in the message |
|---|---|
| `dw.fact_trip` holds rows of a month that `TAXI_MONTHS` does not list | List every loaded month in `TAXI_MONTHS` |
| `dw.fact_trip` holds no row of a configured month | Replay the month with `--load-warehouse` |
| The rows of a month differ from `rows.accepted` of its summary | Replay the month with `--load-warehouse` |
| Rows of a month lack the key of a date that `dw.dim_date` holds | Replay the month with `--load-warehouse` |
| A summary is incomplete or describes another month | None |
| A query file is not one `SELECT` statement | None |
| A summary changed during the read | None, and the results are discarded |

## Running the Dashboard

The page needs PostgreSQL and RustFS, with the three months loaded by
`validate --load-warehouse`. Start the services from the repository root with
`docker compose up -d postgres rustfs`, then run from this directory:

```bash
set -a; . ../.env; set +a
uv run --locked streamlit run dashboard.py
```

On a first run without `~/.streamlit/credentials.toml`, Streamlit asks for an
optional email address in the terminal. Press Enter to leave it empty, or add
`--server.headless true`, which skips the question and opens no browser.
Streamlit sends usage statistics when a browser opens the page, unless the
command adds `--browser.gatherUsageStats false`.

The page, at <http://localhost:8501>, shows for each month `rows.accepted` of
its summary, its trips in the warehouse, its trips without their date key, the
completion time of its summary, and its status, once every month is certified.
Otherwise it shows only the cause of the failure. It runs the certification and
no query file. Streamlit runs the page again at each interaction and reload, and
each run reads the three summaries twice and counts the rows of `dw.fact_trip`
once, which took about 1.4 seconds on the measured machine.
`tests/test_dashboard.py` runs the page in `streamlit.testing.v1.AppTest` with
the access replaced. Streamlit puts the directory of `dashboard.py` on the
import path.

The tests of `tests/test_warehouse_live.py` carry the marker `live`, which
`uv run --locked pytest` excludes. With the services and the loaded months in
place, run from this directory:

```bash
set -a; . ../.env; set +a
uv run --locked pytest -m live
```

They read `nyc_taxi` and RustFS through the access, and fail when a setting or
a service is missing. They check the trips of the three months, the absence of
trips without their date key, the isolation level, the read-only transaction and
session, and the application name, and that a `DELETE`, two statements, a
`COMMIT`, and a file without statement are refused. The `DELETE` has the
condition `false`, so it would remove no row even without the read-only guard.
