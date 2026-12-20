"""Check the prediction page with the versioned model, offline."""

from datetime import date, time
import json
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import zipfile
from zoneinfo import ZoneInfoNotFoundError

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import artifacts
import candidates
import evaluation
import inference

PROJECT = Path(__file__).resolve().parents[1]
PAGE = PROJECT / "app.py"
ARCHIVE = PROJECT / artifacts.ARCHIVE
INTERNAL = PROJECT / "examples" / "internal.json"
ESTIMATE = inference.estimate
AMOUNT = re.compile(r"Estimated total amount: (-?[0-9]+\.[0-9]{2}) USD")
PICKUP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}")


@pytest.fixture(autouse=True)
def cache():
    """Start and end each test with an empty Streamlit cache."""
    st.cache_resource.clear()
    yield
    st.cache_resource.clear()


@pytest.fixture(scope="module")
def versioned():
    """Load the versioned model as predict.py does."""
    return artifacts.load(ARCHIVE)


@pytest.fixture
def requests(monkeypatch):
    """Record the request and directions of each call of estimate."""
    calls = []

    def spy(request, model, directions):
        calls.append((request, directions))
        return ESTIMATE(request, model, directions)

    monkeypatch.setattr(inference, "estimate", spy)
    return calls


@pytest.fixture
def offline(monkeypatch):
    """Make a connection, a fit, and an import of training modules fail."""
    def refuse(*arguments, **options):
        raise AssertionError("the page connected or fitted")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setitem(sys.modules, "train", None)
    monkeypatch.setitem(sys.modules, "evaluation", None)
    monkeypatch.setattr(candidates, "fit", refuse)
    monkeypatch.setattr(candidates.ZonePairMean, "fit", refuse)
    monkeypatch.setattr(candidates.GradientBoosting, "fit", refuse)


def run(path=PAGE):
    """Run a page once with its default request."""
    return AppTest.from_file(str(path), default_timeout=60).run()


def copy(directory, archive=ARCHIVE):
    """Copy the page beside a models directory, with an archive or none."""
    shutil.copy(PAGE, directory / "app.py")
    (directory / "models").mkdir()
    if archive is not None:
        shutil.copy(archive, directory / artifacts.ARCHIVE)
    return directory / "app.py"


def rewrite(source, target, change):
    """Write an archive with the model of another and a changed manifest."""
    with zipfile.ZipFile(source) as archive:
        model = archive.read(artifacts.MODEL)
        manifest = json.loads(archive.read(artifacts.MANIFEST))
    change(manifest)
    with zipfile.ZipFile(target, "w") as archive:
        archive.writestr(artifacts.MODEL, model)
        archive.writestr(artifacts.MANIFEST, json.dumps(manifest))


def better(manifest):
    """Change the July scores and enable the inbound direction."""
    manifest["evaluation"].update(rmse=9.5, mae=4.25, r2=0.8,
                                  servedTrips=1234)
    manifest["selection"]["directions"] = ["inbound"]
    manifest["selection"]["trainingCategories"] = ["internal", "inbound",
                                                   "outbound"]


def shown(page):
    """Return the amount that the page shows, None without an estimate."""
    assert not page.exception
    if not page.success:
        return None
    found = AMOUNT.fullmatch(page.success[0].value)
    assert found is not None
    return float(found.group(1))


def refused(page):
    """Return the refusal reason shown without an amount."""
    assert not page.exception
    assert not page.error
    assert shown(page) is None
    [warning] = page.warning
    found = re.fullmatch(r"Refused: `([a-z_0-9]+)`\. A refusal carries no "
                         r"amount\.", warning.value)
    assert found is not None
    return found.group(1)


def failed(page):
    """Return the only error, shown without an amount or a traceback."""
    assert not page.exception
    assert not page.success and not page.warning
    [error] = page.error
    return error.value


def test_the_internal_example_matches_predict_py(versioned, requests,
                                                 offline):
    model, manifest = versioned
    page = run()
    [(request, directions)] = requests
    assert request == json.loads(INTERNAL.read_text())
    assert directions == manifest["selection"]["directions"]
    expected = ESTIMATE(request, model, directions)["estimate_usd"]
    command = subprocess.run(
        [sys.executable, "predict.py", "--input", str(INTERNAL)],
        cwd=PROJECT, capture_output=True, text=True, timeout=120)
    assert command.returncode == 0, command.stderr
    assert json.loads(command.stdout)["estimate_usd"] == 98.36
    assert shown(page) == round(expected, 2) == 98.36
    assert not page.error and not page.warning


def test_the_request_has_the_fields_with_native_integers(requests):
    page = run()
    page.selectbox(key="pickup_zone").set_value(100)
    page.selectbox(key="destination_zone").set_value(200)
    page.number_input(key="passenger_count").set_value(3)
    page.date_input(key="pickup_date").set_value(date(2026, 12, 31))
    page.time_input(key="pickup_time").set_value(time(23, 59))
    page.run()
    assert len(requests) == 2
    for request, _ in requests:
        assert tuple(request) == inference.FIELDS
        assert PICKUP.fullmatch(request["pickup_datetime"])
        for field in inference.FIELDS[1:]:
            assert type(request[field]) is int
    assert requests[-1][0] == {"pickup_datetime": "2026-12-31T23:59:00",
                               "pickup_zone": 100, "destination_zone": 200,
                               "passenger_count": 3}
    assert shown(page) is not None


@pytest.mark.parametrize("origin, destination, reason", [
    (161, 265, "outbound_disabled"),
    (265, 132, "inbound_disabled"),
    (264, 132, "zone_264"),
    (161, 264, "zone_264"),
    (265, 265, "zone_265_both_ends"),
])
def test_a_zone_refusal_shows_its_reason(origin, destination, reason):
    page = run()
    page.selectbox(key="pickup_zone").set_value(origin)
    page.selectbox(key="destination_zone").set_value(destination)
    assert refused(page.run()) == reason


@pytest.mark.parametrize("day, clock", [
    (date(2026, 11, 1), time(1, 30)),
    (date(2026, 3, 8), time(2, 30)),
], ids=["repeated", "skipped"])
def test_a_clock_change_is_refused_by_inference(requests, day, clock):
    page = run()
    page.date_input(key="pickup_date").set_value(day)
    page.time_input(key="pickup_time").set_value(clock)
    assert refused(page.run()) == "invalid_pickup_datetime"
    assert requests[-1][0]["pickup_datetime"] == (
        f"{day.isoformat()}T{clock.isoformat()}")


def test_an_unknown_count_is_sent_as_none(versioned, requests):
    model, manifest = versioned
    page = run()
    page.checkbox(key="unknown_count").check()
    page.run()
    request, directions = requests[-1]
    assert request == {**json.loads(INTERNAL.read_text()),
                       "passenger_count": None}
    expected = ESTIMATE(request, model, directions)["estimate_usd"]
    assert shown(page) == round(expected, 2)


@pytest.mark.parametrize("damage", ["missing", "truncated", "version"])
def test_an_unusable_archive_shows_an_error(tmp_path, damage):
    page = copy(tmp_path, None if damage == "missing" else ARCHIVE)
    archive = tmp_path / artifacts.ARCHIVE
    if damage == "truncated":
        archive.write_bytes(ARCHIVE.read_bytes()[:1000])
    elif damage == "version":
        rewrite(ARCHIVE, archive, lambda manifest: manifest["versions"].update(
            numpy="0.0.0"))
    assert failed(run(page)).startswith("The saved model cannot be loaded: ")


def test_missing_time_zone_data_shows_an_error(monkeypatch):
    def missing(key):
        raise ZoneInfoNotFoundError(key)

    monkeypatch.setattr(inference, "ZoneInfo", missing)
    page = run()
    assert failed(page) == "No time zone data holds America/New_York."
    page.selectbox(key="pickup_zone").set_value(264)
    assert refused(page.run()) == "zone_264"


def test_a_failed_load_is_not_cached(tmp_path):
    page = AppTest.from_file(str(copy(tmp_path, None)), default_timeout=60)
    assert failed(page.run()).startswith("The saved model cannot be loaded")
    shutil.copy(ARCHIVE, tmp_path / artifacts.ARCHIVE)
    assert shown(page.run()) == 98.36


def test_changed_bytes_load_the_archive_again(tmp_path, monkeypatch):
    loads = []
    load = artifacts.load

    def counted(path):
        loads.append(path)
        return load(path)

    monkeypatch.setattr(artifacts, "load", counted)
    page = AppTest.from_file(str(copy(tmp_path)), default_timeout=60)
    page.run()
    page.run()
    assert len(loads) == 1
    rewrite(ARCHIVE, tmp_path / artifacts.ARCHIVE, better)
    page.run()
    assert loads == [tmp_path / artifacts.ARCHIVE] * 2
    assert [metric.value for metric in page.metric] == [
        "9.5000", "4.2500", "0.8000", "1,234"]
    assert page.caption[0].value == ("The July RMSE meets the target of an "
                                     "RMSE below 10 USD.")
    assert page.caption[1].value.endswith(" enables: inbound.")
    page.selectbox(key="pickup_zone").set_value(265)
    assert shown(page.run()) is not None
    page.selectbox(key="destination_zone").set_value(265)
    page.selectbox(key="pickup_zone").set_value(161)
    assert refused(page.run()) == "outbound_disabled"


def test_an_archive_changed_during_its_load_is_not_kept(tmp_path,
                                                        monkeypatch):
    archive = tmp_path / artifacts.ARCHIVE
    load = artifacts.load
    loads = []

    def replaced(path):
        loads.append(path)
        model = load(path)
        if len(loads) == 1:
            rewrite(ARCHIVE, archive, better)
        return model

    monkeypatch.setattr(artifacts, "load", replaced)
    page = AppTest.from_file(str(copy(tmp_path)), default_timeout=60)
    assert failed(page.run()) == (
        f"The saved model cannot be loaded: {archive} changed while it was "
        "loaded. Reload the page")
    page.run()
    assert len(loads) == 2
    assert page.metric[0].value == "9.5000"


def test_the_archive_is_found_beside_the_page(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert shown(run()) == 98.36


def test_the_page_has_no_upload_and_no_path():
    page = run()
    assert not page.file_uploader
    assert not page.text_input and not page.text_area
    assert [widget.key for widget in [
        *page.date_input, *page.time_input, *page.selectbox,
        *page.checkbox, *page.number_input]] == [
        "pickup_date", "pickup_time", "pickup_zone", "destination_zone",
        "unknown_count", "passenger_count"]


def test_the_model_facts_come_from_the_manifest(versioned):
    _, manifest = versioned
    selection, scores = manifest["selection"], manifest["evaluation"]
    page = run()
    assert page.markdown[0].value == (
        f"Candidate: `{selection['candidate']}`")
    assert [(metric.label, metric.value) for metric in page.metric] == [
        ("July RMSE, USD", f"{scores['rmse']:.4f}"),
        ("July MAE, USD", f"{scores['mae']:.4f}"),
        ("July R²", f"{scores['r2']:.4f}"),
        ("July served trips", f"{scores['servedTrips']:,}"),
    ]
    assert scores["rmse"] >= evaluation.TARGET_RMSE
    assert [caption.value for caption in page.caption[:3]] == [
        f"The July RMSE misses the target of an RMSE below "
        f"{evaluation.TARGET_RMSE:g} USD.",
        "Directions with zone 265 that the saved selection enables: none.",
        "The passenger count is checked, but the saved model does not read "
        "it, so a valid count changes no estimate.",
    ]
    assert selection["directions"] == []
    assert selection["passengerCount"] is False
