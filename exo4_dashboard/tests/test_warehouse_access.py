"""Check the certified warehouse reads with a recorded fake connection."""

import dataclasses
from datetime import date
from decimal import Decimal
import json
from pathlib import Path
from types import SimpleNamespace

import psycopg
from psycopg import sql
import pyarrow.fs as pafs
import pytest

import cleaned_months
import warehouse_access

BUCKET = "nyc-taxi"
PASSWORD = "s3cret-pg-password"
ACCEPTED = {"2026-05": 4090836, "2026-06": 3837248, "2026-07": 3530109}
COMPLETED = {"2026-05": "2026-12-10T16:31:06Z",
             "2026-06": "2026-12-10T16:35:41Z",
             "2026-07": "2026-12-10T16:40:12Z"}
ENVIRONMENT = {"PG_PASSWORD": PASSWORD}
QUERY = "bq01_daily_monthly_trips.sql"
OTHER_QUERY = "bq12_file_quality.sql"
QUERY_TEXT = "SELECT full_date, trips FROM dw.trips;\n"
OTHER_TEXT = "WITH t AS (SELECT 1) SELECT share FROM t;\n"
ROWS = [(date(2026, 5, 1), Decimal("0.2565")),
        (date(2026, 5, 2), Decimal("124709721.43"))]
CERTIFICATION = warehouse_access.CERTIFICATION.format(
    schema=sql.Identifier("dw")).as_string(None)


def summary_path(root, month):
    """Return the local path of the summary of a month."""
    return root / BUCKET / cleaned_months.SUMMARY_KEY.format(month=month)


def publish(root, month):
    """Write the validation summary of a month."""
    path = summary_path(root, month)
    path.parent.mkdir(parents=True, exist_ok=True)
    accepted = ACCEPTED[month]
    path.write_text(json.dumps({
        "formatVersion": 1, "sourceMonth": month,
        "rows": {"read": accepted, "accepted": accepted, "rejected": 0},
        "completedAt": COMPLETED[month]}))


def rewrite(root, month, change):
    """Apply a change to the summary of a month."""
    path = summary_path(root, month)
    document = json.loads(path.read_text())
    change(document)
    path.write_text(json.dumps(document))


class FakeCursor:
    """Cursor that records each statement and answers from its connection."""

    def __init__(self, connection):
        self.connection = connection
        self.description = None
        self.statusmessage = None
        self.rows = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, query, prepare=None):
        if isinstance(query, sql.Composable):
            query = query.as_string(None)
        self.connection.statements.append((query, prepare))
        columns, rows, status = self.connection.answer(query)
        self.description = (None if columns is None else
                            [SimpleNamespace(name=c) for c in columns])
        self.rows = rows
        self.statusmessage = status
        return self

    def fetchall(self):
        return list(self.rows)


class FakeConnection:
    """Connection whose answers are set by each test."""

    def __init__(self):
        self.statements = []
        self.closed = False
        self.certification = CERTIFICATION
        self.counts = [(m, a, 0) for m, a in ACCEPTED.items()]
        self.answers = {
            QUERY_TEXT: (("full_date", "trips"), ROWS, "SELECT 2"),
            OTHER_TEXT: (("share",), [(Decimal("1"),)], "SELECT 1"),
        }
        self.before_answer = None

    def answer(self, query):
        if self.before_answer is not None:
            self.before_answer(query)
        if query == warehouse_access.BEGIN:
            return None, [], "BEGIN"
        if query == warehouse_access.END:
            return None, [], "ROLLBACK"
        if query == self.certification:
            return (("source_month", "trips", "trips_without_date_key"),
                    self.counts, f"SELECT {len(self.counts)}")
        return self.answers[query]

    def cursor(self):
        return FakeCursor(self)

    def close(self):
        self.closed = True


@pytest.fixture
def lake(tmp_path):
    """Publish the summaries of the three months in a local bucket."""
    for month in ACCEPTED:
        publish(tmp_path, month)
    return tmp_path


@pytest.fixture
def queries(tmp_path):
    """Write two query files in a directory of their own."""
    directory = tmp_path / "queries"
    directory.mkdir()
    (directory / QUERY).write_text(QUERY_TEXT)
    (directory / OTHER_QUERY).write_text(OTHER_TEXT)
    return directory


@pytest.fixture
def warehouse(lake):
    """Return the settings of the environment with the local bucket."""
    return dataclasses.replace(
        warehouse_access.from_environment(ENVIRONMENT),
        filesystem=pafs.SubTreeFileSystem(str(lake), pafs.LocalFileSystem()))


@pytest.fixture
def database(monkeypatch):
    """Replace the PostgreSQL connection by a recorded fake."""
    connection = FakeConnection()
    connection.connects = []

    def connect(**options):
        connection.connects.append(options)
        return connection

    monkeypatch.setattr(warehouse_access.psycopg, "connect", connect)
    return connection


def test_statements_run_in_one_read_only_snapshot(warehouse, queries,
                                                  database):
    warehouse_access.read(warehouse, [QUERY, OTHER_QUERY], queries)
    assert database.statements == [
        ("BEGIN ISOLATION LEVEL REPEATABLE READ, READ ONLY", None),
        (CERTIFICATION, None),
        (QUERY_TEXT, True),
        (OTHER_TEXT, True),
        ("ROLLBACK", None),
    ]
    assert database.closed
    assert database.connects == [{
        "host": "localhost", "port": 5432, "dbname": "nyc_taxi",
        "user": "nyc_taxi", "password": PASSWORD, "connect_timeout": 10,
        "application_name": "nyc-taxi-dashboard",
        "options": "-c default_transaction_read_only=on",
        "autocommit": True,
    }]


def test_certification_uses_the_load_predicate():
    assert CERTIFICATION == """SELECT source_month, count(trip_id) AS trips,
    count(*) FILTER (
        WHERE pickup_date_key IS NULL
            AND tpep_pickup_datetime::date IN (
                SELECT full_date FROM "dw".dim_date)
    ) AS trips_without_date_key
FROM "dw".fact_trip
GROUP BY source_month"""


def test_schema_is_quoted_as_an_identifier(warehouse, database):
    schema = 'dw"; DROP'
    database.certification = warehouse_access.CERTIFICATION.format(
        schema=sql.Identifier(schema)).as_string(None)
    warehouse_access.read(dataclasses.replace(warehouse, schema=schema))
    statement = database.statements[1][0]
    assert 'FROM "dw""; DROP".fact_trip' in statement
    assert 'FROM "dw""; DROP".dim_date' in statement


@pytest.mark.parametrize("schema", ["mart", "DW", "public"])
def test_queries_need_the_dw_schema(warehouse, queries, database, schema):
    settings = {field.name: getattr(warehouse, field.name)
                for field in dataclasses.fields(warehouse)}
    other = warehouse_access.Warehouse(**{**settings, "schema": schema})
    with pytest.raises(ValueError, match="run only when PG_SCHEMA is dw"):
        warehouse_access.read(other, [QUERY], queries)
    assert database.connects == []


def test_queries_need_the_dw_schema_of_the_environment(lake, queries,
                                                       database):
    warehouse = dataclasses.replace(
        warehouse_access.from_environment(
            {**ENVIRONMENT, "PG_SCHEMA": "mart"}),
        filesystem=pafs.SubTreeFileSystem(str(lake), pafs.LocalFileSystem()))
    with pytest.raises(ValueError, match="run only when PG_SCHEMA is dw"):
        warehouse_access.read(warehouse, [QUERY], queries)
    assert database.connects == []
    database.certification = warehouse_access.CERTIFICATION.format(
        schema=sql.Identifier("mart")).as_string(None)
    assert warehouse_access.read(warehouse).results == {}
    assert len(database.connects) == 1


def test_results_keep_exact_types(warehouse, queries, database):
    reading = warehouse_access.read(warehouse, [QUERY], queries)
    result = reading.results[QUERY]
    assert result.columns == ("full_date", "trips")
    assert result.rows == ROWS
    assert [type(v) for v in result.rows[1]] == [date, Decimal]
    assert str(result.rows[1][1]) == "124709721.43"


def test_months_carry_their_check_and_completion(warehouse, database):
    reading = warehouse_access.read(warehouse)
    assert reading.results == {}
    assert reading.months == tuple(
        warehouse_access.CertifiedMonth(m, a, a, 0, COMPLETED[m])
        for m, a in ACCEPTED.items())
    assert [s[0] for s in database.statements] == [
        warehouse_access.BEGIN, CERTIFICATION, warehouse_access.END]


def test_missing_summary(warehouse, lake, database):
    summary_path(lake, "2026-07").unlink()
    with pytest.raises(FileNotFoundError):
        warehouse_access.read(warehouse)
    assert database.connects == []


def test_missing_query_file(warehouse, queries, database):
    with pytest.raises(FileNotFoundError):
        warehouse_access.read(warehouse, ["bq05_airport_trips.sql"], queries)
    assert database.connects == []


@pytest.mark.parametrize("change, message", [
    (lambda d: d.update(sourceMonth="2026-05"), "another month"),
    (lambda d: d.pop("completedAt"), "incomplete"),
    (lambda d: d["rows"].update(accepted="3837248"), "incomplete"),
    (lambda d: d["rows"].update(accepted=True), "incomplete"),
    (lambda d: d.update(rows=None), "incomplete"),
], ids=["month", "completion", "text-count", "bool-count", "null-rows"])
def test_invalid_summary(warehouse, lake, database, change, message):
    rewrite(lake, "2026-06", change)
    with pytest.raises(ValueError, match=message):
        warehouse_access.read(warehouse)
    with pytest.raises(warehouse_access.WarehouseError, match=message):
        warehouse_access.summary(warehouse, "2026-06")
    assert database.connects == []


def test_summary_reads_one_month_without_a_connection(warehouse, lake,
                                                      database):
    assert warehouse_access.summary(warehouse, "2026-06") == (
        ACCEPTED["2026-06"], COMPLETED["2026-06"])
    assert database.connects == []


def failing_counts(database, case):
    """Change the counts of the fake fact table for a failure case."""
    counts = {m: [m, a, 0] for m, a in ACCEPTED.items()}
    if case == "count":
        counts["2026-06"][1] -= 1
    elif case == "duplicate":
        counts["2026-06"][1] *= 2
    elif case == "stale":
        counts["2026-07"][2] = 3
    elif case == "extra":
        counts["2026-08"] = ["2026-08", 12, 0]
    elif case == "absent":
        del counts["2026-07"]
    database.counts = [tuple(row) for row in counts.values()]


@pytest.mark.parametrize("case, message", [
    ("count", "holds 3837247 rows of 2026-06, not the 3837248 accepted rows"
              " of its summary. Replay the month with --load-warehouse"),
    ("duplicate", "holds 7674496 rows of 2026-06, not the 3837248"),
    ("stale", "3 rows of 2026-07 lack the key of a date that dw.dim_date "
              "holds. Replay the month with --load-warehouse"),
    ("extra", "dw.fact_trip holds rows of 2026-08, which TAXI_MONTHS does "
              "not list"),
    ("absent", "dw.fact_trip holds 0 rows of 2026-07, not the 3530109 "
               "accepted rows of its summary. Replay the month with "
               "--load-warehouse"),
])
def test_failed_certification_runs_no_query(warehouse, queries, database,
                                            case, message):
    failing_counts(database, case)
    with pytest.raises(ValueError) as raised:
        warehouse_access.read(warehouse, [QUERY], queries)
    assert message in str(raised.value)
    assert [s[0] for s in database.statements] == [
        warehouse_access.BEGIN, CERTIFICATION]
    assert database.closed


def test_month_outside_the_configuration(lake, database):
    environment = {**ENVIRONMENT, "TAXI_MONTHS": "2026-05,2026-06"}
    warehouse = dataclasses.replace(
        warehouse_access.from_environment(environment),
        filesystem=pafs.SubTreeFileSystem(str(lake), pafs.LocalFileSystem()))
    with pytest.raises(ValueError, match="rows of 2026-07, which TAXI_"):
        warehouse_access.read(warehouse)


@pytest.mark.parametrize("requested", [[], [QUERY]],
                         ids=["months-only", "queries"])
def test_month_without_accepted_rows_is_certified(warehouse, lake, queries,
                                                  database, requested):
    rewrite(lake, "2026-07", lambda d: d["rows"].update(read=0, accepted=0))
    database.counts = [(m, a, 0) for m, a in ACCEPTED.items()
                       if m != "2026-07"]
    reading = warehouse_access.read(warehouse, requested, queries)
    assert reading.months[-1] == warehouse_access.CertifiedMonth(
        "2026-07", 0, 0, 0, COMPLETED["2026-07"])
    assert list(reading.results) == requested
    assert [s[0] for s in database.statements] == [
        warehouse_access.BEGIN, CERTIFICATION,
        *[QUERY_TEXT] * len(requested), warehouse_access.END]


@pytest.mark.parametrize("requested", [[], [QUERY]],
                         ids=["months-only", "queries"])
@pytest.mark.parametrize("accepted, row, message", [
    (3530109, None, "dw.fact_trip holds 0 rows of 2026-07, not the 3530109 "
                    "accepted rows of its summary. Replay the month with "
                    "--load-warehouse"),
    (0, ("2026-07", 5, 0), "dw.fact_trip holds 5 rows of 2026-07, not the 0 "
                           "accepted rows of its summary"),
    (0, ("2026-08", 5, 0), "dw.fact_trip holds rows of 2026-08, which "
                           "TAXI_MONTHS does not list"),
], ids=["absent-with-accepted-rows", "rows-of-an-empty-summary",
        "other-month-beside-an-empty-one"])
def test_month_without_rows_needs_an_empty_summary(
        warehouse, lake, queries, database, requested, accepted, row,
        message):
    rewrite(lake, "2026-07",
            lambda d: d["rows"].update(read=accepted, accepted=accepted))
    database.counts = [(m, a, 0) for m, a in ACCEPTED.items()
                       if m != "2026-07"] + ([row] if row else [])
    with pytest.raises(warehouse_access.WarehouseError) as raised:
        warehouse_access.read(warehouse, requested, queries)
    assert message in str(raised.value)
    assert [s[0] for s in database.statements] == [
        warehouse_access.BEGIN, CERTIFICATION]
    assert database.closed


def test_summary_changed_during_the_read(warehouse, lake, queries, database):
    def replace_summary(query):
        if query == QUERY_TEXT:
            rewrite(lake, "2026-06",
                    lambda d: d.update(completedAt="2026-12-14T09:00:00Z"))

    database.before_answer = replace_summary
    with pytest.raises(ValueError, match="2026-06 changed during the read"):
        warehouse_access.read(warehouse, [QUERY], queries)
    assert database.statements[-1] == ("ROLLBACK", None)


def test_summary_withdrawn_during_the_read(warehouse, lake, queries,
                                           database):
    def withdraw_summary(query):
        if query == QUERY_TEXT:
            summary_path(lake, "2026-05").unlink()

    database.before_answer = withdraw_summary
    with pytest.raises(FileNotFoundError):
        warehouse_access.read(warehouse, [QUERY], queries)


@pytest.mark.parametrize("columns, status", [
    (None, "COMMIT"),
    (None, None),
    (None, "SET"),
    (("QUERY PLAN",), "EXPLAIN"),
], ids=["commit", "empty", "set", "explain"])
def test_query_file_must_be_one_select(warehouse, queries, database,
                                       columns, status):
    database.answers[QUERY_TEXT] = (columns, [], status)
    with pytest.raises(ValueError, match=f"{QUERY} is not one SELECT"):
        warehouse_access.read(warehouse, [QUERY, OTHER_QUERY], queries)
    assert [s[0] for s in database.statements] == [
        warehouse_access.BEGIN, CERTIFICATION, QUERY_TEXT]


def test_database_error_propagates(warehouse, queries, database):
    def refuse(query):
        if query == QUERY_TEXT:
            raise psycopg.errors.ReadOnlySqlTransaction(
                "cannot execute DELETE in a read-only transaction")

    database.before_answer = refuse
    with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
        warehouse_access.read(warehouse, [QUERY], queries)
    assert database.closed


@pytest.mark.parametrize("name", [
    "../bq01_daily_monthly_trips.sql", "queries/bq01_daily.sql",
    "/tmp/bq01_daily.sql", "bq01_daily.txt", "bq01_daily", "bq01_daily.SQL",
    "BQ01_daily.sql", "bq01_Daily.sql", "bq01.sql", "bq01_.sql",
    "bq1_daily.sql", "bq001_daily.sql", "bq01-daily.sql", "bq01_daily.sql\n",
    "bq01_daily.sql/", "", None,
])
def test_invalid_query_name(warehouse, database, name):
    with pytest.raises(ValueError, match="bqNN_<topic>.sql"):
        warehouse_access.read(warehouse, [name])
    assert database.connects == []


def test_query_requested_twice(warehouse, queries, database):
    with pytest.raises(ValueError, match="twice"):
        warehouse_access.read(warehouse, [QUERY, QUERY], queries)
    assert database.connects == []


def test_default_query_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    module = Path(warehouse_access.__file__).resolve()
    assert warehouse_access.QUERY_DIRECTORY.is_absolute()
    assert warehouse_access.QUERY_DIRECTORY == (
        module.parents[1] / "exo3_sql_olap" / "queries")


def test_the_m44_query_files_run_from_the_default_directory(
        warehouse, database):
    names = sorted(path.name for path in
                   warehouse_access.QUERY_DIRECTORY.glob("*.sql"))
    assert [name[:4] for name in names] == [
        f"bq{number:02d}" for number in range(1, 13)]
    texts = [(warehouse_access.QUERY_DIRECTORY / name).read_text(
        encoding="utf-8") for name in names]
    for text in texts:
        database.answers[text] = (("grouping",), [], "SELECT 0")
    assert list(warehouse_access.read(warehouse, names).results) == names
    assert [s[0] for s in database.statements[2:-1]] == texts


def test_settings_defaults(monkeypatch):
    for name in ("PG_HOST", "PG_PORT", "PG_DATABASE", "PG_USER",
                 "PG_SCHEMA", "TAXI_MONTHS", "S3_BUCKET"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("PG_PASSWORD", PASSWORD)
    warehouse = warehouse_access.from_environment()
    assert (warehouse.host, warehouse.port, warehouse.database,
            warehouse.user, warehouse.password, warehouse.schema) == (
        "localhost", 5432, "nyc_taxi", "nyc_taxi", PASSWORD, "dw")
    assert warehouse.months == ("2026-05", "2026-06", "2026-07")
    assert warehouse.bucket == "nyc-taxi"


def test_settings_from_the_environment():
    warehouse = warehouse_access.from_environment({
        "PG_HOST": "postgres", "PG_PORT": "6543", "PG_DATABASE": "other_db",
        "PG_USER": "reader", "PG_PASSWORD": PASSWORD, "PG_SCHEMA": "mart",
        "TAXI_MONTHS": " 2026-07 ,2026-05",
        "S3_ENDPOINT": "http://rustfs:9000", "S3_BUCKET": "other-bucket"})
    assert (warehouse.host, warehouse.port, warehouse.database,
            warehouse.user, warehouse.schema) == (
        "postgres", 6543, "other_db", "reader", "mart")
    assert warehouse.months == ("2026-07", "2026-05")
    assert warehouse.filesystem == cleaned_months.from_environment(
        {"S3_ENDPOINT": "http://rustfs:9000"})[0]
    assert warehouse.bucket == "other-bucket"


@pytest.mark.parametrize("environment", [
    {}, {"PG_PASSWORD": ""}, {"PG_PASSWORD": "  "},
], ids=["absent", "empty", "blank"])
def test_password_required_before_any_connection(environment, database):
    with pytest.raises(ValueError, match="PG_PASSWORD must be set"):
        warehouse_access.read(warehouse_access.from_environment(environment))
    assert database.connects == []


@pytest.mark.parametrize("port", [
    "abc", "", "0", "65536", "05432", " 5432", "5432 ", "+5432", "5_432",
    "5432.0", "٥٤٣٢",
])
def test_invalid_port(port):
    with pytest.raises(ValueError, match="PG_PORT must be an integer"):
        warehouse_access.from_environment({**ENVIRONMENT, "PG_PORT": port})


@pytest.mark.parametrize("months, message", [
    ("", "YYYY-MM"), ("2026-5", "YYYY-MM"), ("2026-05;2026-06", "YYYY-MM"),
    ("2026-05,", "YYYY-MM"), ("2026-05,2026-05", "twice"),
])
def test_invalid_months(months, message):
    with pytest.raises(ValueError, match=message):
        warehouse_access.from_environment(
            {**ENVIRONMENT, "TAXI_MONTHS": months})


@pytest.mark.parametrize("endpoint", [
    "http://[secret-host.invalid]:9000", "http://[secret-host.invalid",
    "ftp://secret-host.invalid:9000", "secret-host.invalid:9000",
], ids=["bracketed-name", "unclosed-bracket", "scheme", "no-scheme"])
def test_invalid_endpoint_is_not_repeated(endpoint):
    with pytest.raises(warehouse_access.WarehouseError) as raised:
        warehouse_access.from_environment(
            {**ENVIRONMENT, "S3_ENDPOINT": endpoint})
    assert str(raised.value) == (
        "S3_ENDPOINT must be an http or https URL with a host")


def test_password_is_absent_from_the_representation(warehouse):
    assert PASSWORD not in repr(warehouse)
    assert PASSWORD not in str(warehouse)


@pytest.mark.parametrize("case", [
    "count", "duplicate", "stale", "extra", "absent", "summary", "port",
    "months", "select", "changed", "schema",
])
def test_password_is_absent_from_every_error(warehouse, lake, queries,
                                             database, case):
    failing_counts(database, case)
    arguments = (warehouse, [QUERY], queries)
    if case == "summary":
        rewrite(lake, "2026-05", lambda d: d.pop("rows"))
    elif case == "port":
        arguments = None
        environment = {**ENVIRONMENT, "PG_PORT": PASSWORD}
    elif case == "months":
        arguments = None
        environment = {**ENVIRONMENT, "TAXI_MONTHS": PASSWORD}
    elif case == "select":
        database.answers[QUERY_TEXT] = (None, [], "COMMIT")
    elif case == "schema":
        arguments = (dataclasses.replace(warehouse, schema=PASSWORD),
                     [QUERY], queries)
    elif case == "changed":
        database.before_answer = lambda q: q == QUERY_TEXT and rewrite(
            lake, "2026-06", lambda d: d.update(completedAt="later"))
    with pytest.raises(warehouse_access.WarehouseError) as raised:
        if arguments is None:
            warehouse_access.from_environment(environment)
        else:
            warehouse_access.read(*arguments)
    chain = [raised.value, raised.value.__cause__, raised.value.__context__]
    for error in chain:
        assert PASSWORD not in str(error)
        assert PASSWORD not in repr(error)
