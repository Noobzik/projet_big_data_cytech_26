"""Compare the two branches on aggregates per month (roadmap task M8.1).

Input: the PG_HOST, PG_PORT, PG_DATABASE, PG_USER, and PG_PASSWORD
variables, the S3_* variables read by cleaned_months.from_environment, and
exo4_dashboard on PYTHONPATH so that cleaned_months imports. Branch 1 is the
certified cleaned Parquet read through cleaned_months.read_month, branch 2
is dw.fact_trip read with default_transaction_read_only=on.
Output: 44 checks per month on sums, counts, time bounds, and the totals
per pickup day and zone. One line per month, a DIFFERENT line per failed
check, then the number of checks and of failures.
Failure: exit status 1 when a check fails, 0 otherwise. An unset PG_*
variable, an uncertified month, or an unreachable service raises an
exception, which also exits with status 1.
"""
import os
from decimal import Decimal

import psycopg
import pyarrow as pa
import pyarrow.compute as pc

import cleaned_months

MONTHS = ("2026-05", "2026-06", "2026-07")
MONEY = ["fare_amount", "extra", "mta_tax", "tip_amount", "tolls_amount",
         "improvement_surcharge", "total_amount", "congestion_surcharge",
         "airport_fee", "cbd_congestion_fee"]
# A code that the contract flagged is kept in its _unrecognized column.
KEPT = "coalesce({0}, {0}_unrecognized)"
# Cleaned column, then the warehouse expression that holds the same value.
CODES = {"VendorID": KEPT.format("vendor_id"),
         "RatecodeID": KEPT.format("ratecode_id"),
         "payment_type": KEPT.format("payment_type"),
         "PULocationID": KEPT.format("pu_location_id"),
         "DOLocationID": KEPT.format("do_location_id"),
         "passenger_count": "passenger_count"}
# The warehouse aggregates, in the order in which the checks consume them.
AGGREGATES = ", ".join(
    [f"sum({c}), count({c})" for c in MONEY]
    + [f"sum({w}::numeric), count({w})" for w in CODES.values()]
    + ["sum(trip_distance), count(trip_distance)", "count(*)",
       "count(*) FILTER (WHERE cardinality(quality_flags) > 0)",
       "coalesce(sum(cardinality(quality_flags)), 0)",
       "min(tpep_pickup_datetime)", "max(tpep_pickup_datetime)",
       "min(tpep_dropoff_datetime)", "max(tpep_dropoff_datetime)",
       "count(request_source)",
       f"count({KEPT.format('store_and_fwd_flag')})"])
AGGREGATE_QUERY = (f"SELECT {AGGREGATES} FROM dw.fact_trip "
                   "WHERE source_month = %s")
GROUP_QUERY = ("SELECT to_char(tpep_pickup_datetime, $$YYYY-MM-DD$$), "
               f"{CODES['PULocationID']}, sum(total_amount), "
               "count(total_amount) FROM dw.fact_trip "
               "WHERE source_month = %s GROUP BY 1, 2")


class Tally:
    """Count the checks and print each one that fails."""

    def __init__(self):
        """Start with no check and no failure."""
        self.checks = self.failed = 0

    def record(self, label, lake, warehouse, differs):
        """Count one check and print its label and values when they differ."""
        self.checks += 1
        if differs:
            self.failed += 1
            print("DIFFERENT", label, lake, warehouse)

    def same(self, label, lake, warehouse):
        """Record a check that requires two equal values."""
        self.record(label, lake, warehouse, lake != warehouse)


def connect():
    """Open a PostgreSQL session in which every transaction is read-only."""
    return psycopg.connect(
        host=os.environ["PG_HOST"], port=os.environ["PG_PORT"],
        dbname=os.environ["PG_DATABASE"], user=os.environ["PG_USER"],
        password=os.environ["PG_PASSWORD"],
        options="-c default_transaction_read_only=on")


def compare_sums(tally, month, table, row):
    """Check the sum and non-NULL count of each amount, code, and distance."""
    for column in MONEY:
        values = table[column]
        # A column without a value sums to None on either side.
        tally.same(f"{month} sum {column}",
                   pc.sum(values).as_py() or Decimal(0),
                   row.pop(0) or Decimal(0))
        tally.same(f"{month} count {column}", pc.count(values).as_py(),
                   row.pop(0))
    for column in CODES:
        values = table[column]
        # The warehouse sums the codes as numeric, so both sides are Decimal.
        tally.same(f"{month} sum {column}",
                   Decimal(pc.sum(values).as_py() or 0),
                   row.pop(0) or Decimal(0))
        tally.same(f"{month} count {column}", pc.count(values).as_py(),
                   row.pop(0))
    # The distance is a float, so its sums may differ by rounding only.
    lake_distance, distance = (pc.sum(table["trip_distance"]).as_py(),
                               row.pop(0))
    tally.record(f"{month} sum trip_distance", lake_distance, distance,
                 abs(lake_distance - distance) > 1e-9 * abs(distance))
    tally.same(f"{month} count trip_distance",
               pc.count(table["trip_distance"]).as_py(), row.pop(0))


def compare_counts(tally, month, table, row):
    """Check the rows, the flags, the time bounds, and two text columns."""
    tally.same(f"{month} rows", table.num_rows, row.pop(0))
    lengths = pc.list_value_length(table["quality_flags"])
    tally.same(f"{month} flagged", pc.sum(pc.greater(lengths, 0)).as_py(),
               row.pop(0))
    tally.same(f"{month} flags", pc.sum(lengths).as_py(), int(row.pop(0)))
    for column in ("tpep_pickup_datetime", "tpep_dropoff_datetime"):
        bounds = pc.min_max(table[column]).as_py()
        tally.same(f"{month} min {column}", bounds["min"], row.pop(0))
        tally.same(f"{month} max {column}", bounds["max"], row.pop(0))
    tally.same(f"{month} request_source",
               pc.count(table["request_source"]).as_py(), row.pop(0))
    tally.same(f"{month} store_and_fwd",
               pc.count(table["store_and_fwd_flag"]).as_py(), row.pop(0))


def lake_groups(table):
    """Return the trips and reported total per pickup day and pickup zone."""
    day = pc.strftime(table["tpep_pickup_datetime"], format="%Y-%m-%d")
    grouped = pa.table({"day": day, "zone": table["PULocationID"],
                        "total": table["total_amount"]}).group_by(
        ["day", "zone"]).aggregate([("total", "sum"), ("total", "count")])
    columns = ("day", "zone", "total_sum", "total_count")
    return {(d, z): (s, n) for d, z, s, n in zip(
        *[grouped[c].to_pylist() for c in columns])}


def check_month(tally, connection, filesystem, bucket, month):
    """Run the 44 checks of one month and print its summary line."""
    table = cleaned_months.read_month(month, filesystem, bucket)
    with connection.cursor() as cursor:
        cursor.execute(AGGREGATE_QUERY, (month,))
        row = list(cursor.fetchone())
        compare_sums(tally, month, table, row)
        compare_counts(tally, month, table, row)
        groups = lake_groups(table)
        cursor.execute(GROUP_QUERY, (month,))
        tally.same(f"{month} day and zone groups", groups,
                   {(d, z): (s, n) for d, z, s, n in cursor.fetchall()})
        print(month, "rows", table.num_rows, "day-zone groups", len(groups),
              "total", pc.sum(table["total_amount"]).as_py())
    # End the read-only transaction of the month before the next one.
    connection.rollback()


def main():
    """Compare the three months and return the exit status."""
    filesystem, bucket = cleaned_months.from_environment()
    connection = connect()
    tally = Tally()
    for month in MONTHS:
        check_month(tally, connection, filesystem, bucket, month)
    print("checks", tally.checks, "failed", tally.failed)
    return 1 if tally.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
