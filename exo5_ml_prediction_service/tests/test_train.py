"""Check the order of the reads and the report of a run on a local lake."""

from datetime import datetime
import json

import pyarrow.fs as pafs
import pytest

import cleaned_months
import datasets
import evaluation
import train
from conftest import BUCKET, generated, publish, table

MAY, JUNE, JULY = datasets.MONTHS


@pytest.fixture
def lake(tmp_path):
    """Publish three generated months with pickups outside their file."""
    late = table(
        (datetime(2026, 7, 1, 0, 5), 1, 2, 1, "11.00", []),
        (datetime(2026, 6, 30, 23, 50), 2, 3, 1, "13.00", []),
        (datetime(2026, 8, 1, 0, 0), 2, 3, 1, "13.00", []),
        (None, 2, 3, 1, "13.00", []),
    )
    for index, month in enumerate(datasets.MONTHS):
        parts = [generated(month, 1500, index)]
        if month == JUNE:
            parts.append(late.slice(0, 1))
        if month == JULY:
            parts.append(late.slice(1))
        publish(tmp_path, month, parts)
    return pafs.SubTreeFileSystem(str(tmp_path), pafs.LocalFileSystem())


def test_july_is_opened_only_after_the_freeze(lake, monkeypatch):
    events = []
    read_month = cleaned_months.read_month
    freeze = evaluation.freeze

    def record_read(month, *arguments, **options):
        events.append(("read", month))
        return read_month(month, *arguments, **options)

    def record_freeze(*arguments):
        selection = freeze(*arguments)
        events.append(("freeze", selection))
        return selection

    monkeypatch.setattr(cleaned_months, "read_month", record_read)
    monkeypatch.setattr(evaluation, "freeze", record_freeze)
    report = train.run(lake, BUCKET)
    frozen = [i for i, event in enumerate(events) if event[0] == "freeze"]
    assert len(frozen) == 1
    before, after = events[:frozen[0]], events[frozen[0] + 1:]
    assert before == [("read", MAY), ("read", JUNE)]
    assert after == [("read", MAY), ("read", JUNE), ("read", JULY)]
    assert report["selection"] == events[frozen[0]][1].as_dict()
    assert report["reads"][1]["setAside"] == {JULY: 1}
    july = report["july"]
    assert july["reads"][2]["setAside"] == {MAY: 0, JUNE: 1}
    assert july["reads"][2]["outsideMayToJuly"] == 1
    assert july["reads"][2]["unusablePickup"] == 1
    assert july["dataset"][JULY]["pickups"] == 1501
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
    assert set(report["receipts"]) == {MAY, JUNE}
    assert set(report["july"]["receipts"]) == {MAY, JUNE, JULY}
    assert report["runSeconds"] > 0
    printed = capsys.readouterr().out.splitlines()
    selected = report["selection"]["candidate"]
    assert printed[0].startswith(f"Selected {selected}")
    assert len(printed) == 3


def test_a_changed_month_stops_the_test(lake, monkeypatch):
    choose = train.choose

    def choose_then_republish(filesystem, bucket):
        report, selection = choose(filesystem, bucket)
        report["receipts"][JUNE] = {**report["receipts"][JUNE],
                                    "sourceSha256": "c" * 64}
        return report, selection

    monkeypatch.setattr(train, "choose", choose_then_republish)
    with pytest.raises(ValueError, match="changed before the July test"):
        train.run(lake, BUCKET)
