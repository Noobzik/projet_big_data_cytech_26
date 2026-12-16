"""Publish cleaned months and build query results for the tests."""

import json
from datetime import date
from decimal import Decimal

import pyarrow.parquet as pq
import pytest

import cleaned_months
import indicators
import warehouse_access

BUCKET = "nyc-taxi"
SOURCE_FILES = ("2026-05", "2026-06", "2026-07")


def publish(root, month, parts):
    """Write the parts of a month, then its summary and its receipt."""
    prefix = cleaned_months.PARTITION_PREFIX.format(month=month)
    objects = []
    for index, part in enumerate(parts):
        key = f"{prefix}part-{index:05d}.parquet"
        path = root / BUCKET / key
        path.parent.mkdir(parents=True, exist_ok=True)
        pq.write_table(part, path)
        objects.append({"key": key, "bytes": path.stat().st_size})
    rows = sum(part.num_rows for part in parts)
    inputs = {
        "contractVersion": 1,
        "source": {"sha256": "a" * 64},
        "reference": {"lookupSha256": "b" * 64},
    }
    summary = {"formatVersion": 1, "sourceMonth": month, **inputs,
               "rows": {"read": rows, "accepted": rows, "rejected": 0}}
    receipt = {"formatVersion": 1, "sourceMonth": month, **inputs,
               "rows": {"accepted": rows},
               "cleaned": {"partitionKey": prefix, "rows": rows,
                           "objects": objects},
               "completedAt": "2026-12-10T16:31:06Z"}
    markers = ((cleaned_months.RECEIPT_KEY, receipt),
               (cleaned_months.SUMMARY_KEY, summary))
    for template, document in markers:
        path = root / BUCKET / template.format(month=month)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(document))


def _default(column):
    if column.endswith("_incomplete"):
        return False
    if column.endswith("coverage"):
        return Decimal("1")
    if column.endswith("trips") or column in ("days", "flag_occurrences"):
        return 1
    if column.endswith(("_sum", "_mean", "_median", "_p90", "_share")) or (
            column in ("trips_per_day", "tip_rate", "fare_per_mile")):
        return Decimal("2.5")
    return None


def _rows(grouping, names, *values):
    return [dict(zip(names, row), grouping=grouping) for row in values]


def _amounts(total, coverage=Decimal("1"), incomplete=False):
    found = {}
    for amount in indicators.AMOUNTS:
        found[f"{amount}_sum"] = total
        found[f"{amount}_coverage"] = coverage
        found[f"{amount}_incomplete"] = incomplete
    return found


def _empty():
    return _amounts(None, None, None)


def result(query, records):
    """Return a query result with the columns that the indicators read.

    Parameters
    ----------
    query : str
        Name of a query file of ``indicators.QUERY_FILES``.
    records : list of dict
        Rows by column name. A column that a row does not name takes a
        default value of its kind.

    Returns
    -------
    warehouse_access.QueryResult
        The columns and rows, in the order of ``records``.
    """
    names = tuple(indicators.columns(query))
    return warehouse_access.QueryResult(names, [
        tuple(record[name] if name in record else _default(name)
              for name in names) for record in records])


def synthetic():
    """Return synthetic results of the twelve query files.

    The rows hold NULL, ``(missing)``, and ``(unrecognized)`` values, zone
    flows that are not sorted by trips, coverages below 1 that four decimals
    show as 1.0000, one row of each count grouping and of the airport total,
    and one ``source_month`` row of each month of ``SOURCE_FILES``.

    Returns
    -------
    dict of str to warehouse_access.QueryResult
        Result of each query file, by file name.
    """
    curb = "Curb Mobility, LLC"
    creative = "Creative Mobile Technologies, LLC"
    zone = ("location_id", "zone_name", "is_geographic", "borough_id",
            "borough_name", "service_zone_id", "service_zone_name", "trips",
            "trips_share")
    zones = (
        (161, "Midtown Center", True, 4, "Manhattan", 5, "Yellow Zone", 30,
         Decimal("0.3000")),
        (237, "Upper East Side South", True, 4, "Manhattan", 5,
         "Yellow Zone", 50, Decimal("0.5000")),
        (1, "Newark Airport", True, 3, "EWR", 3, "EWR", 5,
         Decimal("0.0500")),
        (264, "N/A", False, 8, "Unknown", 4, "N/A", 6, Decimal("0.0600")),
        (265, "Outside of NYC", False, 5, "N/A", 4, "N/A", 4,
         Decimal("0.0400")),
        (None, "(missing)", None, None, "(missing)", None, "(missing)", 3,
         Decimal("0.0300")),
        (300, "(unrecognized)", None, None, "(unrecognized)", None,
         "(unrecognized)", 2, Decimal("0.0200")),
    )
    boroughs = (
        (4, "Manhattan", 80, Decimal("0.8000")),
        (3, "EWR", 5, Decimal("0.0500")),
        (8, "Unknown", 6, Decimal("0.0600")),
        (5, "N/A", 4, Decimal("0.0400")),
        (None, "(missing)", 3, Decimal("0.0300")),
        (None, "(unrecognized)", 2, Decimal("0.0200")),
    )
    services = (
        (5, "Yellow Zone", 80, Decimal("0.8000")),
        (3, "EWR", 5, Decimal("0.0500")),
        (4, "N/A", 10, Decimal("0.1000")),
        (None, "(missing)", 5, Decimal("0.0500")),
    )
    borough = ("borough_id", "borough_name", "trips", "trips_share")
    service = ("service_zone_id", "service_zone_name", "trips",
               "trips_share")
    bq03 = []
    for role in ("pickup", "dropoff"):
        bq03 += (_rows(f"{role}_zone", zone, *zones)
                 + _rows(f"{role}_borough", borough, *boroughs)
                 + _rows(f"{role}_service_zone", service, *services))
    flow = ("pu_location_id", "pu_zone_name", "do_location_id",
            "do_zone_name", "is_geographic", "trips", "trip_distance_mean",
            "trip_distance_coverage", "above_review_marker_trips")
    flows = [(index, f"Zone {index}", index + 1, f"Zone {index + 1}", True,
              trips, 1.5, Decimal("1"), 0)
             for index, trips in enumerate((7, 9, 3, 12, 5, 8, 1, 11, 4, 10,
                                            2, 6), start=1)]
    flows.append((264, "N/A", 1, "Zone 1", False, 2, None, Decimal("1"), 0))
    borough_flow = ("pu_borough_id", "pu_borough_name", "do_borough_id",
                    "do_borough_name", "is_geographic", "trips",
                    "trip_distance_mean", "trip_distance_coverage",
                    "above_review_marker_trips")
    airport = ("location_id", "zone_name", "role", "trips",
               "airport_fee_sum", "airport_fee_coverage",
               "airport_fee_incomplete", "total_amount_mean",
               "total_amount_coverage")
    ratecode = ("location_id", "zone_name", "role", "ratecode_id",
                "ratecode_name", "trips")
    total = ("trips", "airport_fee_sum", "airport_fee_coverage",
             "airport_fee_incomplete", "total_amount_mean",
             "total_amount_coverage")
    payment = ("payment_type", "payment_type_name", "trips", "trips_share",
               "total_amount_sum", "total_amount_coverage",
               "total_amount_incomplete")
    share = ("payment_type", "payment_type_name", "year_month", "trips",
             "trips_share")
    tips = ("card_trips", "usable_trips", "tip_rate_coverage", "tip_rate",
            "tipped_share")
    vendor = ("vendor_id", "vendor_name", "trips", "total_amount_sum",
              "total_amount_coverage", "total_amount_incomplete",
              "store_and_fwd_flag_coverage", "flagged_trips")
    vendor_month = ("vendor_id", "vendor_name", "year_month", "trips")
    forward = ("vendor_id", "vendor_name", "store_and_fwd_flag",
               "store_and_fwd_name", "trips")
    rate = ("ratecode_id", "ratecode_name", "trips", "fare_amount_mean",
            "fare_amount_coverage", "trip_distance_mean",
            "trip_distance_coverage", "above_review_marker_trips")
    distribution = ("trips", "trip_distance_mean",
                    "trip_duration_seconds_coverage")
    quality = ("source_month", "payment_type", "payment_type_name", "trips",
               "trip_duration_seconds_coverage", "request_source_coverage")
    records = {
        "bq01_daily_monthly_trips.sql": _rows(
            "day", ("date_key", "full_date", "year_month", "trips"),
            (20260501, date(2026, 5, 1), "2026-05", 10),
            (20260502, date(2026, 5, 2), "2026-05", 12),
            (20260601, date(2026, 6, 1), "2026-06", 20),
        ) + _rows("month", ("year_month", "trips"),
                  ("2026-05", 22), ("2026-06", 20),
                  ) + _rows("without_date_key", ("trips",), (3,)),
        "bq02_weekday_hour_trips.sql": _rows(
            "weekday_hour", ("iso_day_of_week", "day_name", "is_weekend",
                             "pickup_hour", "trips", "days",
                             "trips_per_day"),
            (1, "Monday", False, 0, 26, 2, Decimal("13.0000")),
            (1, "Monday", False, 1, 9, 2, Decimal("4.5000")),
            (6, "Saturday", True, 0, 7, 3, Decimal("2.3333")),
        ) + _rows("without_date_key", ("trips",), (3,))
        + _rows("outside_source_months", ("trips",), (0,)),
        "bq03_zone_trips.sql": bq03,
        "bq04_zone_borough_flows.sql": _rows("zone_flow", flow, *flows)
        + _rows("borough_flow", borough_flow,
                (4, "Manhattan", 4, "Manhattan", True, 70, 3.5,
                 Decimal("1"), 1),
                (4, "Manhattan", 3, "EWR", True, 5, 16.0, Decimal("1"), 0),
                (3, "EWR", 3, "EWR", True, 2, 0.5, Decimal("1"), 0),
                (4, "Manhattan", 8, "Unknown", False, 6, None,
                 Decimal("1"), 0)),
        "bq05_airport_trips.sql": _rows(
            "airport_role", airport,
            (1, "Newark Airport", "pickup", 5, Decimal("4.00"),
             Decimal("0.9963"), True, Decimal("116.17"), Decimal("1")),
            (1, "Newark Airport", "dropoff", 8, Decimal("10.00"),
             Decimal("0.9000"), True, Decimal("133.98"), Decimal("1")),
            (132, "JFK Airport", "pickup", 40, Decimal("70.00"),
             Decimal("0.9900"), True, Decimal("78.11"), Decimal("1")),
            (132, "JFK Airport", "dropoff", 12, Decimal("15.00"),
             Decimal("1"), False, Decimal("83.32"), Decimal("1")),
        ) + _rows(
            "airport_role_ratecode", ratecode,
            (1, "Newark Airport", "pickup", 1, "Standard rate", 3),
            (1, "Newark Airport", "pickup", None, "(missing)", 2),
            (1, "Newark Airport", "dropoff", 3, "Newark", 8),
            (132, "JFK Airport", "pickup", 1, "Standard rate", 30),
            (132, "JFK Airport", "pickup", 2, "JFK", 8),
            (132, "JFK Airport", "pickup", 7, "(unrecognized)", 2),
            (132, "JFK Airport", "dropoff", 1, "Standard rate", 12),
        ) + _rows("total", total, (60, Decimal("99.00"), Decimal("0.9500"),
                                   True, Decimal("77.41"), Decimal("1"))),
        "bq06_amount_components.sql": [
            dict(grouping="month", year_month="2026-05", trips=22,
                 **_amounts(Decimal("100.50"))),
            dict(grouping="month", year_month="2026-06", trips=20,
                 **dict(_amounts(Decimal("90.25")),
                        congestion_surcharge_coverage=Decimal("0.7500"),
                        congestion_surcharge_incomplete=True)),
            dict(grouping="without_date_key", trips=3, **_empty()),
            dict(grouping="pickup_hour", pickup_hour=0, trips=30,
                 **_amounts(Decimal("120.00"))),
            dict(grouping="pickup_hour", pickup_hour=1, trips=12,
                 **_amounts(Decimal("70.75"))),
            dict(grouping="without_pickup_hour", trips=0, **_empty()),
            dict(grouping="pickup_borough", borough_id=1,
                 borough_name="Bronx", trips=30,
                 **dict(_amounts(Decimal("110.00")),
                        congestion_surcharge_coverage=Decimal("0.99999995"),
                        congestion_surcharge_incomplete=True)),
            dict(grouping="pickup_borough", borough_id=None,
                 borough_name="(missing)", trips=7,
                 **_amounts(Decimal("50.75"))),
            dict(grouping="pickup_borough", borough_id=None,
                 borough_name="(unrecognized)", trips=5,
                 **_amounts(Decimal("30.00"))),
        ],
        "bq07_payment_types.sql": _rows(
            "payment_type", payment,
            (1, "Credit card", 30, Decimal("0.6000"), Decimal("100.00"),
             Decimal("1"), False),
            (2, "Cash", 15, Decimal("0.3000"), Decimal("50.00"),
             Decimal("1"), False),
            (None, "(missing)", 3, Decimal("0.0600"), Decimal("9.00"),
             Decimal("0.9000"), True),
            (8, "(unrecognized)", 2, Decimal("0.0400"), Decimal("6.00"),
             Decimal("1"), False),
        ) + _rows(
            "payment_type_month", share,
            (1, "Credit card", "2026-05", 20, Decimal("0.6667")),
            (2, "Cash", "2026-05", 10, Decimal("0.3333")),
            (1, "Credit card", "2026-06", 10, Decimal("0.5000")),
            (2, "Cash", "2026-06", 10, Decimal("0.5000")),
        ) + _rows("without_date_key", ("trips",), (3,)),
        "bq08_card_tips.sql": _rows(
            "pickup_hour", ("pickup_hour",) + tips,
            (0, 10, 10, Decimal("1"), Decimal("0.2000"), Decimal("0.9000")),
            (1, 8, 7, Decimal("0.8750"), Decimal("0.1800"),
             Decimal("0.8571")),
        ) + _rows("without_pickup_hour", tips, (0, None, None, None, None))
        + _rows(
            "pickup_borough", ("borough_id", "borough_name") + tips,
            (1, "Bronx", 10, 10, Decimal("0.99996"), Decimal("0.0200"),
             Decimal("0.0700")),
            (None, "(missing)", 8, 7, Decimal("0.8750"), Decimal("0.2000"),
             Decimal("0.9000")),
        ),
        "bq09_vendors.sql": _rows(
            "vendor", vendor,
            (1, creative, 20, Decimal("57.00"), Decimal("1"), False,
             Decimal("0.8372"), 0),
            (2, curb, 25, Decimal("85.00"), Decimal("1"), False,
             Decimal("0.7212"), 2),
            (None, "(missing)", 1, Decimal("3.00"), Decimal("1"), False,
             Decimal("0E-24"), 0),
            (9, "(unrecognized)", 1, Decimal("4.00"), Decimal("1"), False,
             Decimal("1"), 0),
        ) + _rows(
            "vendor_month", vendor_month,
            (1, creative, "2026-05", 12), (2, curb, "2026-05", 10),
            (1, creative, "2026-06", 8), (2, curb, "2026-06", 15),
        ) + _rows("without_date_key", ("trips",), (3,)) + _rows(
            "vendor_store_and_fwd", forward,
            (1, creative, "Y", "store and forward trip", 2),
            (1, creative, "N", "not a store and forward trip", 15),
            (1, creative, None, "(missing)", 3),
        ),
        "bq10_rate_codes.sql": [dict(zip(rate, row)) for row in (
            (1, "Standard rate", 40, Decimal("16.70"), Decimal("1"),
             Decimal("2.60"), Decimal("1"), 1),
            (99, "Null/unknown", 5, Decimal("30.34"), Decimal("1"),
             Decimal("7.09"), Decimal("1"), 0),
            (None, "(missing)", 6, Decimal("25.63"), Decimal("1"),
             Decimal("10.79"), Decimal("1"), 2),
            (7, "(unrecognized)", 1, Decimal("4.66"), Decimal("1"),
             Decimal("0.00"), Decimal("1"), 0),
        )],
        "bq11_trip_distributions.sql": _rows(
            "month", ("year_month",) + distribution,
            ("2026-05", 22, 4.95, Decimal("1")),
            ("2026-06", 20, 5.2, Decimal("0.99999974")),
        ) + _rows("without_date_key", ("trips",), (3,)) + _rows(
            "pickup_borough", ("borough_id", "borough_name") + distribution,
            (1, "Bronx", 30, 18.4, Decimal("1")),
            (None, "(missing)", 7, 4.4, Decimal("1")),
        ),
        "bq12_file_quality.sql": _rows(
            "source_month", ("source_month", "trips", "flagged_trips",
                             "pickup_without_date_key_trips"),
            ("2026-05", 22, 2, 1), ("2026-06", 20, 1, 2),
            ("2026-07", 18, 0, 0),
        ) + _rows(
            "source_month_flag", ("source_month", "quality_flag",
                                  "flag_occurrences"),
            ("2026-05", "above_review_marker:trip_distance", 2),
            ("2026-06", "above_review_marker:trip_distance", 1),
            ("2026-06", "dropoff_before_pickup", 1),
        ) + _rows(
            "source_month_payment_type", quality,
            ("2026-05", 1, "Credit card", 20, Decimal("1"), None),
            ("2026-05", None, "(missing)", 2, Decimal("1"), None),
            ("2026-06", 1, "Credit card", 18, Decimal("0.99999995"),
             Decimal("0E-24")),
        ) + _rows(
            "source_month_request_source", ("source_month",
                                            "request_source", "trips"),
            ("2026-06", "HV0003", 15), ("2026-06", None, 5),
        ),
    }
    return {query: result(query, rows) for query, rows in records.items()}


@pytest.fixture
def results():
    """Return synthetic results of the twelve query files."""
    return synthetic()
