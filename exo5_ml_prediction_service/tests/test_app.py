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


def scored(directory, **scores):
    """Run a copy of the page whose manifest holds other July scores."""
    page = copy(directory, None)
    rewrite(ARCHIVE, directory / artifacts.ARCHIVE,
            lambda manifest: manifest["evaluation"].update(scores))
    return run(page)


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


def typed(page, text):
    """Type a passenger count and run the page again."""
    page.text_input(key="passenger_count").set_value(text)
    return page.run()


def sent(requests):
    """Return the passenger count of the last request."""
    return requests[-1][0]["passenger_count"]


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
    page.text_input(key="passenger_count").set_value("3")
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


@pytest.mark.parametrize("text", [
    "3.5", "2.0", "1e2", "", "null", "true", "two",
    pytest.param("9" * 5000, id="5000-digits"),
])
def test_a_typed_count_that_is_no_integer_is_sent_as_typed(requests, text):
    page = run()
    assert shown(page) == 98.36
    assert refused(typed(page, text)) == "invalid_passenger_count"
    assert type(sent(requests)) is str and sent(requests) == text
    assert json.loads(page.code[0].value) == requests[-1][0]


def test_a_negative_typed_count_is_sent_as_an_integer(requests):
    page = run()
    assert shown(page) == 98.36
    assert refused(typed(page, "-1")) == "invalid_passenger_count"
    assert type(sent(requests)) is int and sent(requests) == -1


@pytest.mark.parametrize("count", [
    0, 7, 2 ** 53 + 1, 2 ** 1024 - 2 ** 970 - 1,
], ids=["zero", "seven", "above-double-precision", "largest-finite"])
def test_a_typed_integer_is_sent_exactly(requests, count):
    page = typed(run(), str(count))
    assert shown(page) == 98.36
    assert type(sent(requests)) is int and sent(requests) == count
    # The exact digits prove that no double rounded the shown request.
    assert str(count) in page.code[0].value
    assert json.loads(page.code[0].value) == requests[-1][0]


def test_a_typed_integer_beyond_float64_is_refused(requests):
    count = 2 ** 1024 - 2 ** 970
    page = typed(run(), str(count))
    assert refused(page) == "invalid_passenger_count"
    assert type(sent(requests)) is int and sent(requests) == count


def test_an_invalid_typed_count_keeps_the_order_of_reasons():
    page = typed(run(), "3.5")
    page.selectbox(key="destination_zone").set_value(265)
    assert refused(page.run()) == "invalid_passenger_count"
    assert refused(typed(page, "2")) == "outbound_disabled"
    page.selectbox(key="destination_zone").set_value(132)
    page.date_input(key="pickup_date").set_value(date(2026, 3, 8))
    page.time_input(key="pickup_time").set_value(time(2, 30))
    assert refused(typed(page, "3.5")) == "invalid_pickup_datetime"
    page.selectbox(key="pickup_zone").set_value(264)
    assert refused(page.run()) == "zone_264"


def test_only_the_unknown_box_sends_none(requests):
    page = typed(run(), "0")
    assert type(sent(requests)) is int and sent(requests) == 0
    page.checkbox(key="unknown_count").check()
    page.run()
    assert sent(requests) is None
    page.checkbox(key="unknown_count").uncheck()
    page.run()
    assert type(sent(requests)) is int and sent(requests) == 0
    assert refused(typed(page, "3.5")) == "invalid_passenger_count"
    page.checkbox(key="unknown_count").check()
    assert shown(page.run()) == 98.36
    assert sent(requests) is None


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


def test_a_missing_archive_that_appears_later_loads(tmp_path):
    page = AppTest.from_file(str(copy(tmp_path, None)), default_timeout=60)
    assert failed(page.run()).startswith("The saved model cannot be loaded")
    shutil.copy(ARCHIVE, tmp_path / artifacts.ARCHIVE)
    assert shown(page.run()) == 98.36


def test_a_load_that_failed_on_unchanged_bytes_runs_again(tmp_path,
                                                          monkeypatch):
    load = artifacts.load
    loads = []

    def flaky(path):
        loads.append(path)
        if len(loads) == 1:
            raise ValueError("the first load fails")
        return load(path)

    monkeypatch.setattr(artifacts, "load", flaky)
    page = AppTest.from_file(str(copy(tmp_path)), default_timeout=60)
    assert failed(page.run()) == (
        "The saved model cannot be loaded: the first load fails")
    assert shown(page.run()) == 98.36
    assert shown(page.run()) == 98.36
    assert len(loads) == 2


def test_an_undefined_r2_is_shown_as_not_available(tmp_path, versioned):
    _, manifest = versioned
    scores = manifest["evaluation"]
    page = scored(tmp_path, r2=None)
    assert [metric.value for metric in page.metric] == [
        f"{scores['rmse']:.4f}", f"{scores['mae']:.4f}", "n/a",
        f"{scores['servedTrips']:,}"]
    assert page.caption[0].value == ("The July RMSE misses the target of an "
                                     "RMSE below 10 USD.")
    assert shown(page) == 98.36


def test_undefined_scores_leave_the_target_unassessed(tmp_path):
    page = scored(tmp_path, rmse=None, mae=None, r2=None, servedTrips=0)
    assert [metric.value for metric in page.metric] == [
        "n/a", "n/a", "n/a", "0"]
    assert page.caption[0].value == (
        "The July RMSE is undefined, so the target of an RMSE below 10 USD "
        "is not assessed.")
    assert shown(page) == 98.36


def test_an_rmse_at_the_target_misses_it(tmp_path):
    page = scored(tmp_path, rmse=10.0)
    assert page.metric[0].value == "10.0000"
    assert page.caption[0].value == ("The July RMSE misses the target of an "
                                     "RMSE below 10 USD.")
    assert shown(page) == 98.36


def test_a_negative_r2_is_shown(tmp_path):
    page = scored(tmp_path, r2=-0.25)
    assert page.metric[2].value == "-0.2500"
    assert shown(page) == 98.36


@pytest.mark.parametrize("change", [
    lambda manifest: manifest.update(evaluation={}),
    lambda manifest: manifest.update(evaluation=[]),
    lambda manifest: manifest["evaluation"].update(rmse="10.0389"),
    lambda manifest: manifest["evaluation"].update(rmse=True),
    lambda manifest: manifest["evaluation"].update(rmse=10 ** 400),
    lambda manifest: manifest["evaluation"].pop("r2"),
    lambda manifest: manifest["evaluation"].update(servedTrips=None),
    lambda manifest: manifest["evaluation"].update(servedTrips=True),
    lambda manifest: manifest["evaluation"].update(servedTrips=-1),
], ids=["empty-object", "list", "string-rmse", "boolean-rmse", "huge-rmse",
        "missing-r2", "null-trips", "boolean-trips", "negative-trips"])
def test_unusable_july_scores_show_an_error(tmp_path, change):
    page = copy(tmp_path, None)
    archive = tmp_path / artifacts.ARCHIVE
    rewrite(ARCHIVE, archive, change)
    assert failed(run(page)) == (
        f"The saved model cannot be loaded: {artifacts.MANIFEST} of "
        f"{archive} holds no usable July scores")


def test_unusable_july_scores_are_not_cached(tmp_path):
    page = AppTest.from_file(str(copy(tmp_path, None)), default_timeout=60)
    rewrite(ARCHIVE, tmp_path / artifacts.ARCHIVE,
            lambda manifest: manifest["evaluation"].update(rmse="10.0389"))
    assert failed(page.run()).startswith("The saved model cannot be loaded: ")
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
    assert not page.text_area and not page.number_input
    assert [widget.key for widget in page.text_input] == ["passenger_count"]
    assert [widget.key for widget in [
        *page.date_input, *page.time_input, *page.selectbox,
        *page.checkbox, *page.text_input]] == [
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
