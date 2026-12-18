"""Check the request rules, the refusal reasons, and the model inputs."""

from dataclasses import fields
from datetime import datetime, timedelta
import itertools
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest

import candidates
import datasets
import inference
import strict_json
from conftest import table, trips

ABSENT = object()
VALID = {"pickup_datetime": "2026-07-14T18:30:00", "pickup_zone": 161,
         "destination_zone": 132, "passenger_count": 2}
# An integer literal of 5,000 digits, beyond the 4,300 digits that Python
# converts by default.
HUGE = "1" + "0" * 4999
DEEP = "[" * 100000 + "]" * 100000
PROJECT = Path(__file__).resolve().parents[1]
# Prepares each JSON request of the command line with no directions and
# prints, for each, the reason with the hour and weekday of a served
# request, or the name of the error raised. The system time zone database
# is hidden, and the first argument can also block the tzdata package.
ZONES = """
import json
import sys
import zoneinfo

assert zoneinfo.TZPATH == ()
if sys.argv[1] == "blocked":
    sys.modules["tzdata"] = None
import inference

results = []
for text in sys.argv[2:]:
    try:
        reason, inputs = inference.prepare(json.loads(text), ())
    except Exception as error:
        results.append(type(error).__name__)
    else:
        results.append([reason] if inputs is None else
                       [reason, int(inputs.hour[0]),
                        int(inputs.weekday[0])])
print(json.dumps(results))
"""


def request(**changes):
    """Return the valid request with changed fields, ``ABSENT`` removed."""
    found = {**VALID, **changes}
    return {name: value for name, value in found.items()
            if value is not ABSENT}


@pytest.fixture(scope="module")
def model():
    """Fit the zone-pair mean with the count on the three categories."""
    rows = []
    for i in range(900):
        origin, destination, group = 1 + i % 263, 1 + 7 * i % 263, "internal"
        if i % 3 == 1:
            origin, group = 265, "inbound"
        elif i % 3 == 2:
            destination, group = 265, "outbound"
        rows.append((origin, destination, i % 24, i % 7, 20600,
                     None if i % 4 == 0 else i % 3, 10.0 + i % 17, group))
    return candidates.fit(candidates.ZONE_PAIR_MEAN, trips(*rows), True,
                          True)


def served(found, model, directions=()):
    """Return the inputs of a served request and check its estimate."""
    reason, inputs = inference.prepare(found, directions)
    assert reason is None
    result = inference.estimate(found, model, directions)
    assert result == {"status": "estimated",
                      "estimate_usd": float(model.predict(inputs)[0]),
                      "reason": None}
    assert type(result["estimate_usd"]) is float
    return inputs


def refused(found, model, directions=()):
    """Return the refusal reason of a request and check its result."""
    result = inference.estimate(found, model, directions)
    assert result["status"] == "refused"
    assert result["estimate_usd"] is None
    assert inference.prepare(found, directions) == (result["reason"], None)
    return result["reason"]


def test_a_valid_request_is_estimated(model):
    inputs = served(VALID, model)
    # 14 July 2026 is a Tuesday.
    assert inputs.pickup_zone.tolist() == [161]
    assert inputs.destination_zone.tolist() == [132]
    assert inputs.hour.tolist() == [18] and inputs.weekday.tolist() == [1]
    assert inputs.passengers.tolist() == [2.0]
    assert len(inputs) == 1
    assert inputs.hour.dtype == np.int64
    assert inputs.passengers.dtype == np.float64


@pytest.mark.parametrize("pickup, destination", [
    (1, 263), (263, 1), (1, 1), (263, 263)])
def test_the_ends_of_the_geographic_zones_are_estimated(model, pickup,
                                                        destination):
    inputs = served(request(pickup_zone=pickup,
                            destination_zone=destination), model)
    assert inputs.pickup_zone.tolist() == [pickup]
    assert inputs.destination_zone.tolist() == [destination]


@pytest.mark.parametrize("changes", [
    {"pickup_zone": ABSENT}, {"destination_zone": ABSENT},
    {"pickup_zone": None}, {"destination_zone": None},
    {"pickup_zone": None, "destination_zone": 999},
    {"pickup_zone": ABSENT, "destination_zone": 264},
])
def test_a_missing_zone_key(model, changes):
    assert refused(request(**changes), model) == "missing_zone_key"


@pytest.mark.parametrize("value", [
    0, 266, -1, 999, True, False, 161.0, 1.5, "161", "", [161],
    {"id": 161}, 2 ** 70])
@pytest.mark.parametrize("field", ["pickup_zone", "destination_zone"])
def test_an_unmatched_zone_key_is_never_converted(model, field, value):
    assert refused(request(**{field: value}), model) == "unmatched_zone_key"


@pytest.mark.parametrize("pickup, destination, reason", [
    (264, 132, "zone_264"), (161, 264, "zone_264"), (264, 264, "zone_264"),
    (265, 264, "zone_264"), (264, 265, "zone_264"),
    (265, 265, "zone_265_both_ends"),
    (264, "1", "unmatched_zone_key"), (266, 265, "unmatched_zone_key"),
])
def test_zones_264_and_265_in_their_order(model, pickup, destination,
                                          reason):
    found = request(pickup_zone=pickup, destination_zone=destination)
    assert refused(found, model) == reason


@pytest.mark.parametrize("value", [
    ABSENT, None, 20260714, 1.5, ["2026-07-14T18:30:00"],
    "", "2026-07-14", "2026-07-14T18", "2026-07-14 18:30:00",
    "20260714T183000", "2026-W29-2T18:30", "2026-07-14T18:30:00Z",
    "2026-07-14T18:30:00+00:00", "2026-07-14T18:30:00-04:00",
    "2026-07-14T18:30:00.5", "2026-07-14T18:30:00.1234567",
    " 2026-07-14T18:30:00", "2026-07-14T18:30:00\n", "2026-7-14T18:30",
    "2026-07-14T1٨:30", "2026-02-30T10:00", "2026-13-01T10:00",
    "2026-07-14T24:00", "2026-07-14T18:60", "2026-07-14T18:30:60",
    "0000-07-14T18:30",
    "2026-03-08T02:00", "2026-03-08T02:30:00", "2026-03-08T02:59:59.999999",
    "2026-11-01T01:00", "2026-11-01T01:30:00", "2026-11-01T01:59:59.999999",
])
def test_an_invalid_pickup_datetime(model, value):
    found = request(pickup_datetime=value)
    assert refused(found, model) == "invalid_pickup_datetime"


@pytest.mark.parametrize("value, hour, weekday", [
    ("2026-03-08T01:59:59.999999", 1, 6), ("2026-03-08T03:00", 3, 6),
    ("2026-11-01T00:59:59", 0, 6), ("2026-11-01T02:00:00", 2, 6),
    ("2026-07-14T18:30", 18, 1), ("2026-07-14T00:00:00.000001", 0, 1),
    ("2019-01-06T23:59:59", 23, 6), ("2031-12-29T12:00", 12, 0),
])
def test_a_valid_pickup_datetime_gives_its_hour_and_weekday(model, value,
                                                            hour, weekday):
    inputs = served(request(pickup_datetime=value), model)
    assert (inputs.hour.tolist(), inputs.weekday.tolist()) == ([hour],
                                                               [weekday])


def without_system_zones(tzdata, *requests):
    """Prepare requests in a process that has no system time zone data."""
    run = subprocess.run(
        [sys.executable, "-c", ZONES, tzdata, *map(json.dumps, requests)],
        cwd=PROJECT, env={**os.environ, "PYTHONTZPATH": ""},
        capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)


def test_the_clock_changes_need_only_the_tzdata_package():
    values = ["2026-03-08T01:59:59.999999", "2026-03-08T02:00",
              "2026-03-08T02:59:59.999999", "2026-03-08T03:00",
              "2026-11-01T00:59:59", "2026-11-01T01:00",
              "2026-11-01T01:59:59.999999", "2026-11-01T02:00:00",
              "2026-07-14T18:30:00"]
    found = without_system_zones(
        "allowed", *(request(pickup_datetime=value) for value in values))
    invalid = ["invalid_pickup_datetime"]
    assert found == [[None, 1, 6], invalid, invalid, [None, 3, 6],
                     [None, 0, 6], invalid, invalid, [None, 2, 6],
                     [None, 18, 1]]


def test_without_time_zone_data_a_valid_pickup_is_never_refused():
    found = without_system_zones(
        "blocked", request(pickup_zone=264),
        request(pickup_datetime="2026-07-14"),
        request(pickup_datetime="2026-02-30T10:00"), VALID,
        request(destination_zone=265))
    # The time zone is read only for a pickup that passed every other
    # check, and its absence is an error, never a refusal.
    assert found == [["zone_264"], ["invalid_pickup_datetime"],
                     ["invalid_pickup_datetime"], "ZoneInfoNotFoundError",
                     "ZoneInfoNotFoundError"]


@pytest.mark.parametrize("value, passengers", [
    (ABSENT, np.nan), (None, np.nan), (0, 0.0), (1, 1.0),
    (10 ** 6, 1e6), (10 ** 12, 1e12)])
def test_a_passenger_count_that_is_estimated(model, value, passengers):
    inputs = served(request(passenger_count=value), model)
    assert np.array_equal(inputs.passengers, [passengers], equal_nan=True)


@pytest.mark.parametrize("value", [
    -1, True, False, 2.0, 0.0, 2.5, "2", "", [2], {"n": 2}, float("nan"),
    10 ** 400])
def test_an_invalid_passenger_count(model, value):
    found = request(passenger_count=value)
    assert refused(found, model) == "invalid_passenger_count"


def test_the_largest_count_is_the_last_that_rounds_to_a_finite_float():
    # 2**1024 - 2**970 lies halfway between the largest float64,
    # 2**1024 - 2**971, and 2**1024, so it rounds to 2**1024, which
    # overflows. Its predecessor rounds down to the largest float64.
    reason, inputs = inference.prepare(
        request(passenger_count=2 ** 1024 - 2 ** 970 - 1), ())
    assert reason is None
    assert inputs.passengers.tolist() == [1.7976931348623157e308]
    assert inference.prepare(
        request(passenger_count=2 ** 1024 - 2 ** 970), ()) == (
            "invalid_passenger_count", None)


def test_an_invalid_count_is_refused_without_the_count_in_the_model():
    rows = [(1, 2, 9, 2, 20600, None, 12.0, "internal")] * 10
    without = candidates.fit(candidates.ZONE_PAIR_MEAN, trips(*rows), False,
                             True)
    assert refused(request(passenger_count="2"), without) == (
        "invalid_passenger_count")


@pytest.mark.parametrize("changes, reason", [
    ({"pickup_zone": 264, "pickup_datetime": "2026-07-14"}, "zone_264"),
    ({"destination_zone": "x", "passenger_count": -1},
     "unmatched_zone_key"),
    ({"pickup_datetime": "2026-03-08T02:30:00", "passenger_count": True},
     "invalid_pickup_datetime"),
    ({"pickup_zone": 265, "pickup_datetime": None},
     "invalid_pickup_datetime"),
    ({"destination_zone": 265, "passenger_count": 2.0},
     "invalid_passenger_count"),
    ({"pickup_zone": 265, "passenger_count": "1"},
     "invalid_passenger_count"),
])
def test_the_first_reason_that_applies(model, changes, reason):
    assert refused(request(**changes), model) == reason


@pytest.mark.parametrize("directions", [
    (), ("inbound",), ["outbound"], ["inbound", "outbound"]])
def test_each_direction_follows_the_saved_directions(model, directions):
    served(VALID, model, directions)
    for direction, changes in (("inbound", {"pickup_zone": 265}),
                               ("outbound", {"destination_zone": 265})):
        found = request(**changes)
        if direction in directions:
            served(found, model, directions)
        else:
            assert refused(found, model, directions) == (
                f"{direction}_disabled")


@pytest.mark.parametrize("document", [
    None, 161, "request", [VALID], [],
    {**VALID, "total_amount": 12.5}, {**VALID, "fare_amount": 0},
    {"total_amount": 12.5}, {**VALID, "Pickup_zone": 161},
])
def test_a_document_that_is_not_a_request(model, document):
    with pytest.raises(ValueError, match="request"):
        inference.estimate(document, model, datasets.DIRECTIONS)
    with pytest.raises(ValueError, match="request"):
        inference.check_request(document)


@pytest.mark.parametrize("document", [
    {}, VALID, {"pickup_zone": None}, {"passenger_count": [1, {"x": 2}]}])
def test_a_document_with_only_request_fields_passes_the_check(document):
    assert inference.check_request(document) is None


@pytest.mark.parametrize("decode", [inference.decode, strict_json.loads],
                         ids=["request", "default"])
@pytest.mark.parametrize("text", [
    "", "{", '{"pickup_zone": 161,}', "{'pickup_zone': 161}",
    '{"passenger_count": NaN}', '{"pickup_zone": Infinity}',
    '{"pickup_zone": -Infinity}', "NaN", '[1, [2, [NaN]]]',
    '{"pickup_zone": 265, "pickup_zone": 161}',
    '{"pickup_zone": {"a": 1, "a": 1}}', '[{"a": 1, "b": 2, "a": 3}]',
    DEEP, '{"pickup_zone": ' + DEEP + "}",
    '{"a": ' * 100000 + "1" + "}" * 100000,
], ids=["empty", "unclosed", "trailing-comma", "single-quotes", "nan",
        "infinity", "minus-infinity", "bare-nan", "nested-nan",
        "duplicate", "nested-duplicate", "duplicate-in-list", "deep-list",
        "deep-in-object", "deep-object"])
def test_a_text_that_is_not_strict_json(decode, text):
    with pytest.raises(ValueError):
        decode(text)


@pytest.mark.parametrize("decode", [inference.decode, strict_json.loads],
                         ids=["request", "default"])
def test_strict_json_keeps_every_json_value(decode):
    text = ('{"a": [1, -0, 2.5, 1e400, true, false, null, "NaN"], '
            '"b": {"a": {}}, "c": []}')
    assert decode(text) == {
        "a": [1, 0, 2.5, float("inf"), True, False, None, "NaN"],
        "b": {"a": {}}, "c": []}
    # The limit of Python is 4,300 digits, so this literal stays exact.
    assert decode("1" + "0" * 4299) == 10 ** 4299


def test_the_default_decoder_keeps_the_integer_limit_of_python():
    with pytest.raises(ValueError):
        strict_json.loads(HUGE)


@pytest.mark.parametrize("field, literal, reason", [
    ("pickup_zone", HUGE, "unmatched_zone_key"),
    ("destination_zone", "-" + HUGE, "unmatched_zone_key"),
    ("pickup_datetime", HUGE, "invalid_pickup_datetime"),
    ("passenger_count", HUGE, "invalid_passenger_count"),
    ("passenger_count", "-" + HUGE, "invalid_passenger_count"),
])
def test_an_integer_too_long_to_convert_is_refused(field, literal, reason):
    text = json.dumps(request(**{field: "LITERAL"}))
    found = inference.decode(text.replace('"LITERAL"', literal))
    assert inference.prepare(found, datasets.DIRECTIONS) == (reason, None)


def test_inputs_hold_no_outcome():
    assert [field.name for field in fields(inference.Inputs)] == [
        "pickup_zone", "destination_zone", "hour", "weekday", "passengers"]


@pytest.mark.parametrize("candidate", candidates.PREFERENCE)
def test_an_estimate_reads_only_the_five_inputs(candidate):
    rows = [(1 + i % 5, 1 + i // 5 % 5, i % 24, i % 7, 20600 + i % 30,
             None if i % 4 == 0 else i % 3, 10.0 + i % 11, "internal")
            for i in range(800)]
    fitted = candidates.fit(candidate, trips(*rows), True, True)
    found = request(pickup_zone=2, destination_zone=4)
    first = inference.estimate(found, fitted, ())
    # Another Tuesday at 18:00, another minute, and another month.
    later = request(pickup_zone=2, destination_zone=4,
                    pickup_datetime="2027-03-16T18:05:59.000001")
    assert inference.estimate(later, fitted, ()) == first
    assert first["status"] == "estimated"


def test_requests_take_the_inputs_and_groups_of_the_trips():
    zones = [1, 2, 263, 264, 265, None, 300]
    pairs = list(itertools.product(zones, zones)) * 3
    counts = [None, 0, 1, 6]
    start = datetime(2026, 6, 1)
    rows = []
    for i, (origin, destination) in enumerate(pairs):
        flags = [f"unrecognized_zone:{field}" for field, zone
                 in (("PULocationID", origin), ("DOLocationID", destination))
                 if zone == 300]
        rows.append((start + timedelta(minutes=97 * i), origin, destination,
                     counts[i % 4], "10.00", flags))
    _, split = datasets.split(table(*rows), "2026-06", ("2026-06",))
    june = split["2026-06"]
    assert len(june) == len(rows)
    groups = set()
    for i, (when, origin, destination, count, _, _) in enumerate(rows):
        found = {"pickup_datetime": when.isoformat(), "pickup_zone": origin,
                 "destination_zone": destination, "passenger_count": count}
        reason, inputs = inference.prepare(found, datasets.DIRECTIONS)
        group = datasets.GROUPS[june.group[i]]
        groups.add(group)
        if group in datasets.CATEGORIES:
            assert reason is None
            for name in ("pickup_zone", "destination_zone", "hour",
                         "weekday", "passengers"):
                assert np.array_equal(getattr(inputs, name),
                                      getattr(june, name)[i:i + 1],
                                      equal_nan=True)
        else:
            assert (reason, inputs) == (group, None)
    assert groups == set(datasets.GROUPS)
    assert len(set(zip(june.weekday, june.hour))) > 100
