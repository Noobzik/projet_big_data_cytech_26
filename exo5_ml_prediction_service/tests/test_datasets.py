"""Check the month assignment and the exclusions of the training inputs."""

from datetime import datetime

import numpy as np
import pyarrow.fs as pafs
import pytest

import cleaned_months
import datasets
from conftest import BUCKET, publish, table

MAY, JUNE, JULY = datasets.MONTHS
AMBIGUOUS, NONEXISTENT = datasets.UNUSABLE_PICKUP


def pickup(day, hour=12, month=6, year=2026, minute=0):
    """Return a local pickup time."""
    return datetime(year, month, day, hour, minute)


def row(when, origin=1, destination=2, count=1, total="10.00", flags=()):
    """Return one cleaned row."""
    return (when, origin, destination, count, total, list(flags))


def test_month_follows_the_pickup_date_not_the_partition():
    rows = table(row(pickup(31, 23, 5, minute=59)), row(pickup(1, 0)),
                 row(pickup(30, 23, minute=59)), row(pickup(1, 0, 7)))
    counts, trips = datasets.split(rows, JUNE, (MAY, JUNE))
    assert counts["pickups"] == {MAY: 1, JUNE: 2, JULY: 1}
    assert counts["setAside"] == {JULY: 1}
    assert len(trips[MAY]) == 1 and len(trips[JUNE]) == 2
    assert counts["datasets"][MAY]["eligible"] == 1


def test_late_pickups_of_the_july_partition_are_set_aside():
    rows = table(row(pickup(30, 22)), row(pickup(1, 1, 7)),
                 row(pickup(31, 9, 5)))
    counts, trips = datasets.split(rows, JULY, (JULY,))
    assert counts["setAside"] == {MAY: 1, JUNE: 1}
    assert list(trips) == [JULY]
    assert len(trips[JULY]) == 1


def test_hour_weekday_and_date_are_wall_clock():
    rows = table(row(pickup(1, 8, minute=30)), row(pickup(7, 23, minute=59)))
    _, trips = datasets.split(rows, JUNE, (JUNE,))
    june = trips[JUNE]
    assert june.hour.tolist() == [8, 23]
    assert june.weekday.tolist() == [0, 6]
    epoch = datetime(1970, 1, 1)
    assert june.date.tolist() == [(pickup(1, 0) - epoch).days,
                                  (pickup(7, 0) - epoch).days]


def test_exclusions_are_counted_separately():
    rows = table(
        row(pickup(2), total=None),
        row(pickup(3), total="-0.01"),
        row(pickup(4), total="-52.30"),
        row(pickup(5), total="0.00"),
        row(pickup(6), total="18.75"),
        row(None),
        row(pickup(7), flags=[AMBIGUOUS]),
        row(pickup(8), flags=[NONEXISTENT, "pickup_outside_source_month"]),
        row(pickup(30, 23, 4)),
        row(pickup(1, 0, 8)),
        row(pickup(1, 0, 1, 2009)),
    )
    counts, trips = datasets.split(rows, JUNE, (JUNE,))
    assert counts["rowsRead"] == 11
    assert counts["unusablePickup"] == 3
    assert counts["outsideMayToJuly"] == 3
    assert counts["datasets"][JUNE] == {"nullTotal": 1, "negativeTotal": 2,
                                        "eligible": 2}
    assert trips[JUNE].total.tolist() == [0.0, 18.75]


def test_unusable_pickup_is_counted_once():
    rows = table(row(None, total=None), row(None, total="-3.00"),
                 row(pickup(9), total=None, flags=[AMBIGUOUS]))
    counts, _ = datasets.split(rows, JUNE, (JUNE,))
    assert counts["unusablePickup"] == 3
    assert counts["datasets"][JUNE] == {"nullTotal": 0, "negativeTotal": 0,
                                        "eligible": 0}


def test_dropoff_flags_keep_the_pickup_usable():
    rows = table(row(pickup(9), flags=[
        "ambiguous_local_time:tpep_dropoff_datetime",
        "nonexistent_local_time:tpep_dropoff_datetime",
        "dropoff_before_pickup"]))
    counts, trips = datasets.split(rows, JUNE, (JUNE,))
    assert counts["unusablePickup"] == 0
    assert len(trips[JUNE]) == 1


def test_unknown_passenger_count_stays_distinct_from_zero():
    rows = table(row(pickup(2), count=None), row(pickup(3), count=0),
                 row(pickup(4), count=3))
    _, trips = datasets.split(rows, JUNE, (JUNE,))
    passengers = trips[JUNE].passengers
    assert np.isnan(passengers[0])
    assert passengers[1:].tolist() == [0.0, 3.0]


UNMATCHED_PICKUP = "unrecognized_zone:PULocationID"
UNMATCHED_DESTINATION = "unrecognized_zone:DOLocationID"


@pytest.mark.parametrize("origin, destination, flags, group", [
    (1, 2, [], "internal"),
    (300, 7, [], "internal"),
    (265, 2, [], "inbound"),
    (1, 265, [], "outbound"),
    (265, 265, [], "zone_265_both_ends"),
    (264, 1, [], "zone_264"),
    (1, 264, [], "zone_264"),
    (265, 264, [], "zone_264"),
    (264, 264, [], "zone_264"),
    (None, 1, [], "missing_zone_key"),
    (265, None, [], "missing_zone_key"),
    (None, 264, [], "missing_zone_key"),
    (300, 265, [UNMATCHED_PICKUP], "unmatched_zone_key"),
    (1, 999, [UNMATCHED_DESTINATION], "unmatched_zone_key"),
    (300, 264, [UNMATCHED_PICKUP], "unmatched_zone_key"),
    (None, 999, [UNMATCHED_DESTINATION], "missing_zone_key"),
])
def test_category_and_first_refusal_reason(origin, destination, flags,
                                           group):
    rows = table(row(pickup(2), origin, destination, flags=flags))
    _, trips = datasets.split(rows, JUNE, (JUNE,))
    june = trips[JUNE]
    assert len(june) == 1
    assert june.counts()[group] == 1
    assert sum(june.counts().values()) == 1


def test_refused_trips_stay_eligible():
    rows = table(row(pickup(2), 264, 1), row(pickup(3), None, 1),
                 row(pickup(4), 265, 265), row(pickup(5)))
    counts, trips = datasets.split(rows, JUNE, (JUNE,))
    assert counts["datasets"][JUNE]["eligible"] == 4
    assert len(trips[JUNE].of(*datasets.REFUSALS)) == 3


def test_a_mismatch_fails_the_read(monkeypatch):
    rows = table(row(pickup(2, month=5)), row(pickup(3)))
    monkeypatch.setattr(datasets, "month_code", lambda month: 202605)
    with pytest.raises(ValueError, match="do not reconcile"):
        datasets.split(rows, JUNE, (JUNE,))


@pytest.fixture
def lake(tmp_path):
    """Publish a June partition with a May and a July pickup."""
    publish(tmp_path, JUNE, (
        table(row(pickup(31, 22, 5)), row(pickup(2)), row(pickup(1, 0, 7))),
        table(row(pickup(3), total="-1.00"), row(pickup(4)))))
    return tmp_path, pafs.SubTreeFileSystem(str(tmp_path),
                                            pafs.LocalFileSystem())


def test_read_keeps_only_the_six_columns(lake, monkeypatch):
    root, filesystem = lake
    requested = []
    read_month = cleaned_months.read_month

    def record(month, *arguments, columns=None):
        requested.append((month, columns))
        return read_month(month, *arguments, columns=columns)

    monkeypatch.setattr(cleaned_months, "read_month", record)
    receipts, reads, trips = datasets.read((JUNE,), (MAY, JUNE),
                                           filesystem, BUCKET)
    assert requested == [(JUNE, datasets.COLUMNS)]
    assert datasets.COLUMNS == [
        "tpep_pickup_datetime", "PULocationID", "DOLocationID",
        "passenger_count", "total_amount", "quality_flags"]
    assert receipts == {JUNE: cleaned_months.certified(JUNE, filesystem,
                                                       BUCKET)}
    assert datasets.inputs(receipts[JUNE]) == {"contractVersion": 1,
                                               "sourceSha256": "a" * 64,
                                               "lookupSha256": "b" * 64}
    assert reads[0]["setAside"] == {JULY: 1}
    assert {month: len(t) for month, t in trips.items()} == {MAY: 1, JUNE: 2}
    summary = datasets.summary(reads, trips)
    assert summary[JUNE]["pickups"] == 3
    assert summary[JUNE]["negativeTotal"] == 1
    assert summary[JUNE]["groups"]["internal"] == 2


def test_read_fails_when_the_receipt_changes(lake, monkeypatch):
    root, filesystem = lake
    read_month = cleaned_months.read_month

    def read_then_replace(month, *arguments, **options):
        found = read_month(month, *arguments, **options)
        path = root / BUCKET / cleaned_months.RECEIPT_KEY.format(month=month)
        path.write_text(path.read_text().replace("16:31:06", "16:40:00"))
        return found

    monkeypatch.setattr(cleaned_months, "read_month", read_then_replace)
    with pytest.raises(ValueError, match="changed while it was read"):
        datasets.read((JUNE,), (JUNE,), filesystem, BUCKET)


def test_read_refuses_an_uncertified_month(lake):
    root, filesystem = lake
    (root / BUCKET / cleaned_months.RECEIPT_KEY.format(month=JUNE)).unlink()
    with pytest.raises(FileNotFoundError):
        datasets.read((JUNE,), (JUNE,), filesystem, BUCKET)
