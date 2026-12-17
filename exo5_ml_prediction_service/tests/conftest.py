"""Publish cleaned months and build trips for the tests."""

from datetime import datetime, timedelta
from decimal import Decimal
import json

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

import cleaned_months
import datasets

BUCKET = "nyc-taxi"
AMOUNT = pa.decimal128(12, 2)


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


def table(*rows):
    """Build cleaned rows with the columns that a read keeps.

    Parameters
    ----------
    *rows : tuple
        Pickup datetime, pickup zone, destination zone, passenger count,
        total as a string, and quality flags. None stands for NULL.

    Returns
    -------
    pyarrow.Table
        The rows, with a ``trip_distance`` column that no read keeps.
    """
    pickup, origin, destination, count, total, flags = zip(*rows)
    return pa.table({
        "tpep_pickup_datetime": pa.array(pickup, pa.timestamp("us")),
        "passenger_count": pa.array(count, pa.int64()),
        "trip_distance": pa.array([1.0] * len(rows)),
        "PULocationID": pa.array(origin, pa.int32()),
        "DOLocationID": pa.array(destination, pa.int32()),
        "total_amount": pa.array(
            [None if t is None else Decimal(t) for t in total], AMOUNT),
        "quality_flags": pa.array(flags, pa.list_(pa.string())),
    })


def generated(month, rows, seed):
    """Generate cleaned rows of one month with a known fare structure.

    Parameters
    ----------
    month : str
        Month of the pickups, written ``YYYY-MM``.
    rows : int
        Number of rows.
    seed : int
        Seed of the generator.

    Returns
    -------
    pyarrow.Table
        Rows of five geographic zones, with inbound, outbound, 264, and
        missing keys, unknown counts, and totals that grow with the zone
        distance.
    """
    random = np.random.default_rng(seed)
    start = datetime(int(month[:4]), int(month[5:]), 1)
    minutes = random.integers(0, 28 * 24 * 60, rows)
    zones = np.array([1, 2, 3, 4, 5, 265, 264])
    weights = np.array([0.2, 0.2, 0.15, 0.15, 0.13, 0.12, 0.05])
    origin = random.choice(zones, rows, p=weights)
    destination = random.choice(zones, rows, p=weights)
    count = random.integers(0, 5, rows)
    unknown = random.random(rows) < 0.25
    fare = (8.0 + 4.0 * np.abs(origin % 50 - destination % 50)
            + 6.0 * unknown + random.normal(0.0, 2.0, rows))
    return table(*[
        (start + timedelta(minutes=int(minutes[i])),
         None if i % 97 == 0 else int(origin[i]), int(destination[i]),
         None if unknown[i] else int(count[i]), f"{fare[i]:.2f}", [])
        for i in range(rows)])


def trips(*rows):
    """Build eligible trips from tuples of inputs and totals.

    Parameters
    ----------
    *rows : tuple
        Pickup zone, destination zone, hour, weekday, date, passenger count
        or None, total, and group name.

    Returns
    -------
    datasets.Trips
        The trips, in order.
    """
    origin, destination, hour, weekday, date, count, total, group = zip(
        *rows)
    return datasets.Trips(
        pickup_zone=np.array(origin, dtype=np.int64),
        destination_zone=np.array(destination, dtype=np.int64),
        hour=np.array(hour, dtype=np.int64),
        weekday=np.array(weekday, dtype=np.int64),
        date=np.array(date, dtype=np.int64),
        passengers=np.array([np.nan if c is None else c for c in count],
                            dtype=np.float64),
        total=np.array(total, dtype=np.float64),
        group=np.array([datasets.GROUPS.index(g) for g in group],
                       dtype=np.int64))
