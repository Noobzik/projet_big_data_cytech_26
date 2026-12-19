"""Run the inference command in fresh processes on saved models."""

import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

import pytest

import artifacts
import candidates
import evaluation
import inference
import train
from conftest import BUCKET, three_months, trips

PROJECT = Path(__file__).resolve().parents[1]
INTERNAL = PROJECT / "examples" / "internal.json"
REFUSED = PROJECT / "examples" / "refused.json"
# Runs predict.py after making a connection, a fit, and an import of the
# training modules fail, so a run that succeeds used none of them.
GUARD = """
import runpy
import socket
import sys


def refuse(*arguments, **options):
    raise AssertionError("predict.py connected or fitted")


socket.socket.connect = refuse
sys.modules["train"] = None
sys.modules["evaluation"] = None
import candidates
candidates.fit = refuse
candidates.ZonePairMean.fit = refuse
candidates.GradientBoosting.fit = refuse
sys.argv = ["predict.py", *sys.argv[1:]]
runpy.run_path("predict.py", run_name="__main__")
"""
# Blocks the tzdata package before the guarded run.
NO_TZDATA = """
import sys

sys.modules["tzdata"] = None
"""


@pytest.fixture(scope="module")
def saved(tmp_path_factory):
    """Run the evaluation on the local lake and save its model."""
    lake = three_months(tmp_path_factory.mktemp("lake"))
    report, selection, model = train.evaluate(lake, BUCKET)
    report = {"task": "M6.2", "runDate": "2026-12-18T09:00:00+00:00",
              **report}
    path = tmp_path_factory.mktemp("models") / "fare-v1.zip"
    artifacts.publish(path, model, selection, report)
    return path, model, selection


def predict(*arguments, guard=False, zones="system"):
    """Run predict.py in a new process from the project directory.

    ``zones`` is the time zone data left to the process. It is
    ``"system"``, ``"tzdata"`` for the package alone, or None for no data
    at all, which also runs the guard.
    """
    start = ["predict.py"]
    if guard or zones is None:
        start = ["-c", (NO_TZDATA if zones is None else "") + GUARD]
    # An empty PYTHONTZPATH hides the time zone database of the system.
    env = None if zones == "system" else {**os.environ, "PYTHONTZPATH": ""}
    return subprocess.run([sys.executable, *start, *map(str, arguments)],
                          cwd=PROJECT, env=env, capture_output=True,
                          text=True, timeout=120)


def printed(run):
    """Parse the standard output as one strict JSON result."""
    def reject(constant):
        raise ValueError(f"{constant} is not strict JSON")

    assert run.stdout.endswith("\n") and run.stdout.count("\n") == 1
    found = json.loads(run.stdout, parse_constant=reject)
    assert list(found) == ["status", "estimate_usd", "reason"]
    return found


def test_the_internal_example_gives_the_estimate_in_memory(saved):
    path, model, selection = saved
    run = predict("--input", INTERNAL, "--model", path, guard=True)
    assert run.returncode == 0, run.stderr
    assert run.stderr == ""
    expected = inference.estimate(json.loads(INTERNAL.read_text()), model,
                                  selection.directions)
    assert printed(run) == {
        "status": "estimated",
        "estimate_usd": round(expected["estimate_usd"], 2), "reason": None}


def test_the_refused_example_gets_its_reason(saved):
    path, _, selection = saved
    assert "outbound" not in selection.directions
    run = predict("--input", REFUSED, "--model", path)
    assert run.returncode == 0, run.stderr
    assert printed(run) == {"status": "refused", "estimate_usd": None,
                            "reason": "outbound_disabled"}


def test_the_versioned_model_answers_the_examples():
    run = predict("--input", INTERNAL, guard=True)
    assert run.returncode == 0, run.stderr
    assert printed(run) == {"status": "estimated", "estimate_usd": 98.36,
                            "reason": None}
    run = predict("--input", REFUSED)
    assert run.returncode == 0, run.stderr
    assert printed(run) == {"status": "refused", "estimate_usd": None,
                            "reason": "outbound_disabled"}


def test_the_directions_come_from_the_artifact(tmp_path):
    rows = [(1 + i % 5 if i % 3 != 1 else 265, 1 + i % 4, i % 24, i % 7,
             20600, 1, 10.0 + i % 9,
             "inbound" if i % 3 == 1 else "internal") for i in range(300)]
    may = trips(*rows)
    selection = evaluation.freeze(candidates.ZONE_PAIR_MEAN, False,
                                  ("inbound",), may,
                                  candidates.baselines(may), {})
    model = candidates.fit(selection.candidate, may, False, True)
    path = tmp_path / "fare-v1.zip"
    artifacts.publish(path, model, selection, {
        "task": "M6.2", "runDate": "2026-12-18T09:00:00+00:00",
        "july": {"overall": {"servedTrips": 1, "rmse": 1.0, "mae": 1.0,
                             "r2": None}}})
    inbound = tmp_path / "inbound.json"
    inbound.write_text(json.dumps({**json.loads(INTERNAL.read_text()),
                                   "pickup_zone": 265}))
    run = predict("--input", inbound, "--model", path)
    assert run.returncode == 0, run.stderr
    assert printed(run)["status"] == "estimated"
    run = predict("--input", REFUSED, "--model", path)
    assert printed(run)["reason"] == "outbound_disabled"


def failed(run, status):
    """Check a run that ends with one message and nothing printed."""
    assert run.returncode == status
    assert run.stdout == ""
    assert "Traceback" not in run.stderr
    assert run.stderr.strip()


@pytest.mark.parametrize("damage", ["missing", "truncated", "version",
                                    "encrypted", "compression-method",
                                    "deflated"])
def test_a_missing_or_damaged_artifact_exits_with_1(saved, tmp_path,
                                                    damage):
    path = tmp_path / "fare-v1.zip"
    whole = saved[0].read_bytes()
    if damage == "truncated":
        path.write_bytes(whole[:len(whole) // 2])
    elif damage == "version":
        with zipfile.ZipFile(saved[0]) as source, \
                zipfile.ZipFile(path, "w") as target:
            manifest = json.loads(source.read(artifacts.MANIFEST))
            manifest["versions"]["numpy"] = "0.0.0"
            target.writestr(artifacts.MANIFEST, json.dumps(manifest))
            target.writestr(artifacts.MODEL, source.read(artifacts.MODEL))
    elif damage != "missing":
        method = (zipfile.ZIP_DEFLATED if damage == "deflated"
                  else zipfile.ZIP_STORED)
        with zipfile.ZipFile(saved[0]) as source, \
                zipfile.ZipFile(path, "w", method) as target:
            for name in source.namelist():
                target.writestr(name, source.read(name))
            # close() writes the central directory from these entries, so
            # every member is marked encrypted or given the unknown
            # method 99.
            for info in target.infolist():
                if damage == "encrypted":
                    info.flag_bits |= 0x01
                elif damage == "compression-method":
                    info.compress_type = 99
    run = predict("--input", INTERNAL, "--model", path)
    failed(run, 1)
    assert len(run.stderr.strip().splitlines()) == 1


def test_the_examples_need_only_the_tzdata_package(saved):
    system = predict("--input", INTERNAL, "--model", saved[0])
    run = predict("--input", INTERNAL, "--model", saved[0], zones="tzdata")
    assert run.returncode == 0, run.stderr
    assert printed(run)["status"] == "estimated"
    assert run.stdout == system.stdout
    run = predict("--input", REFUSED, "--model", saved[0], zones="tzdata")
    assert run.returncode == 0, run.stderr
    assert printed(run) == {"status": "refused", "estimate_usd": None,
                            "reason": "outbound_disabled"}


@pytest.mark.parametrize("example", [INTERNAL, REFUSED],
                         ids=["internal", "refused"])
def test_without_time_zone_data_a_dated_request_exits_with_1(saved,
                                                             example):
    run = predict("--input", example, "--model", saved[0], zones=None)
    failed(run, 1)
    assert len(run.stderr.strip().splitlines()) == 1


def test_without_time_zone_data_a_zone_refusal_still_answers(saved,
                                                             tmp_path):
    path = tmp_path / "request.json"
    path.write_text(json.dumps({**json.loads(INTERNAL.read_text()),
                                "pickup_zone": 264}))
    run = predict("--input", path, "--model", saved[0], zones=None)
    assert run.returncode == 0, run.stderr
    assert printed(run) == {"status": "refused", "estimate_usd": None,
                            "reason": "zone_264"}


@pytest.mark.parametrize("content", [
    "{", "", "[1, 2", "\xff", None, "[]", "161",
    '{"pickup_zone": 161, "destination_zone": 132, "total_amount": 9.5}',
], ids=["unclosed", "empty", "unclosed-list", "not-utf8", "missing-file",
        "list", "number", "extra-field"])
def test_an_input_that_is_not_a_request_exits_with_2(saved, tmp_path,
                                                     content):
    path = tmp_path / "request.json"
    if content == "\xff":
        path.write_bytes(b"\xff")
    elif content is not None:
        path.write_text(content)
    run = predict("--input", path, "--model", saved[0])
    failed(run, 2)
    assert len(run.stderr.strip().splitlines()) == 1


@pytest.mark.parametrize("model", ["present", "missing"])
@pytest.mark.parametrize("content", [
    "{", '{"pickup_zone": 161, "destination_zone": 132, '
    '"passenger_count": NaN}',
    '{"pickup_zone": 265, "pickup_zone": 161, "destination_zone": 132}',
    "[" * 100000 + "]" * 100000, "[]",
    '{"pickup_zone": 161, "destination_zone": 132, "total_amount": 9.5}',
    '{"pickup_zone": 161, "total\\namount": 9.5}',
], ids=["unreadable", "nan", "duplicate-key", "deep", "list",
        "extra-field", "field-with-a-line-break"])
def test_a_document_is_checked_before_the_model(saved, tmp_path, content,
                                                model):
    path = tmp_path / "request.json"
    path.write_text(content)
    archive = saved[0] if model == "present" else tmp_path / "missing.zip"
    run = predict("--input", path, "--model", archive)
    failed(run, 2)
    assert len(run.stderr.strip().splitlines()) == 1


@pytest.mark.parametrize("content", [
    "{}", INTERNAL.read_text()], ids=["empty-object", "internal"])
def test_a_request_without_its_model_exits_with_1(tmp_path, content):
    path = tmp_path / "request.json"
    path.write_text(content)
    run = predict("--input", path, "--model", tmp_path / "missing.zip")
    failed(run, 1)
    assert len(run.stderr.strip().splitlines()) == 1


@pytest.mark.parametrize("field, literal, reason", [
    ("pickup_zone", "1" + "0" * 4999, "unmatched_zone_key"),
    ("destination_zone", "-1" + "0" * 4999, "unmatched_zone_key"),
    ("pickup_datetime", "1" + "0" * 4999, "invalid_pickup_datetime"),
    ("passenger_count", "1" + "0" * 4999, "invalid_passenger_count"),
    ("passenger_count", "-1" + "0" * 4999, "invalid_passenger_count"),
], ids=["pickup-zone", "negative-destination-zone", "pickup-datetime",
        "count", "negative-count"])
def test_an_integer_of_5000_digits_is_refused(saved, tmp_path, field,
                                              literal, reason):
    fields = {**json.loads(INTERNAL.read_text()), field: "LITERAL"}
    path = tmp_path / "request.json"
    path.write_text(json.dumps(fields).replace('"LITERAL"', literal))
    run = predict("--input", path, "--model", saved[0])
    assert run.returncode == 0, run.stderr
    assert printed(run) == {"status": "refused", "estimate_usd": None,
                            "reason": reason}


# Runs predict.py after making every model fail with a ValueError.
BROKEN = """
import runpy
import sys

import candidates


def broken(*arguments):
    raise ValueError("the model failed")


candidates.ZonePairMean.predict = broken
candidates.GradientBoosting.predict = broken
sys.argv = ["predict.py", *sys.argv[1:]]
runpy.run_path("predict.py", run_name="__main__")
"""


def test_a_failing_model_is_never_called_an_invalid_request(saved):
    run = subprocess.run(
        [sys.executable, "-c", BROKEN, "--input", str(INTERNAL),
         "--model", str(saved[0])],
        cwd=PROJECT, capture_output=True, text=True, timeout=120)
    assert run.returncode == 1
    assert run.stdout == ""
    assert "not a request" not in run.stderr
    assert "the model failed" in run.stderr


@pytest.mark.parametrize("arguments", [
    [], ["--model", "models/fare-v1.zip"], ["--input"],
    ["--input", "examples/internal.json", "--unknown"]],
    ids=["nothing", "no-input", "input-without-path", "unknown-option"])
def test_an_invalid_command_line_exits_with_2(arguments):
    failed(predict(*arguments), 2)
