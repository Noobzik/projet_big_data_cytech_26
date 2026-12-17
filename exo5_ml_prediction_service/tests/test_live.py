"""Check the certified reads of the three cleaned months in RustFS.

These tests run only with ``-m live``. They need the RustFS service and
the three months published by M3.3. A missing month or service fails them.
"""

import pytest

import cleaned_months
import datasets

pytestmark = pytest.mark.live

PICKUPS = {"2026-05": 4090823, "2026-06": 3837239, "2026-07": 3530063}
OUTSIDE = 68
ROWS = 11458193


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
