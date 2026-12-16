# Dashboard

Independent UV project for the dashboard and exploratory Marimo notebooks.
M1.1 provides development tools and a notebook smoke check. M5.1 adds the reader
of the cleaned months and the notebook that selects the dashboard indicators.
M5.2 adds the certified, read-only access to the warehouse and a Streamlit page
that checks every month. M5.3 adds the charts and filters of the indicators.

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
to a month written `YYYY-MM` and returns its publication receipt. The receipt
must list at least one file, each with a string `key` and a `bytes` size above 0,
and `rows.accepted` and `cleaned.rows` must be integers of at least 0. A month
without rows stays usable: its receipt lists one Parquet file with the schema and no
row, and `read_month` returns the requested columns without a row.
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
values, and profiles the business questions BQ1 to BQ12. A failed read stops it
with the exception of the reader. A reconciliation difference raises one
`ValueError` that lists every difference, and no profile runs. A profile value
that differs from its reference value raises `ValueError`. The export then ends
with exit status 1. The
[dashboard indicator catalog](../docs/dashboard-indicators.md) records the
indicators that it selects and their reference values. Exported HTML stays in
`build/`, which Git ignores.

On 15 December 2026, `pytest` passed 68 tests on local files: 63 of the reader,
3 of the notebook, and 2 of the toolchain. The export ended with exit status 0
after 16.14 seconds, with a maximum resident set size of 1.55 GB, and with exit
status 1 when `S3_BUCKET` named a missing bucket. The
[verification](../docs/dashboard-indicators.md#verification) of the catalog
records the versions and the reconciliation.

## Warehouse Access

[![M5.2 workflow. The environment gives the PG settings, PG_SCHEMA dw, the three TAXI_MONTHS, and the S3 settings through cleaned_months, with PG_PASSWORD required and never shown. warehouse_access.py refuses query files unless PG_SCHEMA is dw, reads the validation summaries of each month, then, in one short read-only session, runs BEGIN ISOLATION LEVEL REPEATABLE READ, READ ONLY, certifies the trips and missing required date keys of every source_month of dw.fact_trip with its first statement, a month without rows counting 0, prepares each trusted M4.4 query file, bq01 to bq12, as one statement, where PostgreSQL refuses several statements and any write to a warehouse table, and the reader rejects a result other than SELECT after it ran, ends with ROLLBACK, and requires the same summary bytes. dashboard.py shows the certified months, or st.error with the message of a WarehouseError and without the details of any other error, and the M5.3 dashboard reuses the Reading. Offline tests use a recorded fake connection, and live tests run on nyc_taxi.](../docs/diagrams/m5-2-dashboard-connection.svg)](../docs/diagrams/m5-2-dashboard-connection.svg)

[Editable Excalidraw source](../docs/diagrams/m5-2-dashboard-connection.excalidraw).

`warehouse_access.py` reads the warehouse `dw` of interface I8 of the
[architecture](../docs/architecture.md#interfaces) with psycopg 3 and never
writes. `from_environment()` returns the settings of the reads from `PG_HOST`,
`PG_PORT`, `PG_DATABASE`, `PG_USER`, `PG_PASSWORD`, `PG_SCHEMA`, and
`TAXI_MONTHS`, with the local defaults of the
[configuration](../docs/architecture.md#configuration), and the RustFS
filesystem and bucket of `cleaned_months.from_environment()`. `PG_PASSWORD` has
no default, and no `.env` file is loaded. A missing or blank `PG_PASSWORD`, a
`PG_PORT` that is not an integer between 1 and 65535, a `TAXI_MONTHS` that is
not a list of distinct months written `YYYY-MM`, or an `S3_ENDPOINT` that is not
an http or https URL with a host raises `WarehouseError` before any connection.
Its message names the variable and never repeats the value, which the URL
parser of Python quotes for some invalid endpoints. The password appears in no
representation and in no message.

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
    trips and the trips missing a required date key, whose pickup date
    `dw.dim_date` holds but whose `pickup_date_key` is NULL, with the
    predicate of the load check. A trip whose pickup date is outside the
    calendar has no date key and is not counted. PostgreSQL takes the snapshot
    of the transaction at this statement.
4. The months of the table must be exactly the months of `TAXI_MONTHS`. Each
    month must hold the `rows.accepted` trips of its summary, none of them
    missing a required date key. The first statement returns no row for a
    month without trips, which counts 0 trips and 0 missing keys, as the
    query of the warehouse rule returns. A month whose summary accepts 0 rows
    is then certified, and an absent month with accepted rows fails.
5. The requested query files run in the same transaction, which then ends with
    `ROLLBACK`.
6. The summaries are read again and must hold the same bytes, `completedAt`
    included. Otherwise every result is discarded.

The result is a `Reading`. Its `months` hold one `CertifiedMonth` per month,
with `accepted`, `trips`, `trips_without_date_key`, the trips missing a
required date key, and `completed_at`, the `completedAt` of the summary. Its
`results` map each query file to a `QueryResult` with the column names and the
rows that psycopg returns:
`numeric` values stay `decimal.Decimal` and dates stay `datetime.date`, without
rounding. Each read opens and closes its own connection. No connection is shared
between Streamlit sessions or cached.

`summary(warehouse, month)` reads the validation summary of one month without a
database connection and applies the checks of `read`: the summary must name
the month in `sourceMonth`, and hold an integer `rows.accepted` and a text
`completedAt`. It returns `(accepted, completed_at)`, and raises
`WarehouseError` otherwise. The dashboard builds the key of a kept read with it.

A query file is requested by its name, `bqNN_<topic>.sql` with lowercase
letters, digits, and underscores, and is read from `exo3_sql_olap/queries/` at
the repository root, whatever the working directory. Another name, a path, or a
repeated name raises `ValueError` before any connection. Tests pass another
`directory`, except one that runs the twelve M4.4 files of the default directory
on the recorded fake connection. The M4.4 files name the schema `dw` in their
text, so a read that requests query files while `PG_SCHEMA` is not `dw` also
raises `ValueError` before any connection, whether the `Warehouse` comes from
`from_environment()` or is built directly. A read without query files
certifies the months of `PG_SCHEMA`, which it quotes as an identifier.

The query files are trusted inputs: the reviewed files of M4.4 in the
repository. The read guards against a mistake in them, not against hostile
SQL, with two kinds of checks:

- PostgreSQL refuses some statements before or while it runs them. Without
    parameters, psycopg 3 sends a text that holds several statements as one
    query and runs all of them, so each file runs as a prepared statement, and
    PostgreSQL refuses to prepare more than one statement. The transaction and
    the session are read-only, so PostgreSQL refuses, with
    `psycopg.errors.ReadOnlySqlTransaction`, every statement that would change
    a warehouse table or the schema: an `INSERT`, `UPDATE`, `DELETE`,
    `MERGE`, or `COPY FROM`, a `TRUNCATE`, any `CREATE`, `ALTER`, or
    `DROP`, and a `GRANT` or `REVOKE`, also when a function that a `SELECT`
    calls runs it. A read-only transaction does not refuse every statement
    with an effect: a `COMMIT` ends the transaction, a `SET` changes a
    setting of the session, and a function can act outside the tables, for
    example with an advisory lock.
- The reader checks each result after PostgreSQL has executed the statement:
    the statement must return columns with the command tag `SELECT`. A
    `COMMIT`, a `SET`, an `EXPLAIN`, or a file without statement fails this
    check, but PostgreSQL has already executed it, and a `COMMIT` has already
    ended the transaction. The reader then raises `WarehouseError`, runs no
    other statement, discards every result, and closes the connection, which
    also ends the settings and the locks of the session.

A missing summary or query file raises `FileNotFoundError`. Another failure of
the data lake, such as an unreachable endpoint or refused credentials, raises
the `OSError` of PyArrow, whose message can name the endpoint, the bucket, and
the key. The database raises `psycopg.Error`, such as
`psycopg.errors.ReadOnlySqlTransaction` for a write to a warehouse table. A
failed check raises `WarehouseError`, a subclass of `ValueError` whose message
is written for the user, holds no message of another library, and names no
host, user, password, endpoint, bucket, or key, with one message per cause:

| Cause | Remedy in the message |
|---|---|
| `dw.fact_trip` holds rows of a month that `TAXI_MONTHS` does not list | List every loaded month in `TAXI_MONTHS` |
| The rows of a month differ from `rows.accepted` of its summary, a month absent from `dw.fact_trip` counting 0 | Replay the month with `--load-warehouse` |
| Rows of a month miss a required date key: `dw.dim_date` holds their pickup date | Replay the month with `--load-warehouse` |
| A summary is incomplete or describes another month | None |
| Query files are requested while `PG_SCHEMA` is not `dw` | Run them with `PG_SCHEMA` `dw` |
| A query file ran a statement other than one `SELECT`, which PostgreSQL has already executed | None |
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
its summary, its trips in the warehouse, its trips missing a required date key,
the completion time of its summary, and its status, once every month is
certified. A note below the table says that a trip whose pickup date is outside
the calendar has no date key and is not counted. Otherwise the page shows only
the cause of the failure: the message of a `WarehouseError`, or, for any other
error, its class and the settings to check, because the messages of psycopg,
PyArrow, and the standard library can name the host, the user, the endpoint,
the bucket, or a key. An invalid `S3_ENDPOINT` shows the message of
`from_environment()`, never the host that the URL parser quotes. The page then
shows the [charts and filters](#charts-and-filters) of the indicators.
Streamlit runs the page again at each interaction and reload, and each run
reuses the read while the summaries and the query files are unchanged.
`tests/test_dashboard.py` runs the page in `streamlit.testing.v1.AppTest` with
the read replaced. Streamlit puts the directory of `dashboard.py` on the
import path.

The tests of `tests/test_warehouse_live.py` carry the marker `live`, which
`uv run --locked pytest` excludes. With the services and the loaded months in
place, run from this directory:

```bash
set -a; . ../.env; set +a
uv run --locked pytest -m live
```

They read `nyc_taxi` and RustFS through the access, and fail when a setting or
a service is missing. They check the trips of the three months, that no trip
misses a required date key, that the twelve M4.4 files of the default directory
run in one certified snapshot with the totals of `bq01` and `bq12`, the
isolation level, the read-only transaction and session, and the application
name. They check that PostgreSQL refuses a `DELETE` on `dw.fact_trip` and a
file of two statements, and that it executes a `COMMIT`, a `COMMIT AND CHAIN`,
and a file without statement, whose result the reader then rejects. The
`DELETE` has the condition `false`, so it would remove no row even without
the read-only guard.

## Charts and Filters

[![M5.3 workflow. At each run, dashboard.py reads the validation summary of each configured month without a database connection, and the text of the twelve M4.4 query files, bq01 to bq12. st.cache_data keeps one Reading, keyed by host, port, database, user, and schema, by the month, accepted rows, and completedAt of each summary, and by each query text, without hashing the password or the filesystem. On a miss only, it calls warehouse_access.read with the twelve files, requires the certified months to equal the summaries of the key and the query texts to be unchanged, and runs indicators.check, which names the file and the column of a missing column or an unexpected grouping. A failed read is not cached. indicators.py, without Streamlit, selects the returned rows of K01 to K22 for the seven global filters, recomputes no measure, and builds tables in Decimal and charts in float with one row per mark, stacked only in K10 and K14. The page shows nine tabs of Altair charts and tables, or st.error without the details of a database or storage error and no indicator. A filter change runs no query file. 113 offline cases test indicators.py, 32 AppTest cases test the page, and 24 live cases compare the indicators with the reference values on nyc_taxi.](../docs/diagrams/m5-3-dashboard-charts.svg)](../docs/diagrams/m5-3-dashboard-charts.svg)

[Editable Excalidraw source](../docs/diagrams/m5-3-dashboard-charts.excalidraw).

Below the certification table, the page shows the indicators K01 to K22 of the
[dashboard indicators](../docs/dashboard-indicators.md#indicators) in nine tabs:

| Tab | Indicators |
|---|---|
| Activity | K01, K02, K03 |
| Zones | K04, K05, K06 |
| Flows | K07, K08 |
| Airports | K09, K10 |
| Amounts | K11, K12 |
| Payments and tips | K13, K14, K15 |
| Vendors and rate codes | K16, K17, K18 |
| Distributions | K19 |
| File quality | K20, K21, K22 |

Each indicator shows its identifier, its title, its query file, and its chart
form, then its charts, its notes, and the returned rows that it reads, as
tables. `indicators.py` imports no Streamlit. It maps each indicator to the
query file, the groupings, and the columns of its
[query rows](../docs/dashboard-indicators.md#query-rows-and-labels), and builds
its view. `dashboard.py` renders the views with Streamlit and Altair. After each
read, `indicators.check` requires every column and every `grouping` value
that the indicators and filters read, exactly one row for each count grouping
and for the `total` grouping of `bq05_airport_trips.sql`, even without
airport trips, and exactly one `source_month` row of `bq12_file_quality.sql`
for each certified month with accepted trips and for no other month. An airport
role or a flag of a file may return no row. A failed check raises
`WarehouseError` with the file and the column or the grouping. The page then
shows that cause and no indicator, and keeps no result, so the next run reads
again.

The indicators show the values that the files return and recompute none: no
share, mean, or sum, no `total_amount` from its components, no sum of the
pickup and drop-off rows of an airport, and no share renormalized after a
filter. Tables keep the `Decimal` values of psycopg, and a chart receives them
as `float`. Each chart has one row per mark and aggregates nothing, and only
K10 and K14 stack their bars. K04 shows, for each role, bars of the geographic
zones ranked by trips, and its tables list every geographic row. The zones
whose `is_geographic` is not true, 264 and 265 on `nyc_taxi`, appear only in
K06. K07 shows the first `zone_flow` rows in the order of the file, trips
descending, as a table, and no chart receives every `zone_flow` row. The line
of K01 breaks between two shown days that are not consecutive, such as around
an excluded pickup month, and its tooltip shows the date as the file returns
it. K20 lists every flag that a source file returns, shows 0 occurrences for a
selected file without that flag, and shows no row when no source file is
selected.

### Filters

The sidebar holds the seven
[global filters](../docs/dashboard-indicators.md#global-filters), one
multiselect each. Their options are the values of the returned rows, with the
names that the files return, `(missing)` and `(unrecognized)` included, and
every option is selected by default. A filter selects returned rows and
recomputes nothing. Below each filter, a caption names its column and the
indicators that it reaches. Each indicator says in a note which filters reach
which of its rows, and which filters do not reach it:

| Filter | Column | Indicators |
|---|---|---|
| Pickup month | `year_month` | K01, K02, K11, K14, K17, and the month rows of K19 |
| Source file | `source_month` | K20, K21, K22 |
| Pickup borough | `borough_name` | The borough rows of K12, K15, and K19 |
| Role | `grouping` of `bq03_zone_trips.sql`, `role` of `bq05_airport_trips.sql` | K04, K05, K06, K10, and the `airport_role` rows of K09 |
| Payment type | `payment_type` | K13, K14, K21 |
| Vendor | `vendor_id` | K16, K17 |
| Rate code | `ratecode_id` | K18 |

No global filter reaches K03, K07, or K08, and each of them says so. No filter
reaches the count rows beside a result, such as `without_date_key`. The role
filter keeps the `total` row of K09, which counts each eligible trip once. The
payment type filter keeps the shares of K14 as returned, so the stack of a
month reaches 1 only when every payment type with trips in that month is
selected.

Under Display, two sliders set the bars per role of K04, from 5 to 50 and 20 by
default, and the `zone_flow` rows of K07, from 5 to 50 and 10 by default. A
select box sets the amount of the charts of K11 and K12, `total_amount` by
default. These settings change only what is shown.

### Labels

Every indicator shows the labels of the catalog:

- the coverage beside each mean, ratio, and sum, and `incomplete` or
    `complete` beside each sum, from its `_incomplete` column;
- the `(missing)` and `(unrecognized)` groups, as returned;
- the trips of the count rows, such as `without_date_key`,
    `without_pickup_hour`, and `outside_source_months`, as counts in a note;
- a note for each coverage below 1 that a table shows as 1 at four decimals,
    such as `trip_duration_seconds_coverage` of 2026-06 in K19.

A trip missing a required date key, in the certification table, has a pickup
date that `dw.dim_date` holds and a NULL `pickup_date_key`. A trip without a
date key, in the `without_date_key` rows, has a pickup date outside the
calendar. The notes keep the two apart.

### Cache and Refresh

`read_indicators` keeps the `Reading` of one read with `st.cache_data`, under
the rule [D20](../docs/architecture.md#decisions). At each run, the page reads
the validation summary of each configured month with `warehouse_access.summary`,
without a database connection, and the text of each query file. The summaries
pass the checks of a read before the page looks up the kept result, so a
summary that names another month, omits `sourceMonth`, or holds a count or a
completion time of another type fails the run as it fails a read. The key of
the kept result holds:

- the target, host, port, database, user, and schema, because two databases
    can hold the same summaries;
- the month, `rows.accepted`, and `completedAt` of each summary;
- the text of each of the twelve query files.

The `Warehouse`, with the password and the filesystem, is not hashed. The
cache keeps one result, holds no connection, and caches no exception, so the
next run after a failed read reads again. On a miss, the page calls
`warehouse_access.read` once with the twelve files. The months that the read
certifies must equal the summaries of the key, and each query text must be the
same after the read, or the result is discarded and the page asks for a reload.
A filter, a display setting, a reload, or a new session with the same key
reuses the result: the run reads the summaries and the text of the query files
again to build the key, but executes no query. The kept `Reading` holds the certified
months and the rows, not a connection, and every session of the server shares
it.

A reused result comes from a read that certified every month in one snapshot,
under the rule [D19](../docs/architecture.md#decisions), and each summary still
holds the accepted rows and the completion time that the read certified. A run
of a month withdraws its summary first and writes it last, with a new
`completedAt`, so the page then reads again, and while the summary is absent it
shows the missing summary. A reused result does not detect a write to `dw`
outside branch 2, which [D6](../docs/architecture.md#decisions) excludes, or a
change of `dw.dim_date`, because the page runs no SQL until the key changes.

On 15 December 2026, on the measured machine and with the three months of
`nyc_taxi`, the first load of the page took 65.807 seconds, from the request
until the run ended with K22 shown. A change of the pickup month filter took
between 0.549 and 0.606 seconds, from the click to the last WebSocket message
of the run, over six changes. A new session that reused the read took between
0.844 and 0.975 seconds, from the request to the last message, over three
sessions. The durations were measured in headless Chrome.

### Screenshots

The screenshots show the page on `nyc_taxi` on 15 December 2026:
[Activity](../docs/screenshots/m5-3-activity.png) with the certification table,
[Zones](../docs/screenshots/m5-3-zones.png),
[Flows](../docs/screenshots/m5-3-flows.png),
[Airports](../docs/screenshots/m5-3-airports.png),
[Amounts](../docs/screenshots/m5-3-amounts.png),
[Payments and tips](../docs/screenshots/m5-3-payments-and-tips.png),
[Vendors and rate codes](../docs/screenshots/m5-3-vendors-and-rate-codes.png),
[Distributions](../docs/screenshots/m5-3-distributions.png),
[File quality](../docs/screenshots/m5-3-file-quality.png), and
[the filters](../docs/screenshots/m5-3-filters.png), with the pickup month
2026-05 only.

### Tests

`tests/test_indicators.py` checks `indicators.py` offline, on the results that
`tests/conftest.py` builds for the twelve files: the columns and groupings of
the catalog against the files of `exo3_sql_olap/queries/`, the filters, the
labels, one row per mark, the stacks, the rows of K07, the segments and dates
of K01, the 0 occurrences of K20 for the selected files, distinct tooltip
titles, and the errors of `check`, including a missing or repeated airport
total and a missing, repeated, or unexpected `source_month` row.
`tests/test_dashboard.py` runs the page in AppTest with `read` replaced and
the summaries in a temporary directory. It checks one read per load, no read on
a filter change, a new read when a summary changes, no kept result when a
summary changes during the read, the checks of a read on the summaries of a
kept result, no indicator and no cached result after a failed read or a
rejected result, then a new read, a certified month without accepted trips, the
line and tooltip of K01, each tab, and the behavior of the M5.2 page.

`tests/test_indicators_live.py` carries the marker `live`. It reads `nyc_taxi`
once and compares the indicators with the reference values of the catalog and
the [expected results](../exo3_sql_olap/README.md#expected-results) of M4.4,
through `Decimal.quantize`. A derived value is checked through the operation
that it states. A value that only the notebook measures is not compared, and a
pickup month and a source file keep their own counts.

On 16 December 2026, `uv run --locked pytest` passed 308 tests and deselected
the 32 live tests, which then passed with `-m live` in 132.66 seconds.
