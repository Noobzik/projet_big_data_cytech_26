"""Check the dashboard page with the warehouse access replaced."""

import dataclasses
import json
from pathlib import Path

import psycopg
import pyarrow as pa
import pyarrow.fs as pafs
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import cleaned_months
from conftest import BUCKET, synthetic
import indicators
import warehouse_access

PAGE = str(Path(__file__).resolve().parents[1] / "dashboard.py")
PASSWORD = "s3cret-pg-password"
SENSITIVE = "secret-host.internal:5432 user=secret-user"
DATABASE_ERROR = ("PostgreSQL refused the connection or the read ({}). Check "
                  "PG_HOST, PG_PORT, PG_DATABASE, PG_USER, and PG_PASSWORD, "
                  "and that PostgreSQL runs")
STORAGE_ERROR = ("the data lake cannot be read ({}). Check S3_ENDPOINT, "
                 "S3_ACCESS_KEY, and S3_SECRET_KEY, and that RustFS runs")
DATE_KEY_NOTE = ("A trip misses a required date key when the calendar holds "
                 "its pickup date and its pickup_date_key is NULL. A trip "
                 "whose pickup date is outside the calendar has no date key "
                 "and is not counted.")
SNAPSHOT = ("The months were certified, and every indicator read, in one "
            "snapshot of the 12 query files of exo3_sql_olap/queries/. The "
            "page reuses that read while each validation summary keeps its "
            "accepted rows and completion time, so a filter change runs no "
            "query file.")
CHANGED = ("The warehouse cannot be read: a validation summary changed "
           "between its check by the page and the read of the query files, "
           "so the results are discarded. Reload the page")
SECTIONS = ("Activity", "Zones", "Flows", "Airports", "Amounts",
            "Payments and tips", "Vendors and rate codes", "Distributions",
            "File quality")
MONTHS = tuple(
    warehouse_access.CertifiedMonth(month, accepted, accepted, 0, completed)
    for month, accepted, completed in (
        ("2026-05", 4090836, "2026-12-10T16:31:06Z"),
        ("2026-06", 3837248, "2026-12-10T16:35:41Z"),
        ("2026-07", 3530109, "2026-12-10T16:40:12Z"),
    ))
QUERIES = indicators.QUERY_FILES


class Refusing:
    """Filesystem whose reads raise an error."""

    def __init__(self, error):
        self.error = error

    def open_input_stream(self, path):
        """Raise the error of the filesystem."""
        raise self.error


@pytest.fixture(autouse=True)
def cache():
    """Start and end each test with an empty Streamlit cache."""
    st.cache_data.clear()
    yield
    st.cache_data.clear()


def summarize(root, months):
    """Write the validation summary of each month in a local bucket."""
    for month in months:
        path = root / BUCKET / cleaned_months.SUMMARY_KEY.format(
            month=month.month)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({
            "sourceMonth": month.month, "rows": {"accepted": month.accepted},
            "completedAt": month.completed_at}))


def rewrite(root, month, change):
    """Apply a change to the validation summary of a month."""
    path = root / BUCKET / cleaned_months.SUMMARY_KEY.format(month=month)
    summary = json.loads(path.read_text())
    change(summary)
    path.write_text(json.dumps(summary))


def altered(query, keep):
    """Return the synthetic results without the rows that keep rejects."""
    results = synthetic()
    result = results[query]
    results[query] = warehouse_access.QueryResult(result.columns, [
        row for row in result.rows if keep(dict(zip(result.columns, row)))])
    return results


def repeated(query, chosen):
    """Return the synthetic results with the chosen rows of a file twice."""
    results = synthetic()
    result = results[query]
    results[query] = warehouse_access.QueryResult(
        result.columns, result.rows + [
            row for row in result.rows
            if chosen(dict(zip(result.columns, row)))])
    return results


@pytest.fixture
def settings(tmp_path, monkeypatch):
    """Replace the settings of the environment by a local bucket."""
    summarize(tmp_path, MONTHS)
    warehouse = warehouse_access.Warehouse(
        host="db.internal", port=5432, database="warehouse",
        user="dashboard", password=PASSWORD, schema="dw",
        months=tuple(month.month for month in MONTHS),
        filesystem=pafs.SubTreeFileSystem(str(tmp_path),
                                          pafs.LocalFileSystem()),
        bucket=BUCKET)
    monkeypatch.setattr(warehouse_access, "from_environment",
                        lambda: warehouse)
    return warehouse


@pytest.fixture
def requested(settings, monkeypatch):
    """Replace the read by one that records its calls."""
    calls = []

    def read(warehouse, queries=()):
        calls.append((warehouse, tuple(queries)))
        return warehouse_access.Reading(MONTHS, synthetic())

    monkeypatch.setattr(warehouse_access, "read", read)
    return calls


def run():
    """Run the page once."""
    return AppTest.from_file(PAGE, default_timeout=60).run()


def charts(page):
    """Return the Vega-Lite spec and the data rows of each chart."""
    return [(json.loads(node.proto.spec),
             pa.ipc.open_stream(node.proto.data.data).read_all().to_pylist())
            for node in page.get("vega_lite_chart")]


def shows_no_indicator(page):
    """Return whether the page shows no indicator and no certification."""
    return (len(page.tabs) == 0 and len(page.subheader) == 0
            and len(page.dataframe) == 0 and len(page.table) == 0
            and len(page.success) == 0 and charts(page) == [])


def test_certified_months_are_shown(settings, requested):
    page = run()
    assert not page.exception
    assert requested == [(settings, QUERIES)]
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
    assert [c.value for c in page.caption][:2] == [DATE_KEY_NOTE, SNAPSHOT]


def test_each_section_shows_its_indicators_and_labels(requested):
    page = run()
    assert not page.exception
    assert [tab.label for tab in page.tabs] == list(SECTIONS)
    assert [header.value for header in page.subheader] == [
        f"{key} {spec.title}" for key, spec in indicators.INDICATORS.items()]
    captions = [caption.value for caption in page.caption]
    months = tuple(month.month for month in MONTHS)
    for key, spec in indicators.INDICATORS.items():
        assert f"{spec.query}. Chart: {spec.chart}." in captions, key
        for note in indicators.view(synthetic(), key, months=months).notes:
            assert note in captions, (key, note)
    assert len(charts(page)) == sum(
        len(indicators.view(synthetic(), key, months=months).charts)
        for key in indicators.INDICATORS)


def test_the_filters_start_with_every_option_selected(requested):
    page = run()
    found = indicators.options(synthetic())
    for filter_ in indicators.FILTERS:
        control = page.multiselect(key=f"filter_{filter_.name}")
        assert control.label == filter_.title
        assert control.value == [text for text, _ in found[filter_.name]]
    assert "(missing)" in page.multiselect(key="filter_payment_type").value
    assert "8 (unrecognized)" in page.multiselect(
        key="filter_payment_type").value


def test_a_filter_change_reads_no_query_file(settings, requested):
    page = run()
    assert page.dataframe[1].value["year_month"].tolist() == [
        "2026-05", "2026-06"]
    page.multiselect(key="filter_pickup_month").unselect("2026-06").run()
    assert not page.exception
    assert page.dataframe[1].value["year_month"].tolist() == ["2026-05"]
    page.slider(key="flows").set_value(5).run()
    page.selectbox(key="amount").select("airport_fee").run()
    assert not page.exception
    assert requested == [(settings, QUERIES)]


def test_a_changed_summary_reads_again(settings, tmp_path, monkeypatch):
    months = [MONTHS]
    calls = []

    def read(warehouse, queries=()):
        calls.append(tuple(queries))
        return warehouse_access.Reading(months[-1], synthetic())

    monkeypatch.setattr(warehouse_access, "read", read)
    page = run()
    months.append(MONTHS[:2] + (dataclasses.replace(
        MONTHS[2], completed_at="2026-12-15T09:00:00Z"),))
    summarize(tmp_path, months[-1])
    page.run()
    assert not page.exception
    assert calls == [QUERIES, QUERIES]
    assert page.table[0].value["Summary completed at"].tolist()[2] == (
        "2026-12-15T09:00:00Z")


def test_a_summary_changed_during_the_read_is_not_kept(settings,
                                                       monkeypatch):
    calls = []
    other = MONTHS[:2] + (dataclasses.replace(
        MONTHS[2], completed_at="2026-12-15T09:00:00Z"),)

    def read(warehouse, queries=()):
        calls.append(tuple(queries))
        return warehouse_access.Reading(other, synthetic())

    monkeypatch.setattr(warehouse_access, "read", read)
    page = run()
    assert not page.exception
    assert [e.value for e in page.error] == [CHANGED]
    assert shows_no_indicator(page)
    page.run()
    assert calls == [QUERIES, QUERIES]


@pytest.mark.parametrize("change, message", [
    (lambda d: d.update(sourceMonth="2026-07"), "describes another month"),
    (lambda d: d.pop("sourceMonth"), "is incomplete"),
    (lambda d: d["rows"].update(accepted="4090836"), "is incomplete"),
    (lambda d: d["rows"].update(accepted=True), "is incomplete"),
    (lambda d: d.update(completedAt=20261210), "is incomplete"),
], ids=["other-month", "no-month", "text-count", "bool-count",
        "number-completion"])
def test_a_kept_read_needs_the_checks_of_a_read(settings, tmp_path,
                                                requested, change, message):
    page = run()
    assert len(page.subheader) == 22
    rewrite(tmp_path, "2026-05", change)
    page.run()
    assert not page.exception
    assert [e.value for e in page.error] == [
        f"The warehouse cannot be read: the validation summary of 2026-05 "
        f"{message}"]
    assert shows_no_indicator(page)
    assert requested == [(settings, QUERIES)]


@pytest.mark.parametrize("results, message", [
    (lambda: altered("bq05_airport_trips.sql",
                     lambda row: row["grouping"] != "total"),
     "bq05_airport_trips.sql returns 0 rows of 'total' in the column "
     "grouping, not one"),
    (lambda: repeated("bq05_airport_trips.sql",
                      lambda row: row["grouping"] == "total"),
     "bq05_airport_trips.sql returns 2 rows of 'total' in the column "
     "grouping, not one"),
    (lambda: altered("bq12_file_quality.sql", lambda row: not (
        row["grouping"] == "source_month"
        and row["source_month"] == "2026-07")),
     "bq12_file_quality.sql returns 0 rows of 2026-07 in the grouping "
     "source_month, not one"),
], ids=["no-airport-total", "two-airport-totals", "no-july-source-file"])
def test_an_incomplete_result_is_rejected_then_read_again(
        settings, monkeypatch, results, message):
    calls = []

    def read(warehouse, queries=()):
        calls.append(tuple(queries))
        found = results() if len(calls) == 1 else synthetic()
        return warehouse_access.Reading(MONTHS, found)

    monkeypatch.setattr(warehouse_access, "read", read)
    page = run()
    assert not page.exception
    assert [e.value for e in page.error] == [
        f"The warehouse cannot be read: {message}"]
    assert shows_no_indicator(page)
    page.run()
    assert not page.exception
    assert len(page.error) == 0
    assert len(page.subheader) == 22
    assert calls == [QUERIES, QUERIES]


def test_a_month_without_accepted_trips_has_no_source_file_row(
        settings, tmp_path, monkeypatch):
    months = MONTHS[:2] + (dataclasses.replace(
        MONTHS[2], accepted=0, trips=0),)
    summarize(tmp_path, months)
    results = altered("bq12_file_quality.sql",
                      lambda row: row["source_month"] != "2026-07")
    monkeypatch.setattr(
        warehouse_access, "read",
        lambda warehouse, queries=(): warehouse_access.Reading(
            months, results))
    page = run()
    assert not page.exception
    assert len(page.error) == 0
    assert [e.value for e in page.success] == ["All 3 months are certified."]
    assert page.table[0].value["Accepted rows in the summary"].tolist() == [
        4090836, 3837248, 0]


def test_k01_splits_its_line_and_shows_the_calendar_date(requested):
    page = run()
    [(spec, rows)] = [(chart, rows) for chart, rows in charts(page)
                      if "detail" in chart["encoding"]]
    encoding = spec["encoding"]
    assert encoding["x"]["field"] == "full_date"
    assert encoding["detail"] == {"field": "segment", "type": "nominal",
                                  "title": "Consecutive days"}
    assert encoding["tooltip"][0] == {"field": "full_date_text",
                                      "type": "nominal", "title": "Day"}
    assert [(row["full_date_text"], row["segment"]) for row in rows] == [
        ("2026-05-01", 0), ("2026-05-02", 0), ("2026-06-01", 1)]
    page.multiselect(key="filter_pickup_month").unselect("2026-05").run()
    [(spec, rows)] = [(chart, rows) for chart, rows in charts(page)
                      if "detail" in chart["encoding"]]
    assert [(row["full_date_text"], row["segment"]) for row in rows] == [
        ("2026-06-01", 0)]


def test_a_failed_read_shows_no_indicator_and_is_not_cached(settings,
                                                            monkeypatch):
    calls = []

    def read(warehouse, queries=()):
        calls.append(tuple(queries))
        if len(calls) == 1:
            raise warehouse_access.WarehouseError(
                "dw.fact_trip holds 3837247 rows of 2026-06")
        return warehouse_access.Reading(MONTHS, synthetic())

    monkeypatch.setattr(warehouse_access, "read", read)
    page = run()
    assert [e.value for e in page.error] == [
        "The warehouse cannot be read: dw.fact_trip holds 3837247 rows of "
        "2026-06"]
    assert shows_no_indicator(page)
    page.run()
    assert not page.exception
    assert len(page.error) == 0
    assert len(page.subheader) == 22
    assert calls == [QUERIES, QUERIES]


def test_a_result_without_a_column_shows_no_indicator(settings,
                                                      monkeypatch):
    results = synthetic()
    query = "bq05_airport_trips.sql"
    result = results[query]
    index = result.columns.index("airport_fee_incomplete")
    results[query] = warehouse_access.QueryResult(
        result.columns[:index] + result.columns[index + 1:],
        [row[:index] + row[index + 1:] for row in result.rows])
    monkeypatch.setattr(
        warehouse_access, "read",
        lambda warehouse, queries=(): warehouse_access.Reading(
            MONTHS, results))
    page = run()
    assert not page.exception
    assert [e.value for e in page.error] == [
        "The warehouse cannot be read: bq05_airport_trips.sql returns no "
        "column airport_fee_incomplete"]
    assert shows_no_indicator(page)


def test_a_missing_query_file_is_named(requested, tmp_path, monkeypatch):
    monkeypatch.setattr(warehouse_access, "QUERY_DIRECTORY", tmp_path)
    page = run()
    assert [e.value for e in page.error] == [
        "The warehouse cannot be read: the query file "
        "bq01_daily_monthly_trips.sql does not exist in "
        "exo3_sql_olap/queries/"]
    assert shows_no_indicator(page)
    assert requested == []


def test_failure_shows_only_its_cause(settings, monkeypatch):
    cause = ("dw.fact_trip holds 3837247 rows of 2026-06, not the 3837248 "
             "accepted rows of its summary. Replay the month with "
             "--load-warehouse")

    def read(warehouse, queries=()):
        raise warehouse_access.WarehouseError(cause)

    monkeypatch.setattr(warehouse_access, "read", read)
    page = run()
    assert not page.exception
    assert [e.value for e in page.error] == [
        f"The warehouse cannot be read: {cause}"]
    assert shows_no_indicator(page)


@pytest.mark.parametrize("stage", ["summaries", "read"])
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
def test_external_details_are_not_shown(settings, requested, monkeypatch,
                                        error, shown, stage):
    if stage == "summaries":
        refusing = dataclasses.replace(settings, filesystem=Refusing(error))
        monkeypatch.setattr(warehouse_access, "from_environment",
                            lambda: refusing)
    else:
        def read(warehouse, queries=()):
            raise error

        monkeypatch.setattr(warehouse_access, "read", read)
    page = run()
    assert not page.exception
    assert [e.value for e in page.error] == [
        f"The warehouse cannot be read: {shown}"]
    assert shows_no_indicator(page)
    texts = [str(getattr(node, "value", "")) for node in page.main]
    assert texts and all(SENSITIVE not in text and PASSWORD not in text
                         for text in texts)


def test_an_incomplete_summary_is_named(settings, tmp_path, requested):
    path = tmp_path / BUCKET / cleaned_months.SUMMARY_KEY.format(
        month="2026-06")
    path.write_text(json.dumps({"sourceMonth": "2026-06"}))
    page = run()
    assert [e.value for e in page.error] == [
        "The warehouse cannot be read: the validation summary of 2026-06 "
        "is incomplete"]
    assert requested == []


def test_missing_password_stops_before_any_connection(monkeypatch):
    monkeypatch.delenv("PG_PASSWORD", raising=False)
    connects = []
    monkeypatch.setattr(warehouse_access.psycopg, "connect",
                        lambda **options: connects.append(options))
    page = run()
    assert not page.exception
    assert [e.value for e in page.error] == [
        "The warehouse cannot be read: PG_PASSWORD must be set. The "
        "dashboard does not load .env"]
    assert len(page.table) == 0
    assert connects == []


def test_password_is_absent_from_the_page(tmp_path, monkeypatch):
    summarize(tmp_path, MONTHS)
    lake = pafs.SubTreeFileSystem(str(tmp_path), pafs.LocalFileSystem())
    monkeypatch.setattr(warehouse_access.cleaned_months, "from_environment",
                        lambda environ: (lake, BUCKET))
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
    page = run()
    assert not page.exception
    assert passwords == [PASSWORD]
    assert [e.value for e in page.error] == [
        "The warehouse cannot be read: "
        + DATABASE_ERROR.format("OperationalError")]
    assert len(page.table) == 0
    shown = [str(getattr(node, "value", "")) for node in page.main]
    assert shown and all(PASSWORD not in text and SENSITIVE not in text
                         for text in shown)


def test_the_charts_aggregate_nothing_and_stack_only_k10_and_k14(requested):
    page = run()
    months = tuple(month.month for month in MONTHS)
    specs = [chart for key in indicators.INDICATORS
             for chart in indicators.view(synthetic(), key,
                                          months=months).charts]
    found = charts(page)
    assert len(found) == len(specs)
    for spec, (chart, rows) in zip(specs, found):
        encoding = chart["encoding"]
        assert all("aggregate" not in channel for channel in
                   encoding.values() if isinstance(channel, dict))
        assert [{name: row[name] for name in spec.rows[0]}
                for row in rows] == list(spec.rows)
        stacks = [channel.get("stack") for name, channel in encoding.items()
                  if name in ("x", "y")
                  and channel.get("type") == "quantitative"]
        assert stacks == (["zero"] if spec.stacked else [None]) or (
            spec.mark == "rect" and stacks == [])
