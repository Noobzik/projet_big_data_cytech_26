"""Check the indicator specs and the row selection on synthetic results."""

from decimal import Decimal
from pathlib import Path
import re

import pytest

from conftest import SOURCE_FILES, synthetic
import indicators
import warehouse_access

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT.parent / "docs" / "dashboard-indicators.md"
MONTHS = ("2026-05", "2026-06")
AIRPORTS = "bq05_airport_trips.sql"
FILES = "bq12_file_quality.sql"
FILTERS = {filter_.name: filter_ for filter_ in indicators.FILTERS}
TEMPLATES = {
    "bq06_amount_components.sql": {"amount": indicators.AMOUNTS},
    "bq11_trip_distributions.sql": {
        "field": ("trip_distance", "trip_duration_seconds")},
    "bq12_file_quality.sql": {"field": indicators.COVERED_FIELDS},
}
SHARED = {"K08": "K07", "K12": "K11"}
SPECIAL = {
    "pickup_month": ((None, None),),
    "source_file": ((None, None),),
    "pickup_borough": ((None, None),),
    "payment_type": ((None, "(missing)"), (990, "(unrecognized)")),
    "vendor": ((None, "(missing)"), (990, "(unrecognized)")),
    "rate_code": ((None, "(missing)"), (990, "(unrecognized)")),
}
MEASURE = re.compile(r"^(.+)_(sum|mean|median|p90)$")
RATIOS = {"tip_rate": "tip_rate_coverage",
          "fare_per_mile": "fare_per_mile_coverage"}


def header(query, name):
    """Return a header entry of a query file, its lines joined."""
    text = (warehouse_access.QUERY_DIRECTORY / query).read_text(
        encoding="utf-8")
    lines = [line[3:] for line in text.splitlines() if line.startswith("-- ")]
    start = next(index for index, line in enumerate(lines)
                 if line.startswith(f"{name}: "))
    end = next(index for index in range(start, len(lines))
               if lines[index].endswith("."))
    return " ".join(lines[start:end + 1])[len(name) + 2:]


def expand(text, values):
    """Return the names of a text, each template expanded with values."""
    names = set(re.findall(r"\b[a-z][a-z0-9_]*\b", text))
    for template, suffix in re.findall(r"<(\w+)>(_\w+)", text):
        names.update(value + suffix for value in values[template])
    return names


def table(heading):
    """Return the body rows of the first table under a catalog heading."""
    section = CATALOG.read_text(encoding="utf-8").split(
        f"\n{heading}\n", 1)[1]
    rows = []
    for line in section.splitlines():
        if line.startswith("|---"):
            continue
        if line.startswith("|"):
            rows.append([cell.strip() for cell in line.strip("|").split("|")])
        elif rows:
            break
    return rows[1:]


def views(results, selection=None, **settings):
    """Return the view of each indicator."""
    return {key: indicators.view(results, key, selection, months=MONTHS,
                                 **settings)
            for key in indicators.INDICATORS}


def add(results, filter_, value, name):
    """Return the results with one more row in each grouping of a filter.

    The row copies the first row of the grouping, with ``value`` in the
    column of the filter and ``name`` in its name column.
    """
    found = dict(results)
    for key, grouping, column in filter_.reach:
        query = indicators.INDICATORS[key].query
        result = found[query]
        rows = [dict(zip(result.columns, row)) for row in result.rows]
        first = next(row for row in rows
                     if grouping is None or row["grouping"] == grouping)
        copy = dict(first, **{column: value})
        if filter_.names:
            copy[filter_.names] = name
        found[query] = warehouse_access.QueryResult(
            result.columns,
            result.rows + [tuple(copy[name] for name in result.columns)])
    return found


def test_the_22_indicators_each_appear_once():
    keys = [indicator.id for indicator in indicators.INDICATORS.values()]
    assert keys == [f"K{number:02d}" for number in range(1, 23)]
    assert list(indicators.INDICATORS) == keys
    assert set(indicators.BUILDERS) == set(keys)


def test_each_file_is_one_of_the_twelve():
    files = sorted(path.name for path in
                   warehouse_access.QUERY_DIRECTORY.glob("bq*.sql"))
    assert list(indicators.QUERY_FILES) == files
    assert len(files) == 12
    assert {spec.query for spec in indicators.INDICATORS.values()} == set(
        files)


@pytest.mark.parametrize("query", indicators.QUERY_FILES)
def test_each_column_is_in_the_header_of_its_file(query):
    names = expand(header(query, "Columns"), TEMPLATES.get(query, {}))
    assert set(indicators.columns(query)) <= names


def test_the_templates_of_the_headers_name_their_values():
    assert "ten amounts" in header("bq06_amount_components.sql", "Columns")
    assert len(indicators.AMOUNTS) == 10
    text = header("bq11_trip_distributions.sql", "Columns")
    assert "for trip_distance and trip_duration_seconds:" in text
    assert len(indicators.COVERED_FIELDS) == len(
        set(indicators.COVERED_FIELDS))


@pytest.mark.parametrize("query", [
    query for query in indicators.QUERY_FILES
    if query != "bq10_rate_codes.sql"])
def test_each_grouping_is_in_the_header_of_its_file(query):
    named = set(re.findall(r"'(\w+)'", header(query, "Groupings")))
    assert set(indicators.groupings(query)) <= named


def test_the_catalog_maps_each_indicator_to_its_file_and_columns():
    rows = {cells[0]: cells for cells in table("### Query Rows and Labels")}
    assert list(rows) == list(indicators.INDICATORS)
    values = {"amount": indicators.AMOUNTS,
              "field": ("trip_distance", "trip_duration_seconds")}
    for key, spec in indicators.INDICATORS.items():
        cells = rows[key]
        assert f"[`{spec.query}`]" in cells[1]
        text = cells[2] + " " + rows[SHARED[key]][2] if key in SHARED else (
            cells[2])
        field = {"field": indicators.COVERED_FIELDS} if key == "K21" else {}
        names = expand(" ".join(re.findall(r"`([^`]+)`", text)),
                       dict(values, **field))
        assert set(spec.columns) <= names, key
        if key == "K06":
            assert spec.groupings == indicators.INDICATORS["K04"].groupings
        else:
            assert set(spec.groupings + spec.counts) <= names, key


def test_the_seven_filters_follow_the_catalog():
    rows = table("## Global Filters")
    assert [cells[0] for cells in rows] == [
        filter_.title for filter_ in indicators.FILTERS]
    assert len(rows) == 7
    for cells, filter_ in zip(rows, indicators.FILTERS):
        named = [name for name in re.findall(r"`([^`]+)`", cells[1])
                 if not name.endswith(".sql")]
        assert sorted(set(named)) == sorted(
            {column for _, _, column in filter_.reach})
        assert set(re.findall(r"K\d\d", cells[2])) == {
            key for key, _, _ in filter_.reach}


def test_the_role_filter_reads_grouping_in_bq03_and_role_in_bq05():
    for key, _, column in FILTERS["role"].reach:
        query = indicators.INDICATORS[key].query
        assert column == {"bq03_zone_trips.sql": "grouping",
                          "bq05_airport_trips.sql": "role"}[query]


def without(results, query, keep):
    """Return the results without the rows of a file that keep rejects."""
    found = dict(results)
    result = found[query]
    found[query] = warehouse_access.QueryResult(result.columns, [
        row for row in result.rows
        if keep(dict(zip(result.columns, row)))])
    return found


def repeat(results, query, chosen):
    """Return the results with the chosen rows of a file returned twice."""
    found = dict(results)
    result = found[query]
    found[query] = warehouse_access.QueryResult(
        result.columns, result.rows + [
            row for row in result.rows
            if chosen(dict(zip(result.columns, row)))])
    return found


def test_the_synthetic_results_pass_the_check(results):
    indicators.check(results, SOURCE_FILES)


@pytest.mark.parametrize("key, grouping", [
    (key, grouping) for key, spec in indicators.INDICATORS.items()
    for grouping in spec.groupings or (None,)])
def test_the_rows_of_a_grouping_keep_the_file_order(results, key, grouping):
    result = results[indicators.INDICATORS[key].query]
    rows = [dict(zip(result.columns, row)) for row in result.rows]
    assert indicators.select(results, key, grouping) == [
        row for row in rows if grouping is None or row["grouping"] == grouping]


def test_the_options_come_from_the_returned_rows(results):
    found = indicators.options(results)
    assert list(found) == list(FILTERS)
    assert found["payment_type"] == (
        ("1 Credit card", 1), ("2 Cash", 2), ("(missing)", None),
        ("8 (unrecognized)", 8))
    assert found["rate_code"] == (
        ("1 Standard rate", 1), ("99 Null/unknown", 99), ("(missing)", None),
        ("7 (unrecognized)", 7))
    assert found["pickup_borough"] == (
        ("Bronx", "Bronx"), ("(missing)", "(missing)"),
        ("(unrecognized)", "(unrecognized)"))
    assert found["role"] == (("pickup", "pickup"), ("dropoff", "dropoff"))
    assert found["pickup_month"] == (("2026-05", "2026-05"),
                                     ("2026-06", "2026-06"))


@pytest.mark.parametrize("name", list(SPECIAL))
def test_a_filter_keeps_null_missing_and_unrecognized_rows(results, name):
    filter_ = FILTERS[name]
    for value, text in SPECIAL[name]:
        found = add(results, filter_, value, text)
        pairs = indicators.options(found)[name]
        assert (indicators.label(value, text), value) in pairs
        every = {option for _, option in pairs}
        for key, grouping, column in filter_.reach:
            rows = indicators.select(found, key, grouping)
            assert any(row[column] == value for row in rows)
            assert indicators.select(found, key, grouping,
                                     {name: every}) == rows
            assert indicators.select(
                found, key, grouping, {name: every - {value}}) == [
                    row for row in rows if row[column] != value]


def test_the_labels_of_null_missing_and_unrecognized_values():
    assert indicators.label(None) == "NULL"
    assert indicators.label(None, "(missing)") == "(missing)"
    assert indicators.label(990, "(unrecognized)") == "990 (unrecognized)"
    assert indicators.label("2026-05") == "2026-05"


def test_the_role_filter_keeps_the_total_row_of_k09(results):
    shown = indicators.view(results, "K09", {"role": {"pickup"}})
    assert {row["role"] for chart in shown.charts
            for row in chart.rows} == {"pickup"}
    roles, total = shown.tables
    assert {row["role"] for row in roles.rows} == {"pickup"}
    assert total.title.startswith("Row of the grouping total")
    assert [row["trips"] for row in total.rows] == [60]
    assert indicators.select(results, "K04", "pickup_zone",
                             {"role": {"dropoff"}}) == []


def test_the_payment_type_filter_keeps_the_shares_of_k14(results):
    every = indicators.view(results, "K14")
    shown = indicators.view(results, "K14", {"payment_type": {1}})
    (chart,) = shown.charts
    assert [(row["year_month"], row["trips_share"]) for row in chart.rows] == [
        ("2026-05", 0.6667), ("2026-06", 0.5)]
    assert [row["trips_share"] for row in shown.tables[0].rows] == [
        Decimal("0.6667"), Decimal("0.5000")]
    assert chart.color.sort == every.charts[0].color.sort == (
        "1 Credit card", "2 Cash")
    assert ("The payment type filter keeps the shares as returned, so a "
            "month reaches 1 only when every payment type with trips in "
            "that month is selected.") in shown.notes


@pytest.mark.parametrize("selection", [None, {
    "role": {"pickup"}, "payment_type": {1}, "pickup_month": {"2026-05"},
    "pickup_borough": {"Bronx"}, "vendor": {2}, "source_file": {"2026-06"}}],
    ids=["every-row", "filtered"])
def test_each_chart_has_one_row_per_mark(results, selection):
    for key, shown in views(results, selection).items():
        for chart in shown.charts:
            marks = [tuple(row[name] for name in chart.keys)
                     for row in chart.rows]
            assert chart.keys and len(marks) == len(set(marks)), key


def test_only_k10_and_k14_stack(results):
    assert {key for key, shown in views(results).items()
            for chart in shown.charts if chart.stacked} == {"K10", "K14"}


def test_k07_shows_the_first_zone_flows_in_the_order_of_the_file(results):
    flows = indicators.select(results, "K07", "zone_flow")
    shown = indicators.view(results, "K07", flows=3)
    assert shown.charts == ()
    (rows,) = shown.tables
    assert [row["trips"] for row in rows.rows] == [7, 9, 3]
    assert list(rows.rows) == [{name: row[name] for name in rows.rows[0]}
                               for row in flows[:3]]
    assert (f"The first 3 of the {len(flows)} zone_flow rows, in the order "
            "of the file: trips descending.") in shown.notes
    assert len(indicators.view(results, "K07").tables[0].rows) == 10


def test_no_chart_holds_zone_flow_rows(results):
    for shown in views(results).values():
        for chart in shown.charts:
            assert not any("pu_location_id" in row or "pu_zone_name" in row
                           for row in chart.rows)


def test_tables_keep_decimal_and_charts_get_float(results):
    for shown in views(results).values():
        for chart in shown.charts:
            for row in chart.rows:
                assert not any(isinstance(value, Decimal)
                               for value in row.values())
    k13 = indicators.view(results, "K13")
    share = k13.tables[0].rows[0]["trips_share"]
    assert type(share) is Decimal and share == Decimal("0.6000")
    amount = k13.charts[0].rows[0]["total_amount_sum"]
    assert type(amount) is float and amount == 100.0


def test_a_missing_column_raises_and_names_the_file(results):
    query = "bq05_airport_trips.sql"
    result = results[query]
    index = result.columns.index("airport_fee_incomplete")
    results[query] = warehouse_access.QueryResult(
        result.columns[:index] + result.columns[index + 1:],
        [row[:index] + row[index + 1:] for row in result.rows])
    message = re.escape(f"{query} returns no column airport_fee_incomplete")
    with pytest.raises(warehouse_access.WarehouseError, match=message):
        indicators.check(results, SOURCE_FILES)
    with pytest.raises(warehouse_access.WarehouseError, match=message):
        indicators.view(results, "K09")


def test_an_unexpected_grouping_raises_and_names_the_file(results):
    query = "bq07_payment_types.sql"
    result = results[query]
    row = list(result.rows[0])
    row[result.columns.index("grouping")] = "payment_type_year"
    results[query] = warehouse_access.QueryResult(
        result.columns, result.rows + [tuple(row)])
    with pytest.raises(warehouse_access.WarehouseError, match=re.escape(
            f"{query} returns the unexpected value 'payment_type_year' in "
            "the column grouping")):
        indicators.check(results, SOURCE_FILES)


def test_a_count_grouping_returns_one_row(results):
    query = "bq01_daily_monthly_trips.sql"
    result = results[query]
    results[query] = warehouse_access.QueryResult(
        result.columns, result.rows + result.rows[-1:])
    with pytest.raises(warehouse_access.WarehouseError, match=re.escape(
            f"{query} returns 2 rows of 'without_date_key' in the column "
            "grouping, not one")):
        indicators.check(results, SOURCE_FILES)


def test_a_missing_result_raises(results):
    del results["bq12_file_quality.sql"]
    with pytest.raises(warehouse_access.WarehouseError, match=re.escape(
            "the result of bq12_file_quality.sql is missing")):
        indicators.check(results, SOURCE_FILES)


@pytest.mark.parametrize("change, count", [
    (lambda found: without(found, AIRPORTS,
                           lambda row: row["grouping"] != "total"), 0),
    (lambda found: repeat(found, AIRPORTS,
                          lambda row: row["grouping"] == "total"), 2),
], ids=["missing", "duplicated"])
def test_the_airport_total_returns_one_row(results, change, count):
    with pytest.raises(warehouse_access.WarehouseError, match=re.escape(
            f"{AIRPORTS} returns {count} rows of 'total' in the column "
            "grouping, not one")):
        indicators.check(change(results), SOURCE_FILES)


def test_the_airport_roles_may_return_no_row(results):
    found = without(results, AIRPORTS, lambda row: row["grouping"] == "total")
    indicators.check(found, SOURCE_FILES)
    shown = indicators.view(found, "K09")
    assert shown.charts == ()
    assert [len(table.rows) for table in shown.tables] == [0, 1]
    assert indicators.view(found, "K10").charts == ()


def source_file(month):
    """Return whether a row is the source_month row of a month."""
    return lambda row: (row["grouping"] == "source_month"
                        and row["source_month"] == month)


@pytest.mark.parametrize("change, message", [
    (lambda found: without(found, FILES, lambda row: not source_file(
        "2026-07")(row)),
     "returns 0 rows of 2026-07 in the grouping source_month, not one"),
    (lambda found: repeat(found, FILES, source_file("2026-05")),
     "returns 2 rows of 2026-05 in the grouping source_month, not one"),
], ids=["missing", "duplicated"])
def test_each_source_file_with_accepted_trips_returns_one_row(
        results, change, message):
    with pytest.raises(warehouse_access.WarehouseError,
                       match=re.escape(f"{FILES} {message}")):
        indicators.check(change(results), SOURCE_FILES)


def test_a_source_file_row_needs_a_month_with_accepted_trips(results):
    with pytest.raises(warehouse_access.WarehouseError, match=re.escape(
            f"{FILES} returns a row of 2026-07 in the grouping source_month, "
            "which is not a certified month with accepted trips")):
        indicators.check(results, SOURCE_FILES[:2])
    indicators.check(without(results, FILES,
                             lambda row: row["source_month"] != "2026-07"),
                     SOURCE_FILES[:2])


def test_a_source_file_may_return_no_flag(results):
    found = without(results, FILES,
                    lambda row: row["grouping"] != "source_month_flag")
    indicators.check(found, SOURCE_FILES)
    assert indicators.view(found, "K20").tables[1].rows == ()


def test_each_mean_ratio_and_sum_has_its_coverage_beside_it(results):
    for key, shown in views(results).items():
        for rows in shown.tables:
            names = set(rows.rows[0]) if rows.rows else set()
            for name in names:
                match = MEASURE.match(name)
                if match:
                    assert f"{match[1]}_coverage" in names, (key, name)
                if name in RATIOS:
                    assert RATIOS[name] in names, (key, name)
            if "sum" in names:
                assert "coverage" in names, key
        for chart in shown.charts:
            tooltip = [field.name for field in chart.tooltip]
            for name in tooltip:
                match = MEASURE.match(name)
                if match or name == "value":
                    assert any(field.endswith("coverage_text")
                               for field in tooltip), (key, name)


def test_an_incomplete_sum_shows_the_word_incomplete(results):
    for shown in views(results).values():
        for rows in shown.tables:
            for row in rows.rows:
                for name, value in row.items():
                    if name.endswith("_incomplete") or name == "status":
                        assert value in ("incomplete", "complete", None)
    shown = indicators.view(results, "K11", amount="congestion_surcharge")
    assert [row["status"] for row in shown.tables[0].rows
            if row["amount"] == "congestion_surcharge"] == [
        "complete", "incomplete"]
    assert [row["status"] for row in shown.charts[0].rows] == [
        "complete", "incomplete"]
    assert ("congestion_surcharge_sum is incomplete, with a coverage below "
            "1, for: 2026-06.") in shown.notes
    assert indicators.status(None) is None


@pytest.mark.parametrize("key, column", [
    ("K05", "borough_name"), ("K10", "ratecode_name"),
    ("K12", "borough_name"), ("K13", "payment_type_name"),
    ("K16", "vendor_name"), ("K18", "ratecode_name")])
def test_missing_and_unrecognized_rows_are_shown(results, key, column):
    shown = indicators.view(results, key, months=MONTHS)
    names = {row.get(column) for rows in shown.tables for row in rows.rows}
    assert {"(missing)", "(unrecognized)"} <= names
    charts = [chart for chart in shown.charts
              if any(field is not None and field.name.startswith(column)
                     for field in (chart.x, chart.y, chart.color))]
    assert charts or key == "K16"
    for chart in charts:
        texts = " ".join(str(value) for row in chart.rows
                         for value in row.values())
        assert "(missing)" in texts and "(unrecognized)" in texts


def test_zones_264_and_265_appear_only_in_k06(results):
    k04 = indicators.view(results, "K04", zones=50)
    assert {row["location_id"] for rows in k04.tables
            for row in rows.rows} == {161, 237, 1}
    assert {row["zone_name_label"] for chart in k04.charts
            for row in chart.rows} == {
        "161 Midtown Center", "237 Upper East Side South",
        "1 Newark Airport"}
    k06 = indicators.view(results, "K06")
    assert [row["location_id"] for rows in k06.tables
            for row in rows.rows] == [264, 265, None, 300] * 2


def test_k04_ranks_the_geographic_zones_by_trips(results):
    shown = indicators.view(results, "K04", {"role": {"pickup"}}, zones=2)
    (chart,) = shown.charts
    assert [row["trips"] for row in chart.rows] == [50, 30]
    assert [row["trips"] for row in shown.tables[0].rows] == [50, 30, 5]
    assert chart.mark == "bar"


def test_the_count_rows_are_shown_as_counts(results):
    shown = views(results)
    dated = (f"{indicators.COUNTS['without_date_key']}: 3. "
             f"{indicators.DATE_KEY_COUNT}")
    for key in ("K01", "K02", "K11", "K14", "K17"):
        assert dated in shown[key].notes, key
    assert "Trips with a date key outside the source months: 0." in shown[
        "K03"].notes
    assert "Card trips without a pickup hour: 0." in shown["K15"].notes
    for key in ("K02", "K11"):
        for chart in shown[key].charts:
            assert [row["year_month"] for row in chart.rows] == list(MONTHS)
    assert [row["year_month"] for row in shown["K02"].tables[0].rows] == list(
        MONTHS)


def test_without_a_date_key_is_never_missing_a_required_date_key(results):
    for shown in views(results).values():
        for note in shown.notes:
            if "without a date key" in note or "no date key" in note:
                assert note.endswith(indicators.DATE_KEY_COUNT)
            assert "missing a required date key" not in note.replace(
                indicators.DATE_KEY_COUNT, "")


def test_a_coverage_below_1_never_shows_as_1(results):
    assert indicators.fraction(Decimal("0.99999995")) == indicators.HIDDEN
    assert indicators.fraction(0.99996) == indicators.HIDDEN
    assert indicators.fraction(Decimal("1")) == "1.0000"
    assert indicators.fraction(Decimal("0E-24")) == "0.0000"
    assert indicators.fraction(None) == "NULL"
    shown = views(results)
    for key, place in (
            ("K12", "coverage of Bronx, congestion_surcharge"),
            ("K15", "tip_rate_coverage of Bronx"),
            ("K19", "trip_duration_seconds_coverage of 2026-06"),
            ("K21", "trip_duration_seconds_coverage of 2026-06, Credit "
                    "card")):
        assert f"{indicators.HIDDEN_NOTE}{place}." in shown[key].notes, key
    cells = [row for row in shown["K21"].charts[0].rows
             if row["field"] == "trip_duration_seconds"]
    assert [row["coverage_text"] for row in cells] == [
        "1.0000", "1.0000", indicators.HIDDEN]


def test_a_null_coverage_has_no_cell_in_k21(results):
    cells = indicators.view(results, "K21").charts[0].rows
    assert [row["cell"] for row in cells if row["field"] == "request_source"
            ] == ["2026-06, 1 Credit card"]
    assert [row["coverage_text"] for row in cells
            if row["field"] == "request_source"] == ["0.0000"]


def test_k20_shows_an_absent_flag_as_0_occurrences(results):
    pivot = indicators.view(results, "K20").tables[1]
    assert {row["quality_flag"]: tuple(row[month] for month in SOURCE_FILES)
            for row in pivot.rows} == {
        "above_review_marker:trip_distance": (2, 1, 0),
        "dropoff_before_pickup": (0, 1, 0)}


def test_k20_keeps_every_flag_for_the_selected_source_files(results):
    pivot = indicators.view(results, "K20",
                            {"source_file": {"2026-05"}}).tables[1]
    assert list(pivot.rows) == [
        {"quality_flag": "above_review_marker:trip_distance", "2026-05": 2},
        {"quality_flag": "dropoff_before_pickup", "2026-05": 0}]
    empty = indicators.view(results, "K20", {"source_file": set()})
    assert [table.rows for table in empty.tables] == [(), ()]


def test_k01_breaks_its_line_between_days_that_are_not_consecutive(results):
    (chart,) = indicators.view(results, "K01").charts
    assert chart.mark == "line" and chart.detail.name == "segment"
    assert [(row["full_date"], row["segment"]) for row in chart.rows] == [
        ("2026-05-01", 0), ("2026-05-02", 0), ("2026-06-01", 1)]
    (shown,) = indicators.view(results, "K01",
                               {"pickup_month": {"2026-06"}}).charts
    assert [(row["full_date"], row["segment"]) for row in shown.rows] == [
        ("2026-06-01", 0)]


def test_k01_shows_the_calendar_date_on_hover(results):
    (chart,) = indicators.view(results, "K01").charts
    day = chart.tooltip[0]
    assert (day.name, day.title, day.type) == (
        "full_date_text", "Day", "nominal")
    assert day.name != chart.x.name
    assert [row["full_date_text"] for row in chart.rows] == [
        row["full_date"] for row in chart.rows]


def test_each_tooltip_title_names_one_field(results):
    for key, shown in views(results).items():
        for chart in shown.charts:
            titles = [field.title for field in chart.tooltip]
            assert len(titles) == len(set(titles)), key


def test_k21_shows_the_status_of_each_cell(results):
    (chart,) = indicators.view(results, "K21").charts
    assert [field.title for field in chart.tooltip] == [
        "Source file and payment code", "Field", "Coverage", "Status"]
    assert [row["status"] for row in chart.rows
            if row["cell"] == "2026-05, 1 Credit card"
            and row["field"] == "vendor_id"] == ["complete"]
    assert {row["status"] for row in chart.rows} == {
        "complete", "incomplete"}


def test_an_indicator_outside_a_filter_says_so(results):
    for key in ("K03", "K07", "K08"):
        assert indicators.reach(key) == (
            "No global filter reaches this indicator.")
    assert indicators.reach("K18") == (
        "Filtered by rate code on every row. Not filtered by pickup month, "
        "source file, pickup borough, role, payment type, vendor.")
    assert indicators.reach("K09").startswith(
        "Filtered by role on the airport_role rows. Not filtered by")
    for key, shown in views(results).items():
        assert shown.notes[-1] == indicators.reach(key)


def test_no_reference_value_or_month_is_hardcoded():
    for name in ("indicators.py", "dashboard.py"):
        source = (ROOT / name).read_text(encoding="utf-8")
        assert not re.findall(r"\b20\d\d-\d\d\b", source), name
        assert not re.findall(r"(?<![.\w])\d{4,}", source), name


def test_the_synthetic_results_are_rebuilt_for_each_test(results):
    assert results == synthetic()
    assert results is not synthetic()
