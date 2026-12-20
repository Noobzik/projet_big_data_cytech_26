"""Profile the certified cleaned months for the dashboard indicators."""

import marimo

__generated_with = "0.24.2"
app = marimo.App()


@app.cell
def _():
    from collections import Counter
    from datetime import datetime, timedelta
    from decimal import Decimal

    import marimo as mo
    import pyarrow as pa
    import pyarrow.compute as pc

    import cleaned_months

    return Counter, Decimal, cleaned_months, datetime, mo, pa, pc, timedelta


@app.cell
def _(mo):
    mo.md("""
    # Cleaned Months for the Dashboard Indicators

    This notebook is the exploration of roadmap task M5.1. It reads the
    cleaned months 2026-05, 2026-06, and 2026-07 of interface I9 through
    `cleaned_months.py`. Each read applies the four reader checks, reads
    exactly the files that the receipt lists, and applies the checks again.
    The notebook also requires, at every read, the receipt that the first
    certification of the month returned.

    The reconciliation compares the rows read with values recorded by the
    cleaned data contract, the publication receipts, the dimensional model,
    the warehouse load of M4.3, and the analytical queries of M4.4. A failed
    check or a different value stops the notebook with its exception, before
    any profile.

    Each later section profiles one business question of
    `docs/dimensional-model.md` with the rules of that question, and
    reads only the columns it needs. The catalog
    `docs/dashboard-indicators.md` records the indicators that these
    profiles select. The notebook writes nothing and
    reads no warehouse table. Apart from the reconciliation of
    `total_amount` by pickup month, it does not profile `total_amount` or
    `fare_amount` against pickup time, zones, or passenger count, which
    belong to the prediction tasks.
    """)
    return


@app.cell
def _(Decimal, datetime, mo, pa, pc, timedelta):
    MONTHS = ("2026-05", "2026-06", "2026-07")
    CALENDAR = (datetime(2026, 5, 1), datetime(2026, 8, 1))
    CALENDAR_DAYS = tuple(
        CALENDAR[0].date() + timedelta(days=offset)
        for offset in range((CALENDAR[1] - CALENDAR[0]).days))
    ZERO = pa.scalar(Decimal("0.00"), pa.decimal128(12, 2))
    NON_GEOGRAPHIC = (264, 265)
    REVIEW_MARKER = "above_review_marker:trip_distance"
    FLEX_FARE_NULLS = ("passenger_count", "RatecodeID", "store_and_fwd_flag",
                       "congestion_surcharge", "airport_fee")
    AMOUNTS = ("fare_amount", "extra", "mta_tax", "tip_amount",
               "tolls_amount", "improvement_surcharge", "total_amount",
               "congestion_surcharge", "airport_fee", "cbd_congestion_fee")
    NULLABLE = (
        "VendorID", "tpep_pickup_datetime", "tpep_dropoff_datetime",
        "passenger_count", "trip_distance", "RatecodeID",
        "store_and_fwd_flag", "PULocationID", "DOLocationID", "payment_type",
        *AMOUNTS, "request_source", "trip_duration_seconds")
    DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday",
                 "Saturday", "Sunday")
    VENDORS = {1: "Creative Mobile Technologies", 2: "Curb Mobility",
               6: "Myle Technologies", 7: "Helix"}
    RATE_CODES = {1: "Standard", 2: "JFK", 3: "Newark",
                  4: "Nassau or Westchester", 5: "Negotiated", 6: "Group",
                  99: "Null/unknown"}
    PAYMENT_TYPES = {0: "Flex Fare", 1: "Credit card", 2: "Cash",
                     3: "No charge", 4: "Dispute", 5: "Unknown", 6: "Voided"}
    AIRPORTS = {1: "Newark Airport", 132: "JFK Airport",
                138: "LaGuardia Airport"}

    def month_bounds(month):
        """Return the first instant of a month and of the next one."""
        year, number = (int(part) for part in month.split("-"))
        return (datetime(year, number, 1),
                datetime(year + number // 12, number % 12 + 1, 1))

    def between(values, bounds):
        """Mask the timestamps from the first bound to the second, excluded."""
        start, end = (pa.scalar(bound, pa.timestamp("us")) for bound in bounds)
        return pc.and_(pc.greater_equal(values, start), pc.less(values, end))

    def count(mask):
        """Count the true values of a mask, NULL values excluded."""
        return pc.sum(mask).as_py() or 0

    def value_counts(values):
        """Count each distinct value, NULL included."""
        return {row["values"]: row["counts"]
                for row in pc.value_counts(values).to_pylist()}

    def expect(name, expected, measured):
        """Raise ValueError when the measured value is not the expected one."""
        if measured != expected:
            raise ValueError(
                f"{name}: expected {expected}, measured {measured}")

    def fraction(part, whole):
        """Divide two counts, None when the whole is zero."""
        return part / whole if whole else None

    def label(code, names):
        """Name a code, with the groups of the join policy for the others."""
        if code is None:
            return "(missing)"
        return names.get(code, "(unrecognized)")

    def show(value):
        """Format a measured value for a table."""
        if value is None:
            return "NULL"
        if isinstance(value, bool):
            return str(value).lower()
        if isinstance(value, float):
            return f"{value:,.4f}"
        if isinstance(value, (int, Decimal)):
            return f"{value:,}"
        return str(value)

    def table(header, rows):
        """Render rows as a Markdown table, values aligned right."""
        lines = ["| " + " | ".join(header) + " |",
                 "|---|" + "---:|" * (len(header) - 1)]
        lines += ["| " + " | ".join(show(value) for value in row) + " |"
                  for row in rows]
        return mo.md("\n".join(lines))

    return (
        AIRPORTS,
        AMOUNTS,
        CALENDAR,
        CALENDAR_DAYS,
        DAY_NAMES,
        FLEX_FARE_NULLS,
        MONTHS,
        NON_GEOGRAPHIC,
        NULLABLE,
        PAYMENT_TYPES,
        RATE_CODES,
        REVIEW_MARKER,
        VENDORS,
        ZERO,
        between,
        count,
        expect,
        fraction,
        label,
        month_bounds,
        table,
        value_counts,
    )


@app.cell
def _(MONTHS, cleaned_months, mo, table):
    filesystem, bucket = cleaned_months.from_environment()
    receipts = {month: cleaned_months.certified(month, filesystem, bucket)
                for month in MONTHS}

    def read_file(month, columns):
        """Read columns of one month that still has its first receipt."""
        rows = cleaned_months.read_month(month, filesystem, bucket, columns)
        if cleaned_months.certified(month, filesystem, bucket) != receipts[
                month]:
            raise ValueError(f"{month} changed after its first certification")
        return rows

    mo.vstack([
        mo.md("""
        ## Certified Months

        The four reader checks passed for each month. The receipts below
        are the ones that every later read must find again.
        """),
        table(
            ["source_month", "Listed files", "Listed bytes", "cleaned.rows",
             "rows.accepted", "completedAt"],
            [(month, len(receipt["cleaned"]["objects"]),
              sum(o["bytes"] for o in receipt["cleaned"]["objects"]),
              receipt["cleaned"]["rows"], receipt["rows"]["accepted"],
              receipt["completedAt"])
             for month, receipt in receipts.items()]),
    ])
    return read_file, receipts


@app.cell
def _(
    CALENDAR,
    Counter,
    Decimal,
    FLEX_FARE_NULLS,
    MONTHS,
    REVIEW_MARKER,
    ZERO,
    between,
    count,
    mo,
    month_bounds,
    pa,
    pc,
    read_file,
    receipts,
    table,
):
    def _measure(month, rows):
        pickup = rows["tpep_pickup_datetime"]
        total = rows["total_amount"]
        distance = rows["trip_distance"]
        flex = pc.equal(rows["payment_type"], 0)
        five_nulls = flex
        for name in FLEX_FARE_NULLS:
            five_nulls = pc.and_(five_nulls, pc.is_null(rows[name]))
        outside = pc.invert(between(pickup, CALENDAR))
        flagged = rows.select(["quality_flags", "trip_distance"]).filter(
            pc.greater(pc.list_value_length(rows["quality_flags"]), 0)
        ).to_pylist()
        flags = Counter(
            flag for row in flagged for flag in row["quality_flags"])
        by_pickup_month = {}
        for calendar_month in MONTHS:
            in_month = between(pickup, month_bounds(calendar_month))
            by_pickup_month[calendar_month] = (
                count(in_month),
                pc.sum(pc.filter(total, in_month)).as_py() or Decimal("0.00"))
        return {
            "rows": rows.num_rows,
            "amount_type": str(rows.schema.field("total_amount").type),
            "flex": count(flex),
            "five_nulls": count(five_nulls),
            "null_pickup": pickup.null_count,
            "outside_file_month": count(
                pc.invert(between(pickup, month_bounds(month)))),
            "zero_distance": count(pc.equal(distance, 0)),
            "above_1000": count(pc.greater(distance, 1000)),
            "zero_passengers": count(pc.equal(rows["passenger_count"], 0)),
            "negative_total": count(pc.less(total, ZERO)),
            "null_total": total.null_count,
            "pickup_264": count(pc.equal(rows["PULocationID"], 264)),
            "pickup_265": count(pc.equal(rows["PULocationID"], 265)),
            "total_amount": pc.sum(total).as_py(),
            "flags": flags,
            "flag_occurrences": sum(flags.values()),
            "flagged_trips": len(flagged),
            "marked_above_1000": sum(
                1 for row in flagged
                if REVIEW_MARKER in row["quality_flags"]
                and row["trip_distance"] > 1000),
            "outside_calendar": count(outside),
            "outside_calendar_total": pc.sum(
                pc.filter(total, outside)).as_py() or Decimal("0.00"),
            "by_pickup_month": by_pickup_month,
        }

    _columns = ["tpep_pickup_datetime", "passenger_count", "trip_distance",
                "RatecodeID", "store_and_fwd_flag", "PULocationID",
                "payment_type", "total_amount", "congestion_surcharge",
                "airport_fee", "quality_flags"]
    measured = {month: _measure(month, read_file(month, _columns))
                for month in MONTHS}

    def _files(values, total=True):
        result = dict(zip(MONTHS, values))
        return {**result, "total": sum(values)} if total else result

    def _measured(key, total=True):
        return _files([measured[month][key] for month in MONTHS], total)

    def _flag(name):
        return _files([measured[month]["flags"][name] for month in MONTHS])

    def _pickup_month(month, index):
        return {"total": sum(measured[file]["by_pickup_month"][month][index]
                             for file in MONTHS)}

    _baseline = "Contract, measured baseline"
    _receipt = "Publication receipt"
    _model = "Dimensional model"
    _load = "Warehouse load, M4.3"
    _queries = "BQ1 and BQ6 results, M4.4"
    _known = {"dropoff_before_pickup", "pickup_outside_source_month",
              REVIEW_MARKER}
    _checks = [
        ("Rows", _baseline, _files([4_090_836, 3_837_248, 3_530_109]),
         _measured("rows")),
        ("Rows, against rows.accepted", _receipt,
         _files([receipts[month]["rows"]["accepted"] for month in MONTHS]),
         _measured("rows")),
        ("Rows, against cleaned.rows", _receipt,
         _files([receipts[month]["cleaned"]["rows"] for month in MONTHS]),
         _measured("rows")),
        ("Type of total_amount", "Contract, published row",
         _files(["decimal128(12, 2)"] * 3, total=False),
         _measured("amount_type", total=False)),
        ("Flex Fare trips, payment_type 0", _baseline,
         _files([955_371, 1_013_500, 969_727]), _measured("flex")),
        ("Flex Fare trips with the five NULLs", _baseline,
         _files([955_371, 1_013_500, 969_727]), _measured("five_nulls")),
        ("Trips without a pickup", _model, _files([0, 0, 0]),
         _measured("null_pickup")),
        ("Pickup outside the file month", _baseline,
         _files([14, 17, 46]), _measured("outside_file_month")),
        ("trip_distance = 0", _baseline,
         _files([113_031, 128_106, 128_322]), _measured("zero_distance")),
        ("trip_distance above 1,000 miles", _baseline,
         _files([64, 67, 61]), _measured("above_1000")),
        ("passenger_count = 0", _baseline,
         _files([12_533, 10_416, 8_602]), _measured("zero_passengers")),
        ("Negative total_amount", _baseline,
         _files([14_877, 14_312, 14_699]), _measured("negative_total")),
        ("NULL total_amount", _baseline, _files([0, 0, 0]),
         _measured("null_total")),
        ("Pickup zone 264", _baseline, _files([4_734, 4_175, 3_828]),
         _measured("pickup_264")),
        ("Pickup zone 265", _baseline, _files([1_752, 2_394, 2_372]),
         _measured("pickup_265")),
        ("dropoff_before_pickup", _load, _files([0, 1, 1]),
         _flag("dropoff_before_pickup")),
        ("pickup_outside_source_month", _load, _files([14, 17, 46]),
         _flag("pickup_outside_source_month")),
        ("above_review_marker:trip_distance", _load, _files([64, 67, 61]),
         _flag(REVIEW_MARKER)),
        ("Marker on a distance above 1,000 miles", "Contract, quality flags",
         _files([64, 67, 61]), _measured("marked_above_1000")),
        ("Other flag identifiers", _baseline, _files([0, 0, 0]),
         _files([sum(n for flag, n in measured[month]["flags"].items()
                     if flag not in _known) for month in MONTHS])),
        ("Flag occurrences", _load, _files([78, 85, 108]),
         _measured("flag_occurrences")),
        ("Flagged trips", _load, _files([78, 85, 108]),
         _measured("flagged_trips")),
        ("Sum of total_amount, USD", _load,
         _files([Decimal("124709721.43"), Decimal("117093902.13"),
                 Decimal("106056209.55")]),
         _measured("total_amount")),
        ("Pickups outside 1 May to 31 July 2026", _model,
         _files([13, 16, 39]), _measured("outside_calendar")),
        ("Their total_amount, USD", _queries,
         {"total": Decimal("2283.56")},
         {"total": _measured("outside_calendar_total")["total"]}),
        ("Pickups from 1 May to 31 July 2026", _model,
         {"total": 11_458_125},
         {"total": sum(_pickup_month(month, 0)["total"]
                       for month in MONTHS)}),
        ("Trips with a pickup in 2026-05", _queries, {"total": 4_090_823},
         _pickup_month("2026-05", 0)),
        ("Trips with a pickup in 2026-06", _queries, {"total": 3_837_239},
         _pickup_month("2026-06", 0)),
        ("Trips with a pickup in 2026-07", _queries, {"total": 3_530_063},
         _pickup_month("2026-07", 0)),
        ("total_amount with a pickup in 2026-05, USD", _queries,
         {"total": Decimal("124709160.83")}, _pickup_month("2026-05", 1)),
        ("total_amount with a pickup in 2026-06, USD", _queries,
         {"total": Decimal("117093650.68")}, _pickup_month("2026-06", 1)),
        ("total_amount with a pickup in 2026-07, USD", _queries,
         {"total": Decimal("106054738.04")}, _pickup_month("2026-07", 1)),
    ]

    def _evaluate(checks):
        rows, differences = [], []
        for name, source, expected, found in checks:
            for key, value in expected.items():
                if found.get(key) != value:
                    differences.append(
                        f"{name} ({key}): expected {value}, "
                        f"measured {found.get(key)}")
            rows.append([name, source]
                        + [found.get(key, "-") for key in (*MONTHS, "total")]
                        + ["equal" if expected.items() <= found.items()
                           else "differs"])
        return rows, differences

    _rows, _differences = _evaluate(_checks)
    if _differences:
        raise ValueError("the reconciliation differs from the recorded "
                         "values: " + "; ".join(_differences))
    trips_by_file = {month: measured[month]["rows"] for month in MONTHS}
    all_trips = sum(trips_by_file.values())
    flag_totals = sum((measured[month]["flags"] for month in MONTHS),
                      Counter())

    def per_file(columns, measure):
        """Apply a measure to each certified month, one month at a time."""
        return {month: measure(month, read_file(month, columns))
                for month in MONTHS}

    def read(columns):
        """Read columns of the three certified months as one table."""
        return pa.concat_tables(
            [read_file(month, columns) for month in MONTHS])
    mo.vstack([
        mo.md(f"""
        ## Reconciliation

        Every value below equals the value recorded in its source. Counts
        are exact. Amounts are `decimal128(12, 2)` values summed exactly in
        PyArrow and compared at cent precision. The {len(_checks)} checks
        passed. Months by pickup follow the calendar of `dw.dim_date`, from
        1 May to 31 July 2026.
        """),
        table(["Measure", "Source", *MONTHS, "Total", "Result"], _rows),
    ])
    return all_trips, flag_totals, measured, per_file, read, trips_by_file


@app.cell
def _(
    CALENDAR,
    CALENDAR_DAYS,
    MONTHS,
    all_trips,
    between,
    expect,
    measured,
    mo,
    pa,
    pc,
    read,
    table,
    value_counts,
):
    def _profile():
        pickup = read(["tpep_pickup_datetime"])["tpep_pickup_datetime"]
        inside = between(pickup, CALENDAR)
        days = value_counts(pc.cast(pc.filter(pickup, inside), pa.date32()))
        outside = value_counts(
            pc.cast(pc.filter(pickup, pc.invert(inside)), pa.date32()))
        return {day: days.get(day, 0) for day in CALENDAR_DAYS}, outside

    _days, _outside = _profile()
    _months = {month: sum(n for day, n in _days.items()
                          if day.isoformat()[:7] == month)
               for month in MONTHS}
    _without = sum(_outside.values())
    _lengths = {month: sum(1 for day in _days if day.isoformat()[:7] == month)
                for month in MONTHS}
    _ranges = {
        "Before 2026": [d for d in _outside if d.year < 2026],
        "April 2026": [d for d in _outside if d.isoformat()[:7] == "2026-04"],
        "August 2026": [d for d in _outside if d.isoformat()[:7] == "2026-08"],
    }
    _range_trips = {name: sum(_outside[d] for d in dates)
                    for name, dates in _ranges.items()}
    _busiest = max(_days.items(), key=lambda item: (item[1], item[0]))
    _quietest = min(_days.items(), key=lambda item: (item[1], item[0]))
    expect("BQ1 trips with and without a date key", all_trips,
           sum(_days.values()) + _without)
    expect("BQ1 trips without a date key",
           sum(measured[m]["outside_calendar"] for m in MONTHS), _without)
    expect("BQ1 pickups outside the calendar",
           {"Before 2026": 4, "April 2026": 26, "August 2026": 38},
           _range_trips)
    expect("BQ1 dates outside the calendar", len(_outside),
           sum(len(dates) for dates in _ranges.values()))
    bq01 = {"days": _days, "months": _months, "without_date_key": _without,
            "busiest": _busiest, "quietest": _quietest}
    mo.vstack([
        mo.md("""
        ## BQ1. Trips per Day and per Month

        Activity uses the pickup timestamp, never `source_month`. A trip
        whose pickup date lies outside the calendar has no date key and is
        counted beside the result.
        """),
        table(["Pickup month", "Trips", "Days", "Trips per day"],
              [(month, n, _lengths[month], f"{n / _lengths[month]:,.0f}")
               for month, n in _months.items()]
              + [("Without a date key", _without, "-", "-")]),
        table(["Days", "Days without a trip", "Quietest day", "Trips",
               "Busiest day", "Trips"],
              [(len(_days), sum(1 for n in _days.values() if n == 0),
                f"{_quietest[0]} {_quietest[0]:%A}", _quietest[1],
                f"{_busiest[0]} {_busiest[0]:%A}", _busiest[1])]),
        table(["Pickups outside the calendar", "Trips", "First date",
               "Last date"],
              [(name, _range_trips[name], min(dates), max(dates))
               for name, dates in _ranges.items()]),
        mo.md(f"""
        Every one of the {len(_days)} calendar days holds trips, from
        {_quietest[1]:,} to {_busiest[1]:,}. The daily series is complete, so
        a line over the days shows it without gaps (K01), and the three
        months fit bars (K02). Both display the {_without} trips without a
        date key beside the chart, as BQ1 counts them.
        """),
    ])
    return (bq01,)


@app.cell
def _(
    CALENDAR,
    CALENDAR_DAYS,
    Counter,
    DAY_NAMES,
    all_trips,
    bq01,
    between,
    expect,
    mo,
    pa,
    pc,
    read,
    table,
):
    def _profile():
        pickup = read(["tpep_pickup_datetime"])["tpep_pickup_datetime"]
        pickup = pc.filter(pickup, between(pickup, CALENDAR))
        cells = pa.table({
            "day": pc.day_of_week(pickup, count_from_zero=False,
                                  week_start=1),
            "hour": pc.hour(pickup),
        }).group_by(["day", "hour"]).aggregate([([], "count_all")])
        return {(row["day"], row["hour"]): row["count_all"]
                for row in cells.to_pylist()}

    _trips = _profile()
    _days = Counter(day.isoweekday() for day in CALENDAR_DAYS)
    _cells = {(day, hour): (_trips.get((day, hour), 0), _days[day])
              for day in range(1, 8) for hour in range(24)}
    _rate = {key: trips / days for key, (trips, days) in _cells.items()}
    _high = max(_rate, key=_rate.get)
    _low = min(_rate, key=_rate.get)
    expect("BQ2 weekday hours with trips", 168,
           sum(1 for n in _trips.values() if n > 0))
    expect("BQ2 trips with a date key", all_trips - bq01["without_date_key"],
           sum(_trips.values()))
    bq02 = {"cells": _cells, "days": dict(_days), "high": _high, "low": _low}
    mo.vstack([
        mo.md("""
        ## BQ2. Mean Trips per Weekday and Pickup Hour

        Trips of each weekday and hour are divided by the number of calendar
        days with that weekday. The three calendar months are the three
        source months, so no trip with a date key lies outside them.
        """),
        table(["Weekday", "Days"],
              [(DAY_NAMES[day - 1], _days[day]) for day in range(1, 8)]),
        table(["Weekday", *(str(hour) for hour in range(24))],
              [(DAY_NAMES[day - 1],
                *(f"{_rate[(day, hour)]:,.0f}" for hour in range(24)))
               for day in range(1, 8)]),
        table(["Cell", "Weekday", "Hour", "Trips", "Days", "Trips per day"],
              [(name, DAY_NAMES[key[0] - 1], key[1], *_cells[key],
                f"{_rate[key]:,.2f}")
               for name, key in (("Highest", _high), ("Lowest", _low))]),
        mo.md(f"""
        All 168 cells hold trips. The mean ranges from
        {_rate[_low]:,.0f} to {_rate[_high]:,.0f} trips per day, so a
        heatmap of weekdays by hours shows the pattern (K03). Fridays count
        {_days[5]} days and the other weekdays {_days[1]}, which the
        division by days absorbs.
        """),
    ])
    return (bq02,)


@app.cell
def _(NON_GEOGRAPHIC, all_trips, expect, flag_totals, measured, mo, read,
      table, value_counts, MONTHS):
    def _profile():
        zones = read(["PULocationID", "DOLocationID"])
        return {role: value_counts(zones[column])
                for role, column in (("Pickup", "PULocationID"),
                                     ("Drop-off", "DOLocationID"))}

    def _tail(counts, share):
        total, running = sum(counts), 0
        for index, n in enumerate(counts, start=1):
            running += n
            if running >= share * total:
                return index
        return len(counts)

    _roles = _profile()
    _summary, _apart, _top = [], [], []
    for _role, _counts in _roles.items():
        _column = "PULocationID" if _role == "Pickup" else "DOLocationID"
        _geographic = sorted(
            (n for zone, n in _counts.items()
             if zone is not None and zone not in NON_GEOGRAPHIC),
            reverse=True)
        _summary.append((
            _role, len(_geographic), 263 - len(_geographic),
            _tail(_geographic, 0.5), _tail(_geographic, 0.8),
            _tail(_geographic, 0.95), sum(1 for n in _geographic if n < 100)))
        _apart.append((
            _role, _counts.get(264, 0), _counts.get(265, 0),
            _counts.get(None, 0), flag_totals[f"unrecognized_zone:{_column}"]))
        _top.append((_role, ", ".join(
            f"{zone} ({n:,})" for zone, n in sorted(
                ((z, n) for z, n in _counts.items()
                 if z is not None and z not in NON_GEOGRAPHIC),
                key=lambda item: (-item[1], item[0]))[:5])))
        expect(f"BQ3 {_role} trips", all_trips, sum(_counts.values()))
        expect(f"BQ3 {_role} zone keys below 1", [],
               sorted(z for z in _counts if z is not None and z < 1))
        expect(f"BQ3 {_role} zone keys above 265", [],
               sorted(z for z in _counts if z is not None and z > 265))
    expect("BQ3 pickups in zone 264",
           sum(measured[m]["pickup_264"] for m in MONTHS), _apart[0][1])
    expect("BQ3 pickups in zone 265",
           sum(measured[m]["pickup_265"] for m in MONTHS), _apart[0][2])
    expect("BQ3 missing and unrecognized zone keys",
           {"Pickup": (0, 0), "Drop-off": (0, 0)},
           {row[0]: (row[3], row[4]) for row in _apart})
    bq03 = {role: counts for role, counts in _roles.items()}
    mo.vstack([
        mo.md("""
        ## BQ3. Trips per Zone, Borough, and Service Zone

        Each role counts every trip. Zones 264 (Unknown) and 265 (Outside of
        NYC) match the lookup but are not geographic, so they stay apart
        from the 263 geographic zones. Missing keys are NULL, and
        unrecognized keys carry an `unrecognized_zone` flag.
        """),
        table(["Role", "Geographic zones with trips", "Without trips",
               "Zones for 50% of trips", "80%", "95%",
               "Zones under 100 trips"], _summary),
        table(["Role", "Zone 264", "Zone 265", "(missing)",
               "(unrecognized)"], _apart),
        table(["Role", "Five busiest geographic zones, trips"], _top),
        mo.md(f"""
        Few zones hold most trips and a long tail holds few: the zone level
        needs a map of the geographic zones for each role (K04), and the
        borough and service-zone levels fit bars (K05). Zone 1 is the only
        zone of the borough EWR, 264 the only one of Unknown, and 265 the
        only one of N/A, so these borough groups equal their zone. Zones 264
        and 265 hold {_apart[0][1] + _apart[0][2]:,} pickups and
        {_apart[1][1] + _apart[1][2]:,} drop-offs and form their own table
        with the missing and unrecognized groups, all empty in these files
        (K06).
        """),
    ])
    return (bq03,)


@app.cell
def _(NON_GEOGRAPHIC, all_trips, expect, mo, pa, pc, read, table):
    def _profile():
        trips = read(["PULocationID", "DOLocationID", "trip_distance"])
        trips = trips.append_column("above", pc.cast(
            pc.greater(trips["trip_distance"], 1000), pa.int64()))
        flows = trips.group_by(["PULocationID", "DOLocationID"]).aggregate([
            ([], "count_all"), ("trip_distance", "count"),
            ("trip_distance", "sum"), ("above", "sum")])
        return sorted(flows.to_pylist(), key=lambda row: (
            -row["count_all"], row["PULocationID"], row["DOLocationID"]))

    _flows = _profile()

    def _geographic(row):
        return (row["PULocationID"] not in NON_GEOGRAPHIC
                and row["DOLocationID"] not in NON_GEOGRAPHIC)

    _trips = [row["count_all"] for row in _flows]
    _apart = [row for row in _flows if not _geographic(row)]
    _top = [row for row in _flows if _geographic(row)][:10]
    expect("BQ4 flows without a zone key", 0,
           sum(1 for row in _flows if row["PULocationID"] is None
               or row["DOLocationID"] is None))
    expect("BQ4 trips", all_trips, sum(_trips))
    expect("BQ4 distances above the review marker", 192,
           sum(row["above_sum"] for row in _flows))
    bq04 = {"flows": _flows}
    mo.vstack([
        mo.md("""
        ## BQ4. Zone-to-Zone and Borough-to-Borough Flows

        A flow needs both zone keys matched, which every trip of these files
        has. A flow with zone 264 or 265 keeps its trips but has no mean
        distance and stays out of maps. Means include zero distances.
        """),
        table(["Flows with trips", "Geographic flows", "Flows with 264 or 265",
               "Their trips", "Trips inside one zone"],
              [(len(_flows), len(_flows) - len(_apart), len(_apart),
                sum(row["count_all"] for row in _apart),
                sum(row["count_all"] for row in _flows
                    if row["PULocationID"] == row["DOLocationID"]))]),
        table(["n", "Share of trips in the n busiest flows",
               "Flows with at least n trips"],
              [(n, sum(_trips[:n]) / all_trips,
                sum(1 for trips in _trips if trips >= n))
               for n in (10, 100, 1_000, 10_000)]),
        table(["Pickup zone", "Drop-off zone", "Trips", "Mean trip_distance",
               "Coverage", "Above the review marker"],
              [(row["PULocationID"], row["DOLocationID"], row["count_all"],
                f"{row['trip_distance_sum'] / row['trip_distance_count']:.2f}",
                row["trip_distance_count"] / row["count_all"],
                row["above_sum"])
               for row in _top]),
        mo.md(f"""
        The {len(_flows):,} flows are far too many to draw at once, and the
        ten busiest carry only {sum(_trips[:10]) / all_trips:.4f} of the
        trips. The zone level is a table of the busiest flows in the order
        of BQ4 (K07), and the borough level, with eight boroughs per role,
        fits a heatmap (K08). Flows with zone 264 or 265 stay in the tables
        with their own mark and out of any map.
        """),
    ])
    return (bq04,)


@app.cell
def _(AIRPORTS, RATE_CODES, ZERO, expect, label, mo, pa, pc, per_file,
      table, value_counts):
    def _airport_trips(month, rows):
        zones = pa.array(list(AIRPORTS), pa.int32())
        return rows.filter(pc.or_(
            pc.is_in(rows["PULocationID"], value_set=zones),
            pc.is_in(rows["DOLocationID"], value_set=zones)))

    _trips = pa.concat_tables(per_file(
        ["PULocationID", "DOLocationID", "RatecodeID", "airport_fee"],
        _airport_trips).values())
    _zones = pa.array(list(AIRPORTS), pa.int32())

    def _describe(rows):
        fee = rows["airport_fee"]
        return {"trips": rows.num_rows,
                "fee_values": rows.num_rows - fee.null_count,
                "fee_sum": pc.sum(fee).as_py(),
                "fee_positive": pc.sum(pc.greater(fee, ZERO)).as_py() or 0,
                "rate_codes": value_counts(rows["RatecodeID"])}

    _roles = {}
    for _zone in AIRPORTS:
        for _role, _column in (("Pickup", "PULocationID"),
                               ("Drop-off", "DOLocationID")):
            _roles[(_zone, _role)] = _describe(
                _trips.filter(pc.equal(_trips[_column], _zone)))
    _total = _describe(_trips)
    _both = _trips.filter(pc.and_(
        pc.is_in(_trips["PULocationID"], value_set=_zones),
        pc.is_in(_trips["DOLocationID"], value_set=_zones))).num_rows
    _role_trips = sum(row["trips"] for row in _roles.values())
    expect("BQ5 eligible trips", 945_874, _total["trips"])
    expect("BQ5 trips with an airport at both ends", 40_943, _both)
    expect("BQ5 role rows", 986_817, _role_trips)
    expect("BQ5 role rows against eligible trips and both ends",
           _total["trips"] + _both, _role_trips)
    _codes = sorted({code for row in _roles.values()
                     for code in row["rate_codes"]},
                    key=lambda code: (code is None, code))
    bq05 = {"roles": _roles, "total": _total, "both": _both}
    mo.vstack([
        mo.md("""
        ## BQ5. Trips and Fees at JFK, LaGuardia, and Newark

        An airport zone has the service zone Airports or EWR: zones 132 and
        138, and zone 1, as the zone rows of `exo3_sql_olap/insertion.sql`
        give them. A trip counts once in each role whose zone is an airport,
        so the role rows overlap. The dimensional model records 945,874
        eligible trips, 40,943 with an airport at both ends, and 986,817
        role rows.
        """),
        table(["Airport", "Role", "Trips", "airport_fee sum, USD",
               "Coverage", "Incomplete", "Trips with a fee above 0"],
              [(AIRPORTS[zone], role, row["trips"], row["fee_sum"],
                row["fee_values"] / row["trips"],
                row["fee_values"] < row["trips"], row["fee_positive"])
               for (zone, role), row in _roles.items()]
              + [("Every eligible trip, once", "-", _total["trips"],
                  _total["fee_sum"], _total["fee_values"] / _total["trips"],
                  _total["fee_values"] < _total["trips"],
                  _total["fee_positive"])]),
        table(["Airport", "Role",
               *(f"{code} {label(code, RATE_CODES)}" if code is not None
                 else "(missing)" for code in _codes)],
              [(AIRPORTS[zone], role,
                *(row["rate_codes"].get(code, 0) for code in _codes))
               for (zone, role), row in _roles.items()]),
        mo.md(f"""
        Six airport and role rows, plus the total, fit bars of trips with a
        table of fees (K09). Flex Fare trips have no `airport_fee`, so every
        fee sum has a coverage below 1 and is labeled incomplete: over the
        eligible trips, {_total['fee_values'] / _total['trips']:.4f}. The
        rate codes split each row into a few groups, missing included, which
        stacked bars per airport and role show (K10).
        """),
    ])
    return (bq05,)


@app.cell
def _(
    AMOUNTS,
    Decimal,
    MONTHS,
    ZERO,
    all_trips,
    count,
    expect,
    measured,
    mo,
    pc,
    per_file,
    table,
):
    def _measure(month, rows):
        stats = {}
        for name in AMOUNTS:
            values = rows[name]
            bounds = pc.min_max(values).as_py()
            stats[name] = {
                "sum": pc.sum(values).as_py(),
                "values": rows.num_rows - values.null_count,
                "zeros": count(pc.equal(values, ZERO)),
                "negatives": count(pc.less(values, ZERO)),
                "min": bounds["min"], "max": bounds["max"]}
        components = [name for name in AMOUNTS if name != "total_amount"]
        rebuilt = rows[components[0]]
        for name in components[1:]:
            rebuilt = pc.add(rebuilt, rows[name])
        stats["differs"] = count(pc.not_equal(rebuilt, rows["total_amount"]))
        return stats

    _files = per_file(list(AMOUNTS), _measure)
    _amounts = {}
    for _name in AMOUNTS:
        _parts = [_files[month][_name] for month in MONTHS]
        _amounts[_name] = {
            "sum": sum(part["sum"] for part in _parts),
            "values": sum(part["values"] for part in _parts),
            "zeros": sum(part["zeros"] for part in _parts),
            "negatives": sum(part["negatives"] for part in _parts),
            "min": min(part["min"] for part in _parts),
            "max": max(part["max"] for part in _parts)}
    _flex = sum(measured[month]["flex"] for month in MONTHS)
    _differs = {month: _files[month]["differs"] for month in MONTHS}
    _incomplete = {name for name, row in _amounts.items()
                   if row["values"] < all_trips}
    expect("BQ6 total_amount sum, USD",
           sum(measured[month]["total_amount"] for month in MONTHS),
           _amounts["total_amount"]["sum"])
    expect("BQ6 incomplete amounts", {"congestion_surcharge", "airport_fee"},
           _incomplete)
    expect("BQ6 values of the incomplete amounts",
           {name: all_trips - _flex for name in _incomplete},
           {name: _amounts[name]["values"] for name in _incomplete})
    expect("BQ6 trips whose components differ from total_amount",
           {"2026-05": 551_811, "2026-06": 508_817, "2026-07": 507_150},
           _differs)
    expect("BQ6 largest absolute amount, USD", Decimal("7053.50"),
           max(max(abs(row["min"]), abs(row["max"]))
               for row in _amounts.values()))
    bq06 = {"amounts": _amounts, "differs": _differs}
    mo.vstack([
        mo.md("""
        ## BQ6. Amounts and Their Components

        Each amount is summed exactly over every trip, negative amounts
        included. `total_amount` is the reported total. It excludes cash
        tips and is never rebuilt from its components.
        """),
        table(["Amount", "Sum, USD", "Coverage", "Incomplete", "NULL",
               "Zero", "Negative", "Minimum", "Maximum"],
              [(name, row["sum"], row["values"] / all_trips,
                row["values"] < all_trips, all_trips - row["values"],
                row["zeros"], row["negatives"], row["min"], row["max"])
               for name, row in _amounts.items()]),
        table(["Pickup month", "Trips", "total_amount sum, USD"],
              [(month,
                sum(measured[file]["by_pickup_month"][month][0]
                    for file in MONTHS),
                sum(measured[file]["by_pickup_month"][month][1]
                    for file in MONTHS))
               for month in MONTHS]),
        table(["source_month", "Nine components present, sum different "
               "from total_amount"],
              [(month, n) for month, n in _differs.items()]),
        mo.md(f"""
        Only `congestion_surcharge` and `airport_fee` are incomplete: the
        {_flex:,} Flex Fare trips have no value, so both sums are labeled
        incomplete with a coverage of {(all_trips - _flex) / all_trips:.4f}.
        On {sum(_differs.values()):,} trips the nine components do not add up
        to `total_amount`, as the contract measured, so the components are
        bars beside the total and never stacked into it (K11). The same
        sums by pickup hour and pickup borough fit a line and bars (K12).
        """),
    ])
    return (bq06,)


@app.cell
def _(
    MONTHS,
    PAYMENT_TYPES,
    all_trips,
    between,
    expect,
    label,
    measured,
    mo,
    month_bounds,
    per_file,
    table,
    value_counts,
):
    def _measure(month, rows):
        codes = rows.group_by("payment_type").aggregate([
            ([], "count_all"), ("total_amount", "sum"),
            ("total_amount", "count")]).to_pylist()
        months = {
            calendar_month: value_counts(rows.filter(between(
                rows["tpep_pickup_datetime"],
                month_bounds(calendar_month)))["payment_type"])
            for calendar_month in MONTHS}
        return codes, months

    _files = per_file(["payment_type", "total_amount", "tpep_pickup_datetime"],
                      _measure)
    _codes = {}
    for _rows, _ in _files.values():
        for _row in _rows:
            _trips, _sum, _values = _codes.get(_row["payment_type"],
                                               (0, 0, 0))
            _codes[_row["payment_type"]] = (
                _trips + _row["count_all"],
                _sum + _row["total_amount_sum"],
                _values + _row["total_amount_count"])
    _order = sorted(_codes, key=lambda code: (code is None, code))
    _months = {month: {code: sum(_files[file][1][month].get(code, 0)
                                 for file in MONTHS)
                       for code in _order}
               for month in MONTHS}
    _shares = {
        month: {code: n / sum(counts.values()) for code, n in counts.items()}
        for month, counts in _months.items()}
    _flex = sum(measured[month]["flex"] for month in MONTHS)
    expect("BQ7 trips", all_trips, sum(row[0] for row in _codes.values()))
    expect("BQ7 total_amount sum, USD",
           sum(measured[month]["total_amount"] for month in MONTHS),
           sum(row[1] for row in _codes.values()))
    expect("BQ7 trips of payment_type 0 and 5", (_flex, 2),
           tuple(_codes.get(code, (0,))[0] for code in (0, 5)))
    expect("BQ7 payment_type 6 or missing", set(), {6, None} & set(_codes))
    bq07 = {"codes": _codes, "months": _months}
    mo.vstack([
        mo.md("""
        ## BQ7. Trips and Receipts by Payment Type

        Missing, documented, and unrecognized codes stay apart. Flex Fare
        (0) and Unknown (5) are documented codes.
        """),
        table(["payment_type", "Name", "Trips", "Share",
               "total_amount sum, USD", "Coverage"],
              [(code, label(code, PAYMENT_TYPES), trips, trips / all_trips,
                total, values / trips)
               for code, (trips, total, values) in
               ((code, _codes[code]) for code in _order)]),
        table(["payment_type", *MONTHS],
              [(f"{code} {label(code, PAYMENT_TYPES)}",
                *(f"{_months[month][code]:,} ({_shares[month][code]:.4f})"
                  for month in MONTHS))
               for code in _order]),
        mo.md(f"""
        Six codes occur, from {_codes[1][0]:,} card trips to 2 trips of code
        5, and no code is missing or unrecognized. Bars of trips and of
        receipts per code show the split (K13). Flex Fare holds
        {_flex / all_trips:.4f} of the trips. Its share per pickup month
        fits stacked bars of the shares within each month, with the 68 trips
        without a date key beside them (K14).
        """),
    ])
    return (bq07,)


@app.cell
def _(Decimal, MONTHS, ZERO, bq07, count, expect, mo, pc, per_file, table,
      value_counts):
    def _measure(month, rows):
        card = rows.filter(pc.equal(rows["payment_type"], 1))
        usable = card.filter(pc.and_(pc.is_valid(card["tip_amount"]),
                                     pc.greater(card["fare_amount"], ZERO)))
        return {
            "card": card.num_rows, "usable": usable.num_rows,
            "null_tip": card["tip_amount"].null_count,
            "fare_not_positive": count(
                pc.less_equal(card["fare_amount"], ZERO)),
            "tip": pc.sum(usable["tip_amount"]).as_py(),
            "fare": pc.sum(usable["fare_amount"]).as_py(),
            "tipped": count(pc.greater(usable["tip_amount"], ZERO)),
            "card_hours": value_counts(pc.hour(card["tpep_pickup_datetime"])),
            "usable_hours": value_counts(
                pc.hour(usable["tpep_pickup_datetime"]))}

    _files = per_file(
        ["payment_type", "tip_amount", "fare_amount", "tpep_pickup_datetime"],
        _measure)
    _sum = {key: sum(_files[month][key] for month in MONTHS)
            for key in ("card", "usable", "null_tip", "fare_not_positive",
                        "tip", "fare", "tipped")}
    _hours = {hour: tuple(sum(_files[month][key].get(hour, 0)
                              for month in MONTHS)
                          for key in ("card_hours", "usable_hours"))
              for hour in range(24)}
    _rate = Decimal(_sum["tip"]) / Decimal(_sum["fare"])
    expect("BQ8 card trips", bq07["codes"][1][0], _sum["card"])
    expect("BQ8 card trips over the hours", _sum["card"],
           sum(card for card, _ in _hours.values()))
    expect("BQ8 usable trips over the hours", _sum["usable"],
           sum(usable for _, usable in _hours.values()))
    bq08 = {"totals": _sum, "hours": _hours}
    mo.vstack([
        mo.md("""
        ## BQ8. Card Tips

        `tip_amount` excludes cash tips, so tipping is measured on card trips
        only. A card trip is usable when `tip_amount` is not NULL and
        `fare_amount` is above 0. The tip rate is a ratio of sums over the
        usable trips, never a mean of per-trip rates.
        """),
        table(["Card trips", "Usable", "Coverage", "NULL tip_amount",
               "fare_amount at most 0", "Tip rate", "Share with a tip"],
              [(_sum["card"], _sum["usable"], _sum["usable"] / _sum["card"],
                _sum["null_tip"], _sum["fare_not_positive"],
                f"{_rate:.4f}", _sum["tipped"] / _sum["usable"])]),
        table(["Pickup hour", "Card trips", "Usable trips", "Coverage"],
              [(hour, card, usable, usable / card)
               for hour, (card, usable) in _hours.items()]),
        mo.md(f"""
        Every pickup hour holds between
        {min(card for card, _ in _hours.values()):,} and
        {max(card for card, _ in _hours.values()):,} card trips, and the
        coverage stays close to 1 in each hour, so the tip rate and the
        share of trips with a tip fit a line over the 24 hours and bars over
        the boroughs, each with its coverage (K15). This section reports no
        tip rate by hour or borough: the dashboard reads them from BQ8.
        """),
    ])
    return (bq08,)


@app.cell
def _(
    MONTHS,
    VENDORS,
    all_trips,
    between,
    expect,
    label,
    mo,
    month_bounds,
    pc,
    per_file,
    table,
    value_counts,
):
    def _measure(month, rows):
        flagged = pc.greater(pc.list_value_length(rows["quality_flags"]), 0)
        vendors = rows.group_by("VendorID").aggregate([
            ([], "count_all"), ("total_amount", "sum"),
            ("total_amount", "count"),
            ("store_and_fwd_flag", "count")]).to_pylist()
        buffered = rows.group_by(["VendorID", "store_and_fwd_flag"]).aggregate(
            [([], "count_all")]).to_pylist()
        months = {calendar_month: value_counts(pc.filter(
            rows["VendorID"], between(rows["tpep_pickup_datetime"],
                                      month_bounds(calendar_month))))
                  for calendar_month in MONTHS}
        return vendors, value_counts(pc.filter(rows["VendorID"], flagged)), \
            buffered, months

    _files = per_file(["VendorID", "store_and_fwd_flag", "total_amount",
                       "quality_flags", "tpep_pickup_datetime"], _measure)
    _vendors, _buffered = {}, {}
    for _rows, _flagged, _pairs, _ in _files.values():
        for _row in _rows:
            _old = _vendors.get(_row["VendorID"], (0, 0, 0, 0, 0))
            _vendors[_row["VendorID"]] = (
                _old[0] + _row["count_all"],
                _old[1] + _row["total_amount_sum"],
                _old[2] + _row["total_amount_count"],
                _old[3] + _row["store_and_fwd_flag_count"],
                _old[4] + _flagged.get(_row["VendorID"], 0))
        for _row in _pairs:
            _key = (_row["VendorID"], _row["store_and_fwd_flag"])
            _buffered[_key] = _buffered.get(_key, 0) + _row["count_all"]
    _order = sorted(_vendors, key=lambda code: (code is None, code))
    _flags = ("Y", "N", None)
    expect("BQ9 store_and_fwd_flag values other than Y, N, and NULL", set(),
           {flag for _, flag in _buffered} - set(_flags))
    expect("BQ9 trips", all_trips, sum(row[0] for row in _vendors.values()))
    expect("BQ9 flagged trips", 271,
           sum(row[4] for row in _vendors.values()))
    expect("BQ9 trips without a VendorID", 0, _vendors.get(None, (0,))[0])
    bq09 = {"vendors": _vendors, "buffered": _buffered,
            "months": {month: {code: sum(_files[file][3][month].get(code, 0)
                                         for file in MONTHS)
                               for code in _order}
                       for month in MONTHS}}
    mo.vstack([
        mo.md("""
        ## BQ9. Vendors

        Vendors and store-and-forward values each count missing, documented,
        and unrecognized values apart. Flex Fare trips have no
        `store_and_fwd_flag`, so its coverage is below 1.
        """),
        table(["VendorID", "Name", "Trips", "total_amount sum, USD",
               "Coverage", "store_and_fwd_flag coverage", "Flagged trips"],
              [(code, label(code, VENDORS), trips, total, values / trips,
                buffered / trips, flagged)
               for code, (trips, total, values, buffered, flagged) in
               ((code, _vendors[code]) for code in _order)]),
        table(["VendorID", "Y", "N", "(missing)"],
              [(f"{code} {label(code, VENDORS)}",
                *(_buffered.get((code, flag), 0) for flag in _flags))
               for code in _order]),
        table(["VendorID", *MONTHS],
              [(f"{code} {label(code, VENDORS)}",
                *(bq09["months"][month][code] for month in MONTHS))
               for code in _order]),
        mo.md(f"""
        {len(_vendors)} vendors report trips, with very different volumes,
        so one table compares their trips, receipts, coverage, and flagged
        trips, with the store-and-forward split beside it (K16), and bars
        show their trips per pickup month (K17).
        """),
    ])
    return (bq09,)


@app.cell
def _(Decimal, MONTHS, RATE_CODES, all_trips, expect, label, mo, pa, pc,
      per_file, table):
    def _measure(month, rows):
        rows = rows.append_column("above", pc.cast(
            pc.greater(rows["trip_distance"], 1000), pa.int64()))
        return rows.group_by("RatecodeID").aggregate([
            ([], "count_all"), ("fare_amount", "count"),
            ("fare_amount", "sum"), ("trip_distance", "count"),
            ("trip_distance", "sum"), ("above", "sum")]).to_pylist()

    _files = per_file(["RatecodeID", "fare_amount", "trip_distance"],
                      _measure)
    _keys = ("count_all", "fare_amount_count", "fare_amount_sum",
             "trip_distance_count", "trip_distance_sum", "above_sum")
    _codes, _by_file = {}, {}
    for _month, _rows in _files.items():
        for _row in _rows:
            _old = _codes.get(_row["RatecodeID"], (0,) * len(_keys))
            _codes[_row["RatecodeID"]] = tuple(
                old + _row[key] for old, key in zip(_old, _keys))
            _by_file[(_month, _row["RatecodeID"])] = _row["count_all"]
    _order = sorted(_codes, key=lambda code: (code is None, code))
    expect("BQ10 trips", all_trips, sum(row[0] for row in _codes.values()))
    expect("BQ10 trips of RatecodeID 99 by source_month",
           [140_897, 1_090, 53_756],
           [_by_file.get((month, 99), 0) for month in MONTHS])
    expect("BQ10 trips without a RatecodeID", 2_938_598,
           _codes.get(None, (0,))[0])
    expect("BQ10 distances above the review marker", 192,
           sum(row[5] for row in _codes.values()))
    bq10 = {"codes": _codes}
    mo.vstack([
        mo.md("""
        ## BQ10. Rate Codes

        Every trip counts, and distances above the review marker stay in the
        mean. Code 99 (Null/unknown) is a documented code, apart from a
        missing `RatecodeID`, which every Flex Fare trip has.
        """),
        table(["RatecodeID", "Name", "Trips", "Mean fare_amount, USD",
               "Coverage", "Mean trip_distance", "Coverage",
               "Above the review marker"],
              [(code if code is not None else "-", label(code, RATE_CODES),
                trips, (Decimal(fare) / fares).quantize(Decimal("0.01")),
                fares / trips, f"{distance / distances:.2f}",
                distances / trips, above)
               for code, (trips, fares, fare, distances, distance, above) in
               ((code, _codes[code]) for code in _order)]),
        mo.md(f"""
        Eight groups, the seven documented codes and the
        {_codes[None][0]:,} trips without a code, fit one table of trips,
        means, coverage, and review markers, with bars of trips (K18).
        """),
    ])
    return (bq10,)


@app.cell
def _(
    CALENDAR,
    MONTHS,
    between,
    count,
    expect,
    fraction,
    mo,
    month_bounds,
    pc,
    per_file,
    read,
    table,
):
    def _describe(rows):
        trips = rows.num_rows
        distance = rows["trip_distance"]
        duration = rows["trip_duration_seconds"]
        passengers = rows["passenger_count"]
        usable = pc.and_(pc.is_valid(distance), pc.greater(duration, 0))
        speed = pc.divide(pc.multiply(pc.filter(distance, usable), 3600),
                          pc.filter(duration, usable))
        result = {"trips": trips}
        for name, values in (("trip_distance", distance),
                             ("trip_duration_seconds", duration)):
            median, p90 = pc.quantile(values, q=[0.5, 0.9],
                                      interpolation="linear").to_pylist()
            result[name] = {
                "mean": pc.mean(values).as_py(), "median": median,
                "p90": p90,
                "coverage": fraction(trips - values.null_count, trips),
                "zeros": count(pc.equal(values, 0)),
                "nulls": values.null_count}
        result["speed"] = {
            "mean": pc.mean(speed).as_py(),
            "median": pc.quantile(speed, q=0.5,
                                  interpolation="linear").to_pylist()[0],
            "coverage": fraction(len(speed), trips)}
        result["passenger_count"] = {
            "mean": pc.mean(passengers).as_py(),
            "coverage": fraction(trips - passengers.null_count, trips),
            "zeros": count(pc.equal(passengers, 0)),
            "nulls": passengers.null_count}
        result["above"] = count(pc.greater(distance, 1000))
        return result

    def _profile():
        rows = read(["trip_distance", "trip_duration_seconds",
                     "passenger_count", "tpep_pickup_datetime"])
        pickup = rows["tpep_pickup_datetime"]
        groups = {month: rows.filter(between(pickup, month_bounds(month)))
                  for month in MONTHS}
        groups["Without a date key"] = rows.filter(
            pc.invert(between(pickup, CALENDAR)))
        groups["All trips"] = rows
        return {name: _describe(group) for name, group in groups.items()}

    def _fare_per_mile(month, rows):
        return count(pc.and_(pc.greater(rows["trip_distance"], 0),
                             pc.is_valid(rows["fare_amount"])))

    _groups = _profile()
    _fare_per_mile_trips = sum(
        per_file(["trip_distance", "fare_amount"], _fare_per_mile).values())
    _all = _groups["All trips"]
    expect("BQ11 trip_distance = 0", 369_459, _all["trip_distance"]["zeros"])
    expect("BQ11 trip_duration_seconds = 0", 144_184,
           _all["trip_duration_seconds"]["zeros"])
    expect("BQ11 NULL trip_duration_seconds", 2,
           _all["trip_duration_seconds"]["nulls"])
    expect("BQ11 passenger_count = 0", 31_551,
           _all["passenger_count"]["zeros"])
    expect("BQ11 NULL passenger_count", 2_938_598,
           _all["passenger_count"]["nulls"])
    expect("BQ11 distances above the review marker", 192, _all["above"])
    expect("BQ11 mean speed, mph", 17.87, round(_all["speed"]["mean"], 2))
    expect("BQ11 median speed, mph", 9.00,
           round(_all["speed"]["median"], 2))
    expect("BQ11 trips for fare per mile", _all["trips"] - 369_459,
           _fare_per_mile_trips)
    bq11 = {"groups": _groups, "fare_per_mile_trips": _fare_per_mile_trips}
    mo.vstack([
        mo.md("""
        ## BQ11. Distance, Duration, Speed, and Passengers

        Means include zeros and report their count. Distances above the
        review marker stay in every measure. Speed needs a distance and a
        duration above 0. Percentiles interpolate linearly, as
        `percentile_cont` does. Rows group by pickup month.
        """),
        table(["Group", "Trips", "Mean", "Median", "90th percentile",
               "Coverage", "Zero"],
              [(f"{name}, {field}", row["trips"],
                f"{row[field]['mean']:,.2f}", f"{row[field]['median']:,.2f}",
                f"{row[field]['p90']:,.2f}", row[field]["coverage"],
                row[field]["zeros"])
               for field in ("trip_distance", "trip_duration_seconds")
               for name, row in _groups.items()]),
        table(["Group", "Mean speed, mph", "Median speed, mph", "Coverage",
               "Mean passenger_count", "Coverage", "Zero", "NULL",
               "Above the review marker"],
              [(name, f"{row['speed']['mean']:.2f}",
                f"{row['speed']['median']:.2f}", row["speed"]["coverage"],
                f"{row['passenger_count']['mean']:.4f}",
                row["passenger_count"]["coverage"],
                row["passenger_count"]["zeros"],
                row["passenger_count"]["nulls"], row["above"])
               for name, row in _groups.items()]),
        mo.md(f"""
        Each distribution is skewed: the mean distance over every trip,
        {_all['trip_distance']['mean']:.2f} miles, lies above its median,
        {_all['trip_distance']['median']:.2f}, and the mean speed,
        {_all['speed']['mean']:.2f} mph, above its median,
        {_all['speed']['median']:.2f}. A table per pickup month and per
        pickup borough therefore shows the mean, median, and 90th percentile
        side by side, with coverage, zero counts, and review markers
        (K19). Fare per mile can use {_fare_per_mile_trips:,} trips, those
        with a distance above 0. This section reports its coverage only.
        """),
    ])
    return (bq11,)


@app.cell
def _(
    FLEX_FARE_NULLS,
    MONTHS,
    NULLABLE,
    PAYMENT_TYPES,
    expect,
    flag_totals,
    label,
    measured,
    mo,
    pc,
    per_file,
    table,
    trips_by_file,
    value_counts,
):
    def _coverage(month, rows):
        return rows.group_by("payment_type").aggregate(
            [([], "count_all")]
            + [(name, "count") for name in rows.column_names]).to_pylist()

    def _request_sources(month, rows):
        flex = pc.equal(rows["payment_type"], 0)
        return (value_counts(rows["request_source"]),
                pc.sum(pc.and_(flex, pc.is_null(rows["request_source"])))
                .as_py() or 0)

    _fields = [name for name in NULLABLE if name != "payment_type"]
    _values, _trips = {}, {}
    for _start in range(0, len(_fields), 4):
        for _month, _rows in per_file(
                ["payment_type", *_fields[_start:_start + 4]],
                _coverage).items():
            for _row in _rows:
                _key = (_month, _row["payment_type"])
                _trips[_key] = _row["count_all"]
                for _name in ["payment_type", *_fields[_start:_start + 4]]:
                    _values.setdefault(_key, {})[_name] = _row[
                        f"{_name}_count"]
    _codes = per_file(["request_source", "payment_type"], _request_sources)
    _order = sorted(_trips, key=lambda key: (key[0], key[1] is None, key[1]))
    _incomplete = [*FLEX_FARE_NULLS, "request_source",
                   "trip_duration_seconds"]
    for _key in _order:
        for _name in NULLABLE:
            _share = _values[_key][_name] / _trips[_key]
            if _name in FLEX_FARE_NULLS:
                expect(f"BQ12 coverage of {_name}, {_key[0]}, payment_type "
                       f"{_key[1]}", 0 if _key[1] == 0 else 1, _share)
            elif _name not in _incomplete:
                expect(f"BQ12 coverage of {_name}, {_key[0]}, payment_type "
                       f"{_key[1]}", 1, _share)
    expect("BQ12 NULL trip_duration_seconds",
           flag_totals["dropoff_before_pickup"],
           sum(_trips[key] - _values[key]["trip_duration_seconds"]
               for key in _order))
    expect("BQ12 trips by source_month", trips_by_file,
           {month: sum(n for key, n in _trips.items() if key[0] == month)
            for month in MONTHS})
    expect("BQ12 NULL request_source by source_month",
           [4_090_836, 2_824_068, 2_560_692],
           [_codes[month][0].get(None, 0) for month in MONTHS])
    expect("BQ12 Flex Fare trips without request_source, 2026-06 and 2026-07",
           [320, 310], [_codes[month][1] for month in ("2026-06", "2026-07")])
    expect("BQ12 request_source values of 2026-06",
           {None, "A", "CC", "EH0004", "HV0003"}, set(_codes["2026-06"][0]))
    expect("BQ12 request_source values of 2026-07",
           set(_codes["2026-06"][0]) | {"EH0010"}, set(_codes["2026-07"][0]))
    _flag_names = sorted({flag for month in MONTHS
                          for flag in measured[month]["flags"]})
    bq12 = {"trips": _trips, "values": _values,
            "request_sources": {month: _codes[month][0] for month in MONTHS}}
    mo.vstack([
        mo.md("""
        ## BQ12. Flags and Incomplete Fields of Each Source File

        Every count uses the accepted trips of one `source_month`. File
        quality groups by `source_month`, unlike activity. The coverage of
        `request_source` uses only 2026-06 and 2026-07, whose schema variant
        has the column, and is NULL for 2026-05.
        """),
        table(["source_month", "Trips", "Flagged trips",
               "Trips without a date key", *_flag_names],
              [(month, measured[month]["rows"],
                measured[month]["flagged_trips"],
                measured[month]["outside_calendar"],
                *(measured[month]["flags"][flag] for flag in _flag_names))
               for month in MONTHS]),
        table(["source_month", "payment_type", "Trips", *_incomplete],
              [(key[0], f"{key[1]} {label(key[1], PAYMENT_TYPES)}",
                _trips[key],
                *(_values[key][name] / _trips[key]
                  for name in FLEX_FARE_NULLS),
                None if key[0] == "2026-05"
                else _values[key]["request_source"] / _trips[key],
                _values[key]["trip_duration_seconds"] / _trips[key])
               for key in _order]),
        table(["request_source", *MONTHS],
              [("NULL" if code is None else code,
                *(_codes[month][0].get(code, 0) for month in MONTHS))
               for code in sorted(_codes["2026-07"][0],
                                  key=lambda code: (code is None, code))]),
        mo.md(f"""
        Each file has between {min(measured[m]['flagged_trips']
                                   for m in MONTHS)} and
        {max(measured[m]['flagged_trips'] for m in MONTHS)} flagged trips, of
        {len(_flag_names)} identifiers, so a table per `source_month` shows
        flagged trips, trips without a date key, and the occurrences of each
        flag (K20). Only the five Flex Fare fields, `request_source`, and
        `trip_duration_seconds`, NULL on the trips whose drop-off precedes
        the pickup, are incomplete. The other
        {len(NULLABLE) - len(_incomplete)} fields have a coverage of 1 in
        every group. A heatmap of fields by payment
        code for each `source_month` shows it (K21). The few
        `request_source` codes of 2026-06 and 2026-07 fit a table per file,
        with their NULL count (K22).
        """),
    ])
    return (bq12,)


@app.cell
def _(
    AIRPORTS,
    DAY_NAMES,
    MONTHS,
    all_trips,
    bq01,
    bq02,
    bq03,
    bq04,
    bq05,
    bq06,
    bq07,
    bq08,
    bq09,
    bq10,
    bq11,
    bq12,
    measured,
    mo,
    table,
):
    def _months(values):
        return " / ".join(f"{value:,}" for value in values)

    def _busiest(counts):
        zone = max((z for z in counts if z not in (None, 264, 265)),
                   key=lambda z: (counts[z], -z))
        return f"zone {zone}, {counts[zone]:,}"

    def _cell(key):
        trips, days = bq02["cells"][key]
        return (f"{DAY_NAMES[key[0] - 1]} {key[1]}:00, {trips:,} trips over "
                f"{days} days, {trips / days:,.2f} per day")

    def _role(zone, role):
        row = bq05["roles"][(zone, role)]
        return (f"{AIRPORTS[zone]} {role.lower()}: {row['trips']:,} trips, "
                f"airport_fee {row['fee_sum']:,}, coverage "
                f"{row['fee_values'] / row['trips']:.4f}")

    def _geographic(row):
        return row["PULocationID"] not in (264, 265) and row[
            "DOLocationID"] not in (264, 265)

    def _coverage(key):
        return bq12["values"][key]["request_source"] / bq12["trips"][key]

    _top = next(row for row in bq04["flows"] if _geographic(row))
    _ewr = next(row for row in bq04["flows"]
                if (row["PULocationID"], row["DOLocationID"]) == (1, 1))
    _apart = sum(row["count_all"] for row in bq04["flows"]
                 if not _geographic(row))
    _codes, _hours = bq07["codes"], bq08["hours"]
    _quiet = min(_hours, key=lambda hour: _hours[hour][0])
    _busy = max(_hours, key=lambda hour: _hours[hour][0])
    _rates, _groups = bq10["codes"], bq11["groups"]
    _speed = _groups["All trips"]["speed"]
    _variant_b = ("2026-06", "2026-07")
    _amounts = bq06["amounts"]
    _vendors = bq09["vendors"]
    _references = [
        ("K01", f"{len(bq01['days'])} days, {sum(bq01['days'].values()):,} "
         f"trips; quietest {bq01['quietest'][0]}, {bq01['quietest'][1]:,}; "
         f"busiest {bq01['busiest'][0]}, {bq01['busiest'][1]:,}"),
        ("K02", f"{_months(bq01['months'].values())}; without a date key "
         f"{bq01['without_date_key']}"),
        ("K03", f"highest {_cell(bq02['high'])}; lowest {_cell(bq02['low'])}"),
        ("K04", f"pickup zones with trips "
         f"{sum(1 for z in bq03['Pickup'] if z not in (None, 264, 265))}, "
         f"busiest {_busiest(bq03['Pickup'])}; drop-off zones with trips "
         f"{sum(1 for z in bq03['Drop-off'] if z not in (None, 264, 265))}, "
         f"busiest {_busiest(bq03['Drop-off'])}"),
        ("K05", "EWR = zone 1: "
         f"{bq03['Pickup'][1]:,} pickups, {bq03['Drop-off'][1]:,} "
         f"drop-offs; Unknown = zone 264, N/A = zone 265; each grouping "
         f"{all_trips:,} trips"),
        ("K06", f"pickups 264 {bq03['Pickup'][264]:,}, 265 "
         f"{bq03['Pickup'][265]:,}; drop-offs 264 "
         f"{bq03['Drop-off'][264]:,}, 265 {bq03['Drop-off'][265]:,}; "
         "(missing) 0, (unrecognized) 0"),
        ("K07", f"{len(bq04['flows']):,} zone flows; busiest "
         f"{_top['PULocationID']} to {_top['DOLocationID']}, "
         f"{_top['count_all']:,} trips, mean trip_distance "
         f"{_top['trip_distance_sum'] / _top['trip_distance_count']:.2f}, "
         f"coverage "
         f"{_top['trip_distance_count'] / _top['count_all']:.4f}"),
        ("K08", f"flows with 264 or 265: {_apart:,} trips; EWR to EWR "
         f"{_ewr['count_all']:,}; total {all_trips:,}"),
        ("K09", f"{bq05['total']['trips']:,} trips once, "
         f"{bq05['both']:,} at both ends; airport_fee "
         f"{bq05['total']['fee_sum']:,}, coverage "
         f"{bq05['total']['fee_values'] / bq05['total']['trips']:.4f}; "
         f"{_role(132, 'Pickup')}; {_role(138, 'Pickup')}; "
         f"{_role(1, 'Pickup')}"),
        ("K10", "JFK pickups: RatecodeID 2 "
         f"{bq05['roles'][(132, 'Pickup')]['rate_codes'].get(2, 0):,}, "
         "(missing) "
         f"{bq05['roles'][(132, 'Pickup')]['rate_codes'].get(None, 0):,}"),
        ("K11", "total_amount by pickup month "
         + " / ".join(
             f"{sum(measured[f]['by_pickup_month'][m][1] for f in MONTHS):,}"
             for m in MONTHS)
         + f"; fare_amount {_amounts['fare_amount']['sum']:,}; "
         f"congestion_surcharge {_amounts['congestion_surcharge']['sum']:,} "
         f"and airport_fee {_amounts['airport_fee']['sum']:,}, coverage "
         f"{_amounts['airport_fee']['values'] / all_trips:.4f}"),
        ("K12", f"total_amount over the 24 hours and over the boroughs "
         f"{_amounts['total_amount']['sum']:,}"),
        ("K13", "; ".join(
            f"{code}: {trips:,} trips, {total:,}"
            for code, (trips, total, _) in sorted(_codes.items()))),
        ("K14", "Flex Fare share by pickup month " + " / ".join(
            f"{bq07['months'][m][0] / sum(bq07['months'][m].values()):.4f}"
            for m in MONTHS)),
        ("K15", f"card trips {bq08['totals']['card']:,}, usable "
         f"{bq08['totals']['usable']:,}, coverage "
         f"{bq08['totals']['usable'] / bq08['totals']['card']:.4f}; "
         f"fewest card trips at hour {_quiet} ({_hours[_quiet][0]:,}), most "
         f"at hour {_busy} ({_hours[_busy][0]:,})"),
        ("K16", "; ".join(
            f"{code}: {trips:,} trips, {total:,}, {flagged} flagged"
            for code, (trips, total, _, _, flagged) in
            sorted(_vendors.items()))),
        ("K17", "; ".join(
            f"{code}: {_months(bq09['months'][m][code] for m in MONTHS)}"
            for code in sorted(_vendors))),
        ("K18", f"99: {_rates[99][0]:,} trips; (missing) "
         f"{_rates[None][0]:,}; 1: {_rates[1][0]:,} trips, mean fare_amount "
         f"{_rates[1][2] / _rates[1][1]:.2f}; 2: {_rates[2][0]:,} trips, "
         f"mean fare_amount {_rates[2][2] / _rates[2][1]:.2f}; above the "
         f"marker {sum(row[5] for row in _rates.values())}"),
        ("K19", "; ".join(
            f"{m}: median trip_distance "
            f"{_groups[m]['trip_distance']['median']:.2f}, mean "
            f"{_groups[m]['trip_distance']['mean']:.2f}, zero "
            f"{_groups[m]['trip_distance']['zeros']:,}" for m in MONTHS)
         + f"; speed over all trips {_speed['mean']:.2f} mean, "
         f"{_speed['median']:.2f} median"),
        ("K20", "flagged "
         + _months(measured[m]["flagged_trips"] for m in MONTHS)
         + "; without a date key "
         + _months(measured[m]["outside_calendar"] for m in MONTHS)),
        ("K21", "payment_type 0: coverage 0 of the five Flex Fare fields in "
         "each file; request_source coverage, 2026-06 / 2026-07: "
         + ", ".join(
             f"payment_type {code} "
             + " / ".join(f"{_coverage((m, code)):.4f}" for m in _variant_b)
             for code in (0, 1))),
        ("K22", "; ".join(
            f"{'NULL' if code is None else code}: "
            + _months(bq12["request_sources"][m].get(code, 0)
                      for m in _variant_b)
            for code in sorted(bq12["request_sources"]["2026-07"],
                               key=lambda c: (c is None, c)))),
    ]
    references = dict(_references)
    mo.vstack([
        mo.md("""
        ## Reference Values for the Indicator Catalog

        These values let the dashboard of M5.3 check that each indicator
        shows what the query file returns. Counts and amounts are exact.
        Fractions have four decimals and means two.
        """),
        table(["Indicator", "Reference values"], _references),
    ])
    return (references,)


if __name__ == "__main__":
    app.run()
