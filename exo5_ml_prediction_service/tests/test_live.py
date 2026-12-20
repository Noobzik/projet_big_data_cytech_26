"""Check the certified reads of the three cleaned months in RustFS.

These tests run only with ``-m live``. They need the RustFS service, the
three months published by M3.3, and the zone lookup of the reference
snapshot published by M2.3. A missing month, object, or service fails them.
The last test also checks the versioned model on every eligible July trip,
without any training.
"""

from collections import Counter
import csv
from dataclasses import fields
import hashlib
import io
from pathlib import Path

import numpy as np
import pytest

import artifacts
import cleaned_months
import datasets
import inference

pytestmark = pytest.mark.live

PICKUPS = {"2026-05": 4090823, "2026-06": 3837239, "2026-07": 3530063}
OUTSIDE = 68
ROWS = 11458193
LOOKUP = "nyc_reference/tlc/20260919T204934Z/taxi_zone_lookup.csv"
# The versioned model, found from this file and not from the working
# directory.
VERSIONED = Path(__file__).resolve().parents[1] / artifacts.ARCHIVE
# The July figures published in docs/model-evaluation.md, which rounds the
# lowest estimate to -2.12 USD.
JULY_ELIGIBLE = 3515364
JULY_SERVED = 3487800
JULY_REFUSALS = {"zone_264": 5947, "zone_265_both_ends": 1837,
                 "inbound_disabled": 477, "outbound_disabled": 19303}
JULY_REFUSED = 27564
LOWEST_ESTIMATE = -2.1249694901131213
# Loose enough for the rounding of another processor, and far below the
# change that one altered estimate makes.
RELATIVE = 1e-12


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


def requests(trips):
    """Yield the request of each trip, as a client would write it.

    Parameters
    ----------
    trips : datasets.Trips
        Eligible trips.

    Yields
    ------
    dict
        The local pickup date and hour, the zone keys, and the passenger
        count. A missing key or an unknown count is left out.
    """
    days = trips.date.astype("datetime64[D]").astype(str).tolist()
    # tolist gives Python integers, the only zone keys a request accepts.
    for day, hour, origin, destination, passengers in zip(
            days, trips.hour.tolist(), trips.pickup_zone.tolist(),
            trips.destination_zone.tolist(), trips.passengers.tolist()):
        request = {"pickup_datetime": f"{day}T{hour:02d}:00"}
        if origin >= 0:
            request["pickup_zone"] = origin
        if destination >= 0:
            request["destination_zone"] = destination
        if not np.isnan(passengers):
            request["passenger_count"] = int(passengers)
        yield request


def serve(trips, directions):
    """Apply the request rules of inference to the request of each trip.

    Parameters
    ----------
    trips : datasets.Trips
        Eligible trips.
    directions : sequence of str
        Directions that the saved selection enabled.

    Returns
    -------
    reasons : collections.Counter
        Refused trips by reason.
    served : numpy.ndarray of bool
        Whether each trip is served.
    inputs : inference.Inputs
        Prepared inputs of the served trips, in their order.
    """
    names = [field.name for field in fields(inference.Inputs)]
    found = {name: np.zeros(len(trips), dtype=getattr(trips, name).dtype)
             for name in names}
    reasons, served = Counter(), np.zeros(len(trips), dtype=bool)
    for index, request in enumerate(requests(trips)):
        reason, inputs = inference.prepare(request, directions)
        if reason is not None:
            reasons[reason] += 1
            continue
        served[index] = True
        for name in names:
            found[name][index] = getattr(inputs, name)[0]
    return reasons, served, inference.Inputs(
        **{name: values[served] for name, values in found.items()})


def check_july(trips, model, manifest):
    """Check the saved model against the July test of its manifest.

    Parameters
    ----------
    trips : datasets.Trips
        Eligible July trips, as the July test reads them.
    model : ZonePairMean or GradientBoosting
        Saved model.
    manifest : dict
        Its manifest.

    Raises
    ------
    AssertionError
        If a count differs from the published July figures, if the served
        trips are not exactly the internal trips with their own inputs, or
        if the estimates do not give the scores of the manifest and exactly
        one negative estimate, the lowest one known.
    """
    assert len(trips) == JULY_ELIGIBLE
    reasons, served, inputs = serve(trips,
                                    manifest["selection"]["directions"])
    assert dict(reasons) == JULY_REFUSALS
    assert sum(reasons.values()) == JULY_REFUSED
    internal = trips.group == datasets.GROUPS.index("internal")
    assert np.array_equal(served, internal)
    assert served.sum() == JULY_SERVED
    for field in fields(inference.Inputs):
        assert np.array_equal(getattr(inputs, field.name),
                              getattr(trips, field.name)[served],
                              equal_nan=True), field.name
    estimates = model.predict(inputs)
    error = trips.total[served] - estimates
    deviation = trips.total[served] - trips.total[served].mean()
    expected = manifest["evaluation"]
    assert expected["servedTrips"] == JULY_SERVED == len(estimates)
    assert np.sqrt(np.mean(error * error)) == pytest.approx(
        expected["rmse"], rel=RELATIVE)
    assert np.mean(np.abs(error)) == pytest.approx(expected["mae"],
                                                   rel=RELATIVE)
    assert 1.0 - np.sum(error * error) / np.sum(
        deviation * deviation) == pytest.approx(expected["r2"],
                                                rel=RELATIVE)
    assert (estimates < 0).sum() == 1
    assert estimates.min() == pytest.approx(LOWEST_ESTIMATE, rel=RELATIVE)


def test_the_versioned_model_reproduces_the_july_test(lake):
    # The July pickups of the three partitions, in the order of the July
    # test. No model is fitted.
    _, _, trips = datasets.read(datasets.MONTHS, (datasets.TEST,), *lake)
    check_july(trips[datasets.TEST], *artifacts.load(VERSIONED))
