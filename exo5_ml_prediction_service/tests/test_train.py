"""Check the order of the reads and the report of a run on a local lake."""

from dataclasses import replace
from datetime import datetime
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.fs as pafs
import pyarrow.parquet as pq
import pytest

import candidates
import cleaned_months
import datasets
import evaluation
import train
from conftest import BUCKET, generated, publish, table

MAY, JUNE, JULY = datasets.MONTHS
INPUTS = {"contractVersion": 1, "sourceSha256": "a" * 64,
          "lookupSha256": "b" * 64}
EPOCH = datetime(1970, 1, 1)


@pytest.fixture
def lake(tmp_path):
    """Publish three generated months with pickups outside their file."""
    late = table(
        (datetime(2026, 7, 2, 8, 0), 3, 4, 2, "17.00", []),
        (datetime(2026, 7, 1, 0, 5), 1, 2, 1, "11.00", []),
        (datetime(2026, 6, 30, 23, 50), 2, 3, 1, "13.00", []),
        (datetime(2026, 8, 1, 0, 0), 2, 3, 1, "13.00", []),
        (None, 2, 3, 1, "13.00", []),
    )
    extra = {MAY: late.slice(0, 1), JUNE: late.slice(1, 1),
             JULY: late.slice(2)}
    for index, month in enumerate(datasets.MONTHS):
        publish(tmp_path, month, [generated(month, 1500, index),
                                  extra[month]])
    return pafs.SubTreeFileSystem(str(tmp_path), pafs.LocalFileSystem())


def record(monkeypatch, events):
    """Record the partition reads and the fits of a run in ``events``."""
    read_month, fit = cleaned_months.read_month, candidates.fit

    def record_read(month, *arguments, **options):
        events.append(("read", month))
        return read_month(month, *arguments, **options)

    def record_fit(candidate, *arguments):
        events.append(("fit", candidate))
        return fit(candidate, *arguments)

    monkeypatch.setattr(cleaned_months, "read_month", record_read)
    monkeypatch.setattr(candidates, "fit", record_fit)


def reads(events):
    """Return the partition reads among recorded events."""
    return [event for event in events if event[0] == "read"]


def matches(trips, when, origin, destination, total):
    """Count the trips with one pickup hour, pair of zones, and total."""
    return int(((trips.date == (when - EPOCH).days)
                & (trips.hour == when.hour)
                & (trips.pickup_zone == origin)
                & (trips.destination_zone == destination)
                & (trips.total == total)).sum())


def test_july_is_opened_only_after_the_freeze(lake, monkeypatch):
    events, scored = [], []
    freeze, categories = evaluation.freeze, evaluation.categories

    def record_freeze(*arguments):
        selection = freeze(*arguments)
        events.append(("freeze", selection))
        return selection

    def record_categories(model, trips, *arguments):
        scored.append(trips)
        return categories(model, trips, *arguments)

    record(monkeypatch, events)
    monkeypatch.setattr(evaluation, "freeze", record_freeze)
    monkeypatch.setattr(evaluation, "categories", record_categories)
    report = train.run(lake, BUCKET)
    frozen = [i for i, event in enumerate(events) if event[0] == "freeze"]
    assert len(frozen) == 1
    before, after = events[:frozen[0]], events[frozen[0] + 1:]
    assert reads(before) == [("read", MAY), ("read", JUNE)]
    assert reads(after) == [("read", MAY), ("read", JUNE), ("read", JULY)]
    # The July test refits the frozen candidate between the second read of
    # June and the read of July, and fits nothing after it.
    assert after[-4:] == [("read", MAY), ("read", JUNE),
                          ("fit", report["selection"]["candidate"]),
                          ("read", JULY)]
    assert report["selection"] == events[frozen[0]][1].as_dict()
    assert [r["setAside"] for r in report["reads"]] == [{JULY: 1},
                                                        {JULY: 1}]
    july = report["july"]
    assert july["reads"][2]["setAside"] == {MAY: 0, JUNE: 1}
    assert july["reads"][2]["outsideMayToJuly"] == 1
    assert july["reads"][2]["unusablePickup"] == 1
    dataset = july["dataset"][JULY]
    assert dataset["pickups"] == 1502
    assert dataset["pickups"] == (dataset["nullTotal"]
                                  + dataset["negativeTotal"]
                                  + dataset["eligible"])
    # Two candidates are scored in June, then the frozen model in July.
    assert len(scored) == 3
    test = scored[-1]
    # The July pickups of the May and June partitions are scored once each.
    assert matches(test, datetime(2026, 7, 2, 8), 3, 4, 17.0) == 1
    assert matches(test, datetime(2026, 7, 1, 0), 1, 2, 11.0) == 1
    assert july["categories"]["internal"]["servedTrips"] == len(
        test.of("internal"))
    assert july["model"]["trainingTrips"] == report["selection"][
        "trainingTrips"]


def test_main_writes_a_strict_json_report(lake, monkeypatch, tmp_path,
                                          capsys):
    monkeypatch.setattr(cleaned_months, "from_environment",
                        lambda: (lake, BUCKET))
    path = tmp_path / "out" / "report.json"
    assert train.main(["--report", str(path)]) == 0
    report = json.loads(path.read_text())
    assert report["task"] == "M6.2"
    assert report["preferenceOrder"] == ["zone_pair_mean",
                                         "gradient_boosting"]
    assert set(report["versions"]) == {"python", "numpy", "pyarrow",
                                       "scikit-learn"}
    assert report["receipts"] == {MAY: INPUTS, JUNE: INPUTS}
    assert report["july"]["receipts"] == {MAY: INPUTS, JUNE: INPUTS,
                                          JULY: INPUTS}
    assert report["runSeconds"] > 0
    printed = capsys.readouterr().out.splitlines()
    selected = report["selection"]["candidate"]
    assert printed[0].startswith(f"Selected {selected}")
    assert len(printed) == 3
    # The baselines are the May means, never the June ones.
    _, _, trips = datasets.read((MAY, JUNE), (MAY, JUNE), lake, BUCKET)
    assert report["baselines"] == candidates.baselines(trips[MAY])
    assert report["baselines"] != candidates.baselines(trips[JUNE])


@pytest.mark.parametrize("scores, printed", [
    ({"rmse": 1.5, "mae": 1.25, "r2": None},
     "RMSE 1.5000, MAE 1.2500, R2 n/a."),
    ({"rmse": None, "mae": None, "r2": None}, "RMSE n/a, MAE n/a, R2 n/a."),
])
def test_summary_prints_an_undefined_score_as_n_a(scores, printed):
    report = {"selection": {"candidate": "zone_pair_mean",
                            "passengerCount": False, "directions": []},
              "july": {"overall": {"servedTrips": 1, **scores}},
              "runSeconds": 1.0}
    lines = train.summary(report, Path("report.json")).splitlines()
    assert lines[1] == f"July: 1 served trips, {printed}"


def republish(root, month, reorder):
    """Publish a month again with a new ``completedAt`` in its receipt.

    With ``reorder``, the same rows replace the files in reverse order, and
    both markers describe the new file, so the four reader checks pass.
    """
    receipt = root / BUCKET / cleaned_months.RECEIPT_KEY.format(month=month)
    if reorder:
        listed = json.loads(receipt.read_text())["cleaned"]["objects"]
        paths = [root / BUCKET / entry["key"] for entry in listed]
        rows = pa.concat_tables([pq.ParquetFile(p).read() for p in paths])
        for path in paths:
            path.unlink()
        publish(root, month, [rows.take(pa.array(
            range(rows.num_rows - 1, -1, -1)))])
    document = json.loads(receipt.read_text())
    document["completedAt"] = "2026-12-11T09:00:00Z"
    receipt.write_text(json.dumps(document))


@pytest.mark.parametrize("reorder", [False, True],
                         ids=["new-completed-at", "new-order"])
@pytest.mark.parametrize("month", [MAY, JUNE])
def test_a_republished_month_stops_the_july_test(lake, tmp_path, monkeypatch,
                                                 month, reorder):
    events = []
    choose = train.choose

    def choose_then_republish(filesystem, bucket):
        found = choose(filesystem, bucket)
        republish(tmp_path, month, reorder)
        events.append(("republished", month))
        return found

    record(monkeypatch, events)
    monkeypatch.setattr(train, "choose", choose_then_republish)
    with pytest.raises(ValueError,
                       match=f"{month} changed before the July test"):
        train.run(lake, BUCKET)
    after = events[events.index(("republished", month)) + 1:]
    assert after == [("read", MAY), ("read", JUNE)]


def test_changed_may_trips_stop_the_july_test(lake, monkeypatch):
    receipts, _, trips = datasets.read((MAY, JUNE), (MAY, JUNE), lake,
                                       BUCKET)
    may = trips[MAY]
    selection = evaluation.freeze("zone_pair_mean", False, (), may,
                                  candidates.baselines(may), receipts)
    selection = replace(selection,
                        training_trips=selection.training_trips + 1)
    events = []
    record(monkeypatch, events)
    with pytest.raises(ValueError,
                       match="the May trips of the frozen selection changed"):
        evaluation.july_test(selection, lake, BUCKET)
    assert events == [("read", MAY), ("read", JUNE)]
