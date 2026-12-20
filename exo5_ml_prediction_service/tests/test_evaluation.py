"""Check the metrics, the thresholds, and the June decisions."""

from dataclasses import FrozenInstanceError
import inspect
import json

import numpy as np
import pytest

import candidates
import datasets
import evaluation
from conftest import trips

ZPM, GBM = candidates.ZONE_PAIR_MEAN, candidates.GRADIENT_BOOSTING


def test_scores_follow_the_formulas():
    found = evaluation.scores([1.0, 2.0, 3.0], [1.0, 2.0, 5.0])
    assert found["rmse"] == pytest.approx(np.sqrt(4.0 / 3.0))
    assert found["mae"] == pytest.approx(2.0 / 3.0)
    assert found["r2"] == pytest.approx(1.0 - 4.0 / 2.0)


@pytest.mark.parametrize("observed, predicted, rmse, r2", [
    ([], [], None, None),
    ([12.5], [10.5], 2.0, None),
    ([0.1, 0.1, 0.1], [0.0, 0.2, 0.1], pytest.approx(np.sqrt(0.02 / 3)),
     None),
])
def test_scores_without_a_defined_r2(observed, predicted, rmse, r2):
    found = evaluation.scores(observed, predicted)
    assert found["rmse"] == rmse
    assert found["r2"] is r2


def test_large_errors_of_one_large_error():
    # 999 errors of 1 USD, half above and half below, and one of 30 USD.
    observed = np.zeros(1000)
    predicted = np.where(np.arange(1000) % 2 == 0, 1.0, -1.0)
    predicted[400] = -30.0
    found = evaluation.large_errors(observed, predicted)
    assert found["absoluteError"] == pytest.approx({
        "p50": 1.0, "p90": 1.0, "p99": 1.0, "p999": 1.0 + 0.001 * 29.0,
        "max": 30.0})
    assert found["squaredErrorShare"] == pytest.approx({
        "largestTrip": 900.0 / 1899.0, "largest0001": 900.0 / 1899.0,
        "largest001": 909.0 / 1899.0})
    # numpy.float64 subclasses float, so only the exact type proves that no
    # NumPy scalar reaches the report.
    assert {type(value) for part in found.values()
            for value in part.values()} == {float}


def test_large_errors_without_trips_or_without_error():
    found = evaluation.large_errors([], [])
    assert found == {
        "absoluteError": dict.fromkeys(
            ["p50", "p90", "p99", "p999", "max"]),
        "squaredErrorShare": dict.fromkeys(
            ["largestTrip", "largest0001", "largest001"])}
    exact = evaluation.large_errors([12.5, 0.0], [12.5, 0.0])
    assert exact["absoluteError"] == {"p50": 0.0, "p90": 0.0, "p99": 0.0,
                                      "p999": 0.0, "max": 0.0}
    assert exact["squaredErrorShare"] == found["squaredErrorShare"]


def test_coverage():
    assert evaluation.coverage(0, 10) == 0.0
    assert evaluation.coverage(3, 4) == 0.75
    assert evaluation.coverage(0, 0) is None


@pytest.mark.parametrize("supplied, absent, withheld, expected", [
    (-1e-9, 0.25, 0.25, (True, True, True)),
    (0.0, 0.0, 0.0, (False, True, True)),
    (-0.5, 0.25 + 1e-9, -1.0, (True, False, True)),
    (-0.5, -1.0, 0.25 + 1e-9, (True, True, False)),
    (None, None, None, (False, False, False)),
])
def test_count_criteria_at_their_boundaries(supplied, absent, withheld,
                                            expected):
    found = evaluation.count_criteria({"supplied": supplied,
                                       "absent": absent,
                                       "withheld": withheld})
    assert (found["supplied"], found["absent"], found["withheld"]) == expected


@pytest.mark.parametrize("trips_, dates, expected", [
    (299, 20, False), (300, 20, True), (300, 19, False), (299, 19, False),
    (5000, 30, True),
])
def test_direction_minimums(trips_, dates, expected):
    assert evaluation.sufficient(trips_, dates) is expected


@pytest.mark.parametrize("rise, expected", [
    (0.25, True), (0.0, True), (-3.0, True), (0.25 + 1e-9, False),
    (None, False),
])
def test_existing_coverage_check(rise, expected):
    assert evaluation.coverage_kept(rise) is expected


@pytest.mark.parametrize("enough, kept, rmse, baseline, expected", [
    (True, True, 9.99, 12.0, True),
    (True, True, 10.0, 12.0, False),
    (True, True, 9.0, 9.0, False),
    (True, True, 9.0, 8.5, False),
    (True, False, 5.0, 12.0, False),
    (False, True, 5.0, 12.0, False),
    (True, True, None, 12.0, False),
    (True, True, 5.0, None, False),
])
def test_direction_opens_only_below_baseline_and_target(
        enough, kept, rmse, baseline, expected):
    assert evaluation.opens(enough, kept, rmse, baseline) is expected


def entry(candidate, rmse, served):
    """Return a Step 3 entry."""
    return {"candidate": candidate, "internalRmse": rmse,
            "servedTrips": served}


def test_rule_1_keeps_a_candidate_exactly_at_the_margin():
    found = evaluation.select([entry(ZPM, 8.25, 120), entry(GBM, 8.0, 100)])
    assert found["rule1"] == [ZPM, GBM]
    assert found["selected"] == ZPM


def test_rule_1_drops_a_candidate_beyond_the_margin():
    found = evaluation.select([entry(ZPM, 8.25 + 1e-9, 120),
                               entry(GBM, 8.0, 100)])
    assert found["rule1"] == [GBM]
    assert found["selected"] == GBM


def test_rule_3_takes_the_lower_rmse_on_equal_coverage():
    found = evaluation.select([entry(ZPM, 8.1, 100), entry(GBM, 8.0, 100)])
    assert found["rule2"] == [ZPM, GBM]
    assert found["rule3"] == [GBM]
    assert found["selected"] == GBM


@pytest.mark.parametrize("order", [(ZPM, GBM), (GBM, ZPM)])
def test_final_tie_follows_the_preference_order(order):
    found = evaluation.select([entry(name, 8.0, 100) for name in order])
    assert found["rule3"] == list(order)
    assert found["selected"] == ZPM


def test_select_needs_an_internal_rmse():
    with pytest.raises(ValueError, match="internal RMSE"):
        evaluation.select([entry(ZPM, None, 0)])


def month(size, seed, directions=0):
    """Return eligible trips of every group on 30 dates."""
    random = np.random.default_rng(seed)
    rows = []
    for i in range(size):
        origin, destination = (int(z) for z in random.integers(1, 6, 2))
        group = "internal"
        if i < directions:
            origin, group = 265, "inbound"
        elif i < 2 * directions:
            destination, group = 265, "outbound"
        count = None if i % 4 == 0 else int(random.integers(0, 4))
        total = (10.0 + 3.0 * abs(origin % 50 - destination % 50)
                 + (6.0 if count is None else count)
                 + random.normal(0.0, 1.0))
        rows.append((origin, destination, int(random.integers(0, 24)),
                     i % 7, 20600 + i % 30, count, total, group))
    rows += [(264, 1, 0, 0, 20600, 1, 40.0, "zone_264"),
             (265, 265, 0, 0, 20600, 1, 80.0, "zone_265_both_ends"),
             (-1, 1, 0, 0, 20600, 1, 9.0, "missing_zone_key")]
    return trips(*rows)


@pytest.mark.parametrize("candidate", candidates.PREFERENCE)
def test_step_1_compares_the_same_trips(candidate):
    may, june = month(1500, 1), month(800, 2)
    report, reference, keep = evaluation.step1(candidate, may, june)
    groups = report["groups"]
    internal = june.of("internal")
    unknown = int(np.isnan(internal.passengers).sum())
    assert groups["supplied"]["trips"] == len(internal) - unknown
    assert groups["absent"]["trips"] == unknown
    assert groups["withheld"]["trips"] == groups["supplied"]["trips"]
    assert (groups["withheld"]["rmseWithoutCount"]
            == groups["supplied"]["rmseWithoutCount"])
    # The totals depend on the count, so hiding it must change the scores.
    assert (groups["withheld"]["rmseWithCount"]
            != groups["supplied"]["rmseWithCount"])
    for row in groups.values():
        assert row["difference"] == (row["rmseWithCount"]
                                     - row["rmseWithoutCount"])
    assert keep == all(row["passed"] for row in groups.values())
    assert reference.passenger_count is keep
    assert report["trainingTrips"] == len(may.of("internal"))


@pytest.mark.parametrize("candidate", candidates.PREFERENCE)
@pytest.mark.parametrize("known, empty", [
    (True, {"absent"}), (False, {"supplied", "withheld"})],
    ids=["all-counts", "no-count"])
def test_step_1_fails_a_group_without_trips(candidate, known, empty):
    may, june = month(600, 1), month(200, 2)
    supplied = ~np.isnan(june.passengers)
    june = june.select(supplied if known else ~supplied)
    report, reference, keep = evaluation.step1(candidate, may, june)
    for name, row in report["groups"].items():
        assert (row["trips"] == 0) == (name in empty)
        if name in empty:
            assert row["rmseWithCount"] is None
            assert row["difference"] is None
            assert row["passed"] is False
    assert keep is False and reference.passenger_count is False


def test_step_2_without_enough_trips_fits_nothing(monkeypatch):
    may, june = month(400, 1, 20), month(400, 2, 20)
    counts = evaluation.direction_counts(june)
    assert counts["inbound"] == {"trips": 20, "dates": 20,
                                 "sufficientData": False}
    fitted = []
    monkeypatch.setattr(candidates, "fit",
                        lambda *arguments: fitted.append(arguments))
    reference = object()
    report, served, directions = evaluation.step2(
        ZPM, may, june, reference, False, candidates.baselines(may), counts)
    assert fitted == []
    assert served is reference and directions == ()
    assert {d["status"] for d in report["directions"].values()} == {
        "insufficient data"}


def test_step_2_scores_each_sufficient_direction():
    may, june = month(3000, 1, 400), month(3000, 2, 400)
    counts = evaluation.direction_counts(june)
    assert counts["outbound"]["sufficientData"]
    _, reference, keep = evaluation.step1(ZPM, may, june)
    baselines = candidates.baselines(may)
    report, served, directions = evaluation.step2(
        ZPM, may, june, reference, keep, baselines, counts)
    check = report["existingCoverage"]
    assert check["trips"] == len(june.of("internal"))
    assert check["rise"] == check["rmseExtended"] - check["rmseReference"]
    assert report["extended"]["trainingTrips"] == len(
        may.of(*datasets.CATEGORIES))
    for direction in datasets.DIRECTIONS:
        found = report["directions"][direction]
        assert found["enabled"] == evaluation.opens(
            True, check["passed"], found["rmseExtended"],
            found["rmseBaseline"])
        assert found["newlyCovered"] == (found["trips"] if found["enabled"]
                                         else 0)
    assert directions == tuple(report["enabled"])
    assert (served is reference) == (directions == ())


def test_categories_count_refusals_and_both_coverages():
    may, june = month(1500, 1, 100), month(900, 2, 100)
    model = candidates.fit(ZPM, may.of(*datasets.CATEGORIES), False, True)
    found = evaluation.categories(model, june, ("outbound",),
                                  candidates.baselines(may))
    inbound = found["categories"]["inbound"]
    assert inbound == {"supported": False, "eligibleTrips": 100,
                       "servedTrips": 0, "coverage": 0.0, "rmse": None,
                       "mae": None, "r2": None, "baseline": None}
    served = len(june.of("internal", "outbound"))
    assert found["overall"]["servedTrips"] == served
    assert found["servableTrips"] == len(june.of(*datasets.CATEGORIES))
    assert found["datasetTrips"] == len(june)
    assert found["servableCoverage"] == served / found["servableTrips"]
    assert found["datasetCoverage"] == served / len(june)
    assert found["refusals"] == {
        "missing_zone_key": 1, "unmatched_zone_key": 0, "zone_264": 1,
        "zone_265_both_ends": 1, "inbound_disabled": 100,
        "outbound_disabled": 0}
    part = june.of("internal", "outbound")
    pairs = np.concatenate([
        june.of("internal").total, june.of("outbound").total])
    estimates = np.concatenate([model.predict(june.of("internal")),
                                model.predict(june.of("outbound"))])
    assert found["overall"]["rmse"] == evaluation.scores(
        pairs, estimates)["rmse"]
    assert found["overall"]["errors"] == evaluation.large_errors(
        pairs, estimates)
    assert len(part) == served


@pytest.mark.parametrize("candidate", candidates.PREFERENCE)
def test_an_enabled_direction_without_trips_has_no_score(candidate):
    may, june = month(900, 1, 100), month(300, 2)
    model = candidates.fit(candidate, may.of(*datasets.CATEGORIES), False,
                           True)
    found = evaluation.categories(model, june, datasets.DIRECTIONS,
                                  candidates.baselines(may))
    for direction in datasets.DIRECTIONS:
        entry = found["categories"][direction]
        assert entry["eligibleTrips"] == 0 and entry["coverage"] is None
        assert entry["rmse"] is entry["mae"] is entry["r2"] is None
    internal = found["categories"]["internal"]
    assert internal["coverage"] == 1.0 and internal["rmse"] is not None
    assert found["overall"]["servedTrips"] == len(june.of("internal"))


def test_freeze_gives_an_immutable_plain_selection():
    may = month(300, 1, 50)
    baselines = candidates.baselines(may)
    receipts = {datasets.TRAINING: {"source": {"sha256": "a"},
                                    "contractVersion": 1}}
    selection = evaluation.freeze(GBM, True, ("inbound",), may, baselines,
                                  receipts)
    assert selection.training_trips == len(may.of(*datasets.CATEGORIES))
    assert selection.receipts == ((
        datasets.TRAINING,
        '{"contractVersion": 1, "source": {"sha256": "a"}}'),)
    with pytest.raises(FrozenInstanceError):
        selection.candidate = ZPM
    plain = json.loads(json.dumps(selection.as_dict(), allow_nan=False))
    assert plain["features"] == list(candidates.features(GBM, True, True))
    assert plain["trainingCategories"] == list(datasets.CATEGORIES)
    assert "receipts" not in plain
    internal_only = evaluation.freeze(ZPM, False, (), may, baselines,
                                      receipts)
    assert internal_only.training_categories == ("internal",)
    assert internal_only.training_trips == len(may.of("internal"))


def test_july_test_takes_only_the_frozen_selection():
    assert list(inspect.signature(evaluation.july_test).parameters) == [
        "selection", "filesystem", "bucket"]


def test_destination_value_refits_without_the_destination():
    may, june = month(1500, 1), month(600, 2)
    selection = evaluation.freeze(ZPM, False, (), may,
                                  candidates.baselines(may), {})
    model = candidates.fit(ZPM, may.of("internal"), False, True)
    found = evaluation.destination_value(selection, may, june, model)
    assert found["features"] == ["pickup_hour", "pickup_weekday",
                                 "pickup_zone"]
    assert found["trips"] == len(june.of("internal"))
    assert found["rmseDifference"] == (found["withoutDestination"]["rmse"]
                                       - found["withDestination"]["rmse"])
    assert found["rmseDifference"] > 0
