"""Check the certified reads of the three cleaned months in RustFS.

These tests run only with ``-m live``. They need the RustFS service, the
three months published by M3.3, and the zone lookup of the reference
snapshot published by M2.3. A missing month, object, or service fails them.
"""

import csv
import hashlib
import io

import pytest

import cleaned_months
import datasets

pytestmark = pytest.mark.live

PICKUPS = {"2026-05": 4090823, "2026-06": 3837239, "2026-07": 3530063}
OUTSIDE = 68
ROWS = 11458193
LOOKUP = "nyc_reference/tlc/20260919T204934Z/taxi_zone_lookup.csv"


@pytest.fixture(scope="module")
def lake():
    """Return the filesystem and the bucket of the process environment."""
    return cleaned_months.from_environment()


def test_the_three_months_are_certified(lake):
    receipts = [cleaned_months.certified(month, *lake)
                for month in datasets.MONTHS]
    assert {r["contractVersion"] for r in receipts} == {1}
    assert len({r["reference"]["lookupSha256"] for r in receipts}) == 1
    assert sum(r["cleaned"]["rows"] for r in receipts) == ROWS


def test_the_reference_figures_reconcile(lake):
    _, reads, trips = datasets.read(datasets.MONTHS, datasets.MONTHS, *lake)
    assert sum(r["rowsRead"] for r in reads) == ROWS
    assert {month: sum(r["pickups"][month] for r in reads)
            for month in datasets.MONTHS} == PICKUPS
    assert sum(r["outsideMayToJuly"] for r in reads) == OUTSIDE
    assert sum(r["unusablePickup"] for r in reads) == 0
    summary = datasets.summary(reads, trips)
    for month, found in summary.items():
        assert found["pickups"] == PICKUPS[month]
        assert found["pickups"] == (found["nullTotal"]
                                    + found["negativeTotal"]
                                    + found["eligible"])
        assert sum(found["groups"].values()) == found["eligible"]


def test_the_zone_lookup_has_the_zone_keys_of_inference(lake):
    filesystem, bucket = lake
    with filesystem.open_input_stream(f"{bucket}/{LOOKUP}") as stream:
        data = stream.read()
    rows = csv.DictReader(io.StringIO(data.decode("utf-8-sig")))
    assert sorted(int(row["LocationID"]) for row in rows) == list(
        datasets.ZONE_KEYS)
    may = cleaned_months.certified(datasets.TRAINING, *lake)
    assert hashlib.sha256(data).hexdigest() == may["reference"][
        "lookupSha256"]
