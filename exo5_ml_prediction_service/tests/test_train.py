"""Check the reads, the report, and the saved model of a local run."""

from dataclasses import replace
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

import artifacts
import candidates
import cleaned_months
import datasets
import evaluation
import train
from conftest import BUCKET, publish, three_months

MAY, JUNE, JULY = datasets.MONTHS
INPUTS = {"contractVersion": 1, "sourceSha256": "a" * 64,
          "lookupSha256": "b" * 64}
EPOCH = datetime(1970, 1, 1)
PROJECT = Path(__file__).resolve().parents[1]
# Prints the help of train.py, after blocking the tzdata package when the
# first argument asks for it.
HELP = """
import runpy
import sys

if sys.argv[1] == "blocked":
    sys.modules["tzdata"] = None
sys.argv = ["train.py", "--help"]
runpy.run_path("train.py", run_name="__main__")
"""
# Runs train.py on the local lake whose root and bucket come first, after
# making every replacement of a file fail as on a full disk.
FULL_DISK = """
import os
import runpy
import sys

import pyarrow.fs as pafs

import cleaned_months

root, bucket = sys.argv[1:3]


def failing(source, target):
    raise OSError("disk full")


cleaned_months.from_environment = lambda: (
    pafs.SubTreeFileSystem(root, pafs.LocalFileSystem()), bucket)
os.replace = failing
sys.argv = ["train.py", *sys.argv[3:]]
runpy.run_path("train.py", run_name="__main__")
"""
REPORT_KEYS = {"task", "runDate", "versions", "receipts", "reads",
               "datasets", "preferenceOrder", "settings", "baselines",
               "step1", "step2", "step3", "selection", "destinationValue",
               "july", "runSeconds"}


@pytest.fixture
def lake(tmp_path):
    """Publish three generated months with pickups outside their file."""
    return three_months(tmp_path)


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


def test_save_model_keeps_the_model_that_july_scored(lake, monkeypatch,
                                                     tmp_path, capsys):
    monkeypatch.setattr(cleaned_months, "from_environment",
                        lambda: (lake, BUCKET))
    monkeypatch.chdir(tmp_path)
    events, scored, published = [], [], []
    categories, publish_model = evaluation.categories, artifacts.publish

    def record_categories(model, *arguments):
        scored.append(model)
        return categories(model, *arguments)

    def record_publish(path, model, *arguments):
        published.append(model)
        return publish_model(path, model, *arguments)

    record(monkeypatch, events)
    monkeypatch.setattr(evaluation, "categories", record_categories)
    monkeypatch.setattr(artifacts, "publish", record_publish)
    assert train.main(["--report", "with.json", "--save-model"]) == 0
    saved = capsys.readouterr().out.splitlines()
    fits = [event for event in events if event[0] == "fit"]
    # The July test scores the last model, and that instance is saved.
    assert len(published) == 1 and published[0] is scored[-1]
    assert saved[3] == f"Model written to {train.SAVED_MODEL}."
    model, manifest = artifacts.load(tmp_path / train.SAVED_MODEL)
    report = json.loads((tmp_path / "with.json").read_text())
    assert manifest["selection"] == report["selection"]
    assert manifest["model"] == candidates.describe(published[0])
    assert manifest["inputs"] == report["receipts"] == {MAY: INPUTS,
                                                        JUNE: INPUTS}
    july = report["july"]["overall"]
    assert manifest["evaluation"] == {
        "task": "M6.2", "runDate": report["runDate"],
        "servedTrips": july["servedTrips"], "rmse": july["rmse"],
        "mae": july["mae"], "r2": july["r2"]}
    events.clear()
    assert train.main(["--report", "without.json"]) == 0
    printed = capsys.readouterr().out.splitlines()
    # The export fits nothing beyond the run without the flag.
    assert [event for event in events if event[0] == "fit"] == fits
    assert len(published) == 1 and len(printed) == 3 and len(saved) == 4
    assert saved[:2] == printed[:2]
    without = json.loads((tmp_path / "without.json").read_text())
    for found in (report, without):
        del found["runDate"], found["runSeconds"]
    assert report == without


def test_save_model_without_a_path_keeps_the_versioned_model(
        lake, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cleaned_months, "from_environment",
                        lambda: (lake, BUCKET))
    monkeypatch.chdir(tmp_path)
    versioned = tmp_path / "models" / "fare-v1.zip"
    versioned.parent.mkdir()
    data = (PROJECT / artifacts.ARCHIVE).read_bytes()
    versioned.write_bytes(data)
    assert train.main(["--save-model"]) == 0
    printed = capsys.readouterr().out.splitlines()
    assert printed[3] == f"Model written to {Path('build', 'fare-v1.zip')}."
    assert versioned.read_bytes() == data
    assert list(versioned.parent.iterdir()) == [versioned]
    built = tmp_path / "build"
    assert sorted(path.name for path in built.iterdir()) == [
        "fare-v1.zip", "m6-2-evaluation.json"]
    artifacts.load(built / "fare-v1.zip")


def test_a_stopped_july_test_saves_no_model(lake, tmp_path, monkeypatch):
    monkeypatch.setattr(cleaned_months, "from_environment",
                        lambda: (lake, BUCKET))
    choose = train.choose

    def choose_then_republish(filesystem, bucket):
        found = choose(filesystem, bucket)
        republish(tmp_path, MAY, False)
        return found

    monkeypatch.setattr(train, "choose", choose_then_republish)
    earlier = tmp_path / "models" / "fare.zip"
    earlier.parent.mkdir()
    earlier.write_bytes(b"earlier artifact")
    with pytest.raises(ValueError, match="changed before the July test"):
        train.main(["--report", str(tmp_path / "report.json"),
                    "--save-model", str(earlier)])
    assert earlier.read_bytes() == b"earlier artifact"
    assert list(earlier.parent.iterdir()) == [earlier]
    assert not (tmp_path / "report.json").exists()


@pytest.mark.parametrize("same", [
    "identical", "identical-new-file", "relative-and-absolute",
    "new-relative-and-absolute", "new-with-dot-dot", "symbolic-link",
    "hard-link"])
def test_a_report_that_names_the_archive_stops_before_any_read(
        tmp_path, monkeypatch, capsys, same):
    def forbidden(*arguments):
        raise AssertionError("the run read or evaluated data")

    monkeypatch.setattr(cleaned_months, "from_environment", forbidden)
    monkeypatch.setattr(train, "evaluate", forbidden)
    monkeypatch.chdir(tmp_path)
    archive = tmp_path / "models" / "fare-v1.zip"
    archive.parent.mkdir()
    archive.write_bytes(b"earlier artifact")
    if same == "identical":
        arguments = ["--report", str(archive), "--save-model", str(archive)]
    elif same == "identical-new-file":
        arguments = ["--report", "models/new.zip",
                     "--save-model", "models/new.zip"]
    elif same == "relative-and-absolute":
        # The default archive path is relative to the working directory.
        default = tmp_path / train.SAVED_MODEL
        default.parent.mkdir()
        default.write_bytes(b"earlier artifact")
        arguments = ["--report", str(default), "--save-model"]
    elif same == "new-relative-and-absolute":
        arguments = ["--report", "models/new.zip",
                     "--save-model", str(tmp_path / "models" / "new.zip")]
    elif same == "new-with-dot-dot":
        arguments = ["--report", "models/../models/new.zip",
                     "--save-model", "models/new.zip"]
    elif same == "symbolic-link":
        (tmp_path / "report.json").symlink_to(archive)
        arguments = ["--report", "report.json", "--save-model", str(archive)]
    else:
        os.link(archive, tmp_path / "report.json")
        arguments = ["--report", "report.json",
                     "--save-model", "models/fare-v1.zip"]
    listing = sorted(tmp_path.rglob("*"))
    with pytest.raises(SystemExit) as stopped:
        train.main(arguments)
    assert stopped.value.code == 2
    printed = capsys.readouterr()
    assert printed.out == ""
    assert printed.err.splitlines()[-1].endswith(
        "error: --report and --save-model name the same file")
    assert sorted(tmp_path.rglob("*")) == listing
    assert archive.read_bytes() == b"earlier artifact"
    if same in ("symbolic-link", "hard-link"):
        assert (tmp_path / "report.json").read_bytes() == b"earlier artifact"


def test_a_report_beside_the_archive_is_still_written(lake, tmp_path,
                                                      monkeypatch):
    monkeypatch.setattr(cleaned_months, "from_environment",
                        lambda: (lake, BUCKET))
    models = tmp_path / "models"
    models.mkdir()
    report, archive = models / "report.json", models / "fare-v1.zip"
    report.write_bytes(b"earlier report")
    archive.write_bytes(b"earlier artifact")
    assert train.main(["--report", str(report),
                       "--save-model", str(archive)]) == 0
    _, manifest = artifacts.load(archive)
    assert json.loads(report.read_text())["selection"] == manifest[
        "selection"]
    assert sorted(models.iterdir()) == [archive, report]


@pytest.mark.parametrize("first, second", [
    ("R.json", "r.json"), ("é.json", "é.json")],
    ids=["case", "normalization"])
def test_two_spellings_of_one_new_file_keep_the_report(
        lake, tmp_path, monkeypatch, capsys, first, second):
    probe = tmp_path / "probe"
    probe.mkdir()
    (probe / first).write_bytes(b"")
    if not (probe / second).exists():
        pytest.skip(f"this disk keeps {first!r} and {second!r} apart")
    monkeypatch.setattr(cleaned_months, "from_environment",
                        lambda: (lake, BUCKET))
    out = tmp_path / "out"
    with pytest.raises(SystemExit) as stopped:
        train.main(["--report", str(out / first),
                    "--save-model", str(out / second)])
    assert stopped.value.code == 2
    printed = capsys.readouterr()
    assert printed.err.splitlines()[-1].endswith(
        "error: --report and --save-model name the same file")
    # Only the report was written, and it is still the report.
    lines = printed.out.splitlines()
    assert len(lines) == 3 and "Model written to" not in printed.out
    assert [path.name for path in out.iterdir()] == [first]
    assert json.loads((out / first).read_text())["task"] == "M6.2"


def test_a_failed_publication_exits_with_1_after_the_report(lake, tmp_path):
    archive = tmp_path / "models" / "fare-v1.zip"
    archive.parent.mkdir()
    archive.write_bytes(b"earlier artifact")
    report = tmp_path / "report.json"
    run = subprocess.run(
        [sys.executable, "-c", FULL_DISK, str(tmp_path), BUCKET,
         "--report", str(report), "--save-model", str(archive)],
        cwd=PROJECT, capture_output=True, text=True, timeout=300)
    assert run.returncode == 1
    assert run.stderr.splitlines()[-1] == "OSError: disk full"
    printed = run.stdout.splitlines()
    assert len(printed) == 3
    assert printed[2].startswith(f"Report written to {report} in ")
    assert set(json.loads(report.read_text())) == REPORT_KEYS
    assert archive.read_bytes() == b"earlier artifact"
    assert list(archive.parent.iterdir()) == [archive]


@pytest.mark.parametrize("tzdata", ["allowed", "blocked"])
def test_the_help_needs_no_time_zone_database_of_the_system(tzdata):
    # An empty PYTHONTZPATH hides the time zone database of the system, as
    # on Windows. Without tzdata either, no time zone data remains.
    run = subprocess.run([sys.executable, "-c", HELP, tzdata], cwd=PROJECT,
                         env={**os.environ, "PYTHONTZPATH": ""},
                         capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr
    assert run.stdout.startswith("usage: train.py")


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
