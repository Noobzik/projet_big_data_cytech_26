"""Check the certified reads on the loaded warehouse and RustFS.

These tests run only with ``-m live``, after ``set -a; . ../.env; set +a``.
A missing setting or service fails them. PostgreSQL refuses a write to a
warehouse table and a file of two statements before they change anything.
It executes a ``COMMIT`` or a file without statement, and the reader
rejects the result afterwards.
"""

import psycopg
import pytest

import warehouse_access

pytestmark = pytest.mark.live

TRIPS = {"2026-05": 4090836, "2026-06": 3837248, "2026-07": 3530109}


@pytest.fixture
def warehouse():
    """Return the settings of the process environment."""
    return warehouse_access.from_environment()


def rows(result, grouping):
    """Return the rows of one grouping as mappings of column to value."""
    return [dict(zip(result.columns, row)) for row in result.rows
            if row[result.columns.index("grouping")] == grouping]


def query(directory, name, text):
    """Write one query file and return its name."""
    (directory / name).write_text(text)
    return name


def test_the_three_months_are_certified(warehouse):
    reading = warehouse_access.read(warehouse)
    assert {m.month: m.trips for m in reading.months} == TRIPS
    assert {m.month: m.accepted for m in reading.months} == TRIPS
    assert [m.trips_without_date_key for m in reading.months] == [0, 0, 0]
    again = warehouse_access.read(warehouse)
    assert [m.completed_at for m in again.months] == [
        m.completed_at for m in reading.months]


def test_the_m44_query_files_run_in_the_certified_snapshot(warehouse):
    names = sorted(path.name for path in
                   warehouse_access.QUERY_DIRECTORY.glob("*.sql"))
    results = warehouse_access.read(warehouse, names).results
    assert list(results) == names
    daily = results["bq01_daily_monthly_trips.sql"]
    assert sum(r["trips"] for r in rows(daily, "month")) == 11458125
    assert [r["trips"] for r in rows(daily, "without_date_key")] == [68]
    quality = results["bq12_file_quality.sql"]
    assert sum(r["flagged_trips"]
               for r in rows(quality, "source_month")) == 271
    assert sum(r["flag_occurrences"]
               for r in rows(quality, "source_month_flag")) == 271


def test_the_transaction_is_repeatable_read_and_read_only(warehouse,
                                                          tmp_path):
    name = query(tmp_path, "bq90_transaction_settings.sql", """SELECT
    current_setting('transaction_isolation') AS isolation,
    current_setting('transaction_read_only') AS read_only,
    current_setting('default_transaction_read_only') AS session_read_only,
    current_setting('application_name') AS application;
""")
    result = warehouse_access.read(warehouse, [name], tmp_path).results[name]
    assert result.rows == [
        ("repeatable read", "on", "on", "nyc-taxi-dashboard")]


def test_postgresql_refuses_a_write_to_a_warehouse_table(warehouse,
                                                         tmp_path):
    name = query(tmp_path, "bq91_delete_nothing.sql",
                 "DELETE FROM dw.fact_trip WHERE false;\n")
    with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
        warehouse_access.read(warehouse, [name], tmp_path)


def test_postgresql_refuses_two_statements(warehouse, tmp_path):
    name = query(tmp_path, "bq92_two_statements.sql",
                 "SELECT 1;\nSELECT 2;\n")
    with pytest.raises(psycopg.errors.SyntaxError, match="multiple commands"):
        warehouse_access.read(warehouse, [name], tmp_path)


@pytest.mark.parametrize("text", [
    "COMMIT;\n", "COMMIT AND CHAIN;\n", "-- no statement\n",
], ids=["commit", "commit-and-chain", "empty"])
def test_the_reader_rejects_a_result_other_than_select(warehouse, tmp_path,
                                                       text):
    name = query(tmp_path, "bq93_not_a_select.sql", text)
    with pytest.raises(warehouse_access.WarehouseError,
                       match="is not one SELECT statement"):
        warehouse_access.read(warehouse, [name], tmp_path)
