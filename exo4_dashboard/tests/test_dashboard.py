"""Check the dashboard page with the warehouse access replaced."""

import json
from pathlib import Path

import psycopg
import pyarrow as pa
import pyarrow.fs as pafs
import pytest
from streamlit.testing.v1 import AppTest

import cleaned_months
import warehouse_access

PAGE = str(Path(__file__).resolve().parents[1] / "dashboard.py")
PASSWORD = "s3cret-pg-password"
SENSITIVE = "secret-host.internal:5432 user=secret-user"
DATABASE_ERROR = ("PostgreSQL refused the connection or the read ({}). Check "
                  "PG_HOST, PG_PORT, PG_DATABASE, PG_USER, and PG_PASSWORD, "
                  "and that PostgreSQL runs")
STORAGE_ERROR = ("the data lake cannot be read ({}). Check S3_ENDPOINT, "
                 "S3_ACCESS_KEY, and S3_SECRET_KEY, and that RustFS runs")
MONTHS = tuple(
    warehouse_access.CertifiedMonth(month, accepted, accepted, 0, completed)
    for month, accepted, completed in (
        ("2026-05", 4090836, "2026-12-10T16:31:06Z"),
        ("2026-06", 3837248, "2026-12-10T16:35:41Z"),
        ("2026-07", 3530109, "2026-12-10T16:40:12Z"),
    ))


@pytest.fixture
def settings(monkeypatch):
    """Replace the settings of the environment by a marker."""
    marker = object()
    monkeypatch.setattr(warehouse_access, "from_environment", lambda: marker)
    return marker


def test_certified_months_are_shown(settings, monkeypatch):
    requested = []

    def read(warehouse, queries=()):
        requested.append((warehouse, tuple(queries)))
        return warehouse_access.Reading(MONTHS, {})

    monkeypatch.setattr(warehouse_access, "read", read)
    page = AppTest.from_file(PAGE).run()
    assert not page.exception
    assert requested == [(settings, ())]
    assert [e.value for e in page.success] == ["All 3 months are certified."]
    assert len(page.error) == 0
    table = page.table[0].value
    assert table["Month"].tolist() == ["2026-05", "2026-06", "2026-07"]
    assert table["Accepted rows in the summary"].tolist() == [
        4090836, 3837248, 3530109]
    assert table["Trips in the warehouse"].tolist() == [
        4090836, 3837248, 3530109]
    assert table["Trips missing a required date key"].tolist() == [0, 0, 0]
    assert table["Summary completed at"].tolist() == [
        m.completed_at for m in MONTHS]
    assert table["Status"].tolist() == ["certified"] * 3
    assert [c.value for c in page.caption] == [
        "A trip misses a required date key when the calendar holds its "
        "pickup date and its pickup_date_key is NULL. A trip whose pickup "
        "date is outside the calendar has no date key and is not counted."]


def test_failure_shows_only_its_cause(settings, monkeypatch):
    cause = ("dw.fact_trip holds 3837247 rows of 2026-06, not the 3837248 "
             "accepted rows of its summary. Replay the month with "
             "--load-warehouse")

    def read(warehouse, queries=()):
        raise ValueError(cause)

    monkeypatch.setattr(warehouse_access, "read", read)
    page = AppTest.from_file(PAGE).run()
    assert not page.exception
    assert [e.value for e in page.error] == [
        f"The warehouse cannot be read: {cause}"]
    assert len(page.table) == 0
    assert len(page.dataframe) == 0
    assert len(page.success) == 0


@pytest.mark.parametrize("error, shown", [
    (psycopg.errors.UndefinedTable(
        f'relation "dw.fact_trip" does not exist at {SENSITIVE}'),
     DATABASE_ERROR.format("UndefinedTable")),
    (FileNotFoundError(f"Path does not exist '{SENSITIVE}/summary.json'"),
     "a validation summary does not exist (FileNotFoundError). Check "
     "S3_BUCKET and TAXI_MONTHS, and that each month is published"),
    (OSError(f"AWS Error ACCESS_DENIED at {SENSITIVE} with {PASSWORD}"),
     STORAGE_ERROR.format("OSError")),
    (pa.ArrowInvalid(f"invalid bucket at {SENSITIVE}"),
     STORAGE_ERROR.format("ArrowInvalid")),
], ids=["database", "missing-summary", "storage", "arrow"])
def test_external_details_are_not_shown(settings, monkeypatch, error, shown):
    def read(warehouse, queries=()):
        raise error

    monkeypatch.setattr(warehouse_access, "read", read)
    page = AppTest.from_file(PAGE).run()
    assert not page.exception
    assert [e.value for e in page.error] == [
        f"The warehouse cannot be read: {shown}"]
    assert len(page.table) == 0
    texts = [str(getattr(node, "value", "")) for node in page.main]
    assert texts and all(SENSITIVE not in text and PASSWORD not in text
                         for text in texts)


def test_missing_password_stops_before_any_connection(monkeypatch):
    monkeypatch.delenv("PG_PASSWORD", raising=False)
    connects = []
    monkeypatch.setattr(warehouse_access.psycopg, "connect",
                        lambda **options: connects.append(options))
    page = AppTest.from_file(PAGE).run()
    assert not page.exception
    assert [e.value for e in page.error] == [
        "The warehouse cannot be read: PG_PASSWORD must be set. The "
        "dashboard does not load .env"]
    assert len(page.table) == 0
    assert connects == []


def test_password_is_absent_from_the_page(tmp_path, monkeypatch):
    for month in MONTHS:
        path = tmp_path / "nyc-taxi" / cleaned_months.SUMMARY_KEY.format(
            month=month.month)
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({
            "sourceMonth": month.month, "rows": {"accepted": month.accepted},
            "completedAt": month.completed_at}))
    lake = pafs.SubTreeFileSystem(str(tmp_path), pafs.LocalFileSystem())
    monkeypatch.setattr(warehouse_access.cleaned_months, "from_environment",
                        lambda environ: (lake, "nyc-taxi"))
    monkeypatch.setenv("PG_PASSWORD", PASSWORD)
    for name in ("PG_PORT", "TAXI_MONTHS"):
        monkeypatch.delenv(name, raising=False)
    passwords = []

    def refuse(**options):
        passwords.append(options["password"])
        raise psycopg.OperationalError(
            f'connection to server at "{SENSITIVE}" failed: FATAL:  '
            f'password authentication failed for password "{PASSWORD}"')

    monkeypatch.setattr(warehouse_access.psycopg, "connect", refuse)
    page = AppTest.from_file(PAGE).run()
    assert not page.exception
    assert passwords == [PASSWORD]
    assert [e.value for e in page.error] == [
        "The warehouse cannot be read: "
        + DATABASE_ERROR.format("OperationalError")]
    assert len(page.table) == 0
    shown = [str(getattr(node, "value", "")) for node in page.main]
    assert shown and all(PASSWORD not in text and SENSITIVE not in text
                         for text in shown)
