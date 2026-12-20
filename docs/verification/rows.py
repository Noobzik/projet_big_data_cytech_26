"""Compare the two branches row by row per month (roadmap task M8.1).

Input: the PG_HOST, PG_PORT, PG_DATABASE, PG_USER, and PG_PASSWORD
variables, the S3_* variables read by cleaned_months.from_environment,
exo4_dashboard on PYTHONPATH so that cleaned_months imports, and an
optional parent directory for the temporary CSV files. Branch 1 is the
certified cleaned Parquet read through cleaned_months.read_month, branch 2
is dw.fact_trip read with default_transaction_read_only=on.
Output: one line per month that ends with EQUAL or DIFFERENT, then the
number of months that differ. Rows are sorted on the 23 published columns,
so the check covers the multiset of rows, whatever trip_id or row order.
Failure: exit status 1 when a month differs, 0 otherwise. An unset PG_*
variable, an uncertified month, or an unreachable service raises an
exception, which also exits with status 1.
"""
import os
import sys
import tempfile

import psycopg
import pyarrow as pa
import pyarrow.compute as pc
from pyarrow import csv

import cleaned_months

MONTHS = ("2026-05", "2026-06", "2026-07")
MONEY = ["fare_amount", "extra", "mta_tax", "tip_amount", "tolls_amount",
         "improvement_surcharge", "total_amount", "congestion_surcharge",
         "airport_fee", "cbd_congestion_fee"]
# Cleaned column, then the warehouse key column that holds the same code.
PAIRS = {"VendorID": "vendor_id", "RatecodeID": "ratecode_id",
         "store_and_fwd_flag": "store_and_fwd_flag",
         "PULocationID": "pu_location_id", "DOLocationID": "do_location_id",
         "payment_type": "payment_type"}
TIMES = ["tpep_pickup_datetime", "tpep_dropoff_datetime"]
TEXT = {"store_and_fwd_flag", "request_source", "quality_flags"}
REAL = {"trip_distance", "trip_duration_seconds"}
# Published order of the contract, source_month left out.
COLUMNS = (["VendorID"] + TIMES
           + ["passenger_count", "trip_distance", "RatecodeID",
              "store_and_fwd_flag", "PULocationID", "DOLocationID",
              "payment_type"]
           + MONEY
           + ["request_source", "trip_duration_seconds", "quality_flags"])
assert len(COLUMNS) == 23


def kind(column):
    """Return the Arrow type in which both branches compare a column."""
    if column in MONEY:
        return pa.decimal128(12, 2)
    if column in TEXT:
        return pa.string()
    if column in REAL:
        return pa.float64()
    return pa.int64()


def warehouse_expression(column):
    """Return the SQL that renders a warehouse column as the lake holds it."""
    if column in PAIRS:
        name = PAIRS[column]
        # A code that the contract flagged is kept in its _unrecognized column.
        return f"coalesce({name}, {name}_unrecognized)"
    if column in TIMES:
        return f"(extract(epoch from {column}) * 1000000)::bigint"
    if column == "quality_flags":
        return "'[' || array_to_string(quality_flags, '|') || ']'"
    return column


def connect():
    """Open a PostgreSQL session in which every transaction is read-only."""
    return psycopg.connect(
        host=os.environ["PG_HOST"], port=os.environ["PG_PORT"],
        dbname=os.environ["PG_DATABASE"], user=os.environ["PG_USER"],
        password=os.environ["PG_PASSWORD"],
        options="-c default_transaction_read_only=on")


def warehouse(connection, month, directory):
    """Export one month of dw.fact_trip to a CSV file and read it back."""
    select = ", ".join(
        f"{warehouse_expression(c)} AS \"{c}\"" for c in COLUMNS)
    path = os.path.join(directory, f"fact-{month}.csv")
    # COPY takes no server-side parameter, so psycopg binds the month itself.
    with connection.cursor() as cursor, open(path, "wb") as target:
        with cursor.copy(f"COPY (SELECT {select} FROM dw.fact_trip WHERE "
                         "source_month = %s) TO STDOUT (FORMAT csv, HEADER)",
                         (month,)) as copy:
            for data in copy:
                target.write(data)
    connection.rollback()
    # An unquoted empty field is NULL, a quoted empty string stays a string.
    table = csv.read_csv(path, convert_options=csv.ConvertOptions(
        column_types={c: kind(c) for c in COLUMNS}, null_values=[""],
        strings_can_be_null=True, quoted_strings_can_be_null=False))
    os.remove(path)
    return table.select(COLUMNS)


def lake(table):
    """Convert the cleaned columns to the types of the warehouse export."""
    arrays = []
    for column in COLUMNS:
        values = table[column]
        if column in TIMES:
            values = values.cast(pa.timestamp("us")).cast(pa.int64())
        elif column == "quality_flags":
            joined = pc.binary_join(values.cast(pa.list_(pa.string())), "|")
            values = pc.binary_join_element_wise("[", joined, "]", "")
        arrays.append(values.cast(kind(column)))
    return pa.table(arrays, names=COLUMNS)


def ordered(table):
    """Sort a table on every column so that the row order does not matter."""
    table = table.combine_chunks()
    keys = [(c, "ascending") for c in COLUMNS]
    return table.take(pc.sort_indices(table, sort_keys=keys))


def differences(first, second):
    """Count, per column, the positions where two sorted tables differ."""
    different = {}
    for column in COLUMNS:
        a, b = first[column], second[column]
        # Two NULL cells are equal, a NULL against a value is a difference.
        same = pc.fill_null(pc.equal(a, b), False)
        both_null = pc.and_(pc.is_null(a), pc.is_null(b))
        count = first.num_rows - pc.sum(pc.or_(same, both_null)).as_py()
        if count:
            different[column] = count
    return different


def compare_month(connection, filesystem, bucket, month, directory):
    """Compare one month, print its line, and return whether it is equal."""
    first = ordered(lake(cleaned_months.read_month(month, filesystem, bucket)))
    second = ordered(warehouse(connection, month, directory))
    equal = first.equals(second)
    details = ""
    # Positions only line up when both branches hold as many rows.
    if not equal and first.num_rows == second.num_rows:
        details = (" positions that differ per column: "
                   f"{differences(first, second)}")
    print(month, "branch 1 rows", first.num_rows, "branch 2 rows",
          second.num_rows, "columns", len(COLUMNS),
          "NULL cells", sum(first[c].null_count for c in COLUMNS),
          "flagged rows",
          pc.sum(pc.not_equal(first["quality_flags"], "[]")).as_py(),
          "EQUAL" if equal else "DIFFERENT" + details, flush=True)
    return equal


def main():
    """Compare the three months and return the exit status."""
    filesystem, bucket = cleaned_months.from_environment()
    connection = connect()
    failed = 0
    # LIMIT: each month is exported to a temporary CSV file and both branches
    # are held in memory. A larger month needs a chunked comparison.
    with tempfile.TemporaryDirectory(
            dir=sys.argv[1] if len(sys.argv) > 1 else None) as directory:
        for month in MONTHS:
            if not compare_month(connection, filesystem, bucket, month,
                                 directory):
                failed += 1
    print("months that differ", failed)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
