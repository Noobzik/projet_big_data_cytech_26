"""Score the candidates, apply the June decisions, and test in July.

The functions follow the evaluation protocol of the prediction
specification. RMSE is the only selection metric, and MAE and R² describe
the predictions. Each candidate runs Steps 1 and 2 on its own, and Step 3
selects one model. The decisions compare unrounded scores. The selection is
then frozen with the receipts of May and June, and ``july_test`` receives
that selection and nothing else from June. It requires the same receipts
and opens the July partition only after it has refitted the frozen model on
the same May trips. It returns that model beside the July report, so the
saved model is the one that July scored.
"""

from dataclasses import dataclass
import json
import math

import numpy as np

import candidates
import datasets

MARGIN = 0.25
TARGET_RMSE = 10.0
MINIMUM_TRIPS = 300
MINIMUM_DATES = 20


@dataclass(frozen=True)
class Selection:
    """Frozen choices of the June protocol.

    Attributes
    ----------
    candidate : str
        Selected name of ``candidates.PREFERENCE``.
    passenger_count : bool
        Whether the model keeps the optional passenger count.
    directions : tuple of str
        Directions of ``datasets.DIRECTIONS`` that June enabled.
    training_trips : int
        Eligible May trips of the training categories.
    baselines : tuple of (str, float or None)
        Constant May baseline of each category.
    receipts : tuple of (str, str)
        Publication receipt of each partition read before the freeze, as
        JSON with sorted keys. The report does not show them.
    """

    candidate: str
    passenger_count: bool
    directions: tuple
    training_trips: int
    baselines: tuple
    receipts: tuple

    @property
    def training_categories(self):
        """Return the categories of the training trips.

        Returns
        -------
        tuple of str
            Every category when a direction is enabled, internal otherwise.
        """
        return datasets.CATEGORIES if self.directions else ("internal",)

    def as_dict(self):
        """Describe the selection with plain values.

        Returns
        -------
        dict
            The selection, its training cohort, its features, and its
            settings.
        """
        return {
            "candidate": self.candidate,
            "passengerCount": self.passenger_count,
            "directions": list(self.directions),
            "trainingMonth": datasets.TRAINING,
            "trainingCategories": list(self.training_categories),
            "trainingTrips": self.training_trips,
            "features": list(candidates.features(
                self.candidate, self.passenger_count, True)),
            "settings": candidates.SETTINGS[self.candidate],
            "baselines": dict(self.baselines),
        }


def scores(observed, predicted):
    """Compute RMSE, MAE, and R² over the same scored trips.

    Parameters
    ----------
    observed, predicted : array_like of float
        Observed and predicted amounts of the same trips.

    Returns
    -------
    dict of str to float or None
        ``rmse`` and ``mae`` in US dollars, None without trips, and
        ``r2``, None with fewer than two trips or equal observed totals.
    """
    observed = np.asarray(observed, dtype=np.float64)
    predicted = np.asarray(predicted, dtype=np.float64)
    if len(observed) == 0:
        return {"rmse": None, "mae": None, "r2": None}
    error = observed - predicted
    squared = float(np.sum(error * error))
    found = {"rmse": float(np.sqrt(np.mean(error * error))),
             "mae": float(np.mean(np.abs(error))), "r2": None}
    if len(observed) >= 2 and not np.all(observed == observed[0]):
        deviation = observed - np.mean(observed)
        found["r2"] = 1.0 - squared / float(np.sum(deviation * deviation))
    return found


def large_errors(observed, predicted):
    """Describe the larger errors of the same scored trips.

    The figures are descriptive. They change no threshold, enable no
    direction, and break no tie.

    Parameters
    ----------
    observed, predicted : array_like of float
        Observed and predicted amounts of the same trips.

    Returns
    -------
    dict
        ``absoluteError`` holds the quantiles ``p50``, ``p90``, ``p99``,
        and ``p999`` of the absolute errors, with linear interpolation, and
        their ``max``, in US dollars. ``squaredErrorShare`` holds the share
        of the sum of squared errors carried by the largest squared error
        (``largestTrip``), by the ``ceil(0.001 * n)`` largest
        (``largest0001``), and by the ``ceil(0.01 * n)`` largest
        (``largest001``) of the n trips. Every value is None without
        trips, and every share is None when the sum is zero.
    """
    error = np.abs(np.asarray(observed, dtype=np.float64)
                   - np.asarray(predicted, dtype=np.float64))
    levels = {"p50": 0.5, "p90": 0.9, "p99": 0.99, "p999": 0.999}
    found = {"absoluteError": dict.fromkeys([*levels, "max"]),
             "squaredErrorShare": dict.fromkeys(
                 ["largestTrip", "largest0001", "largest001"])}
    if len(error) == 0:
        return found
    quantiles = np.quantile(error, list(levels.values()))
    found["absoluteError"] = {name: float(value)
                              for name, value in zip(levels, quantiles)}
    found["absoluteError"]["max"] = float(np.max(error))
    # Running sums of the squared errors, largest first, so that entry k - 1
    # is the sum of the k largest and the last entry is the whole sum.
    largest = np.cumsum(np.sort(error * error)[::-1])
    if largest[-1] > 0:
        # n / 1000 is exact for a multiple of 1000, unlike 0.001 * n.
        count = {"largestTrip": 1, "largest0001": math.ceil(len(error) / 1000),
                 "largest001": math.ceil(len(error) / 100)}
        found["squaredErrorShare"] = {
            name: float(largest[k - 1] / largest[-1])
            for name, k in count.items()}
    return found


def coverage(served, eligible):
    """Divide served trips by eligible trips.

    Parameters
    ----------
    served, eligible : int
        Trip counts.

    Returns
    -------
    float or None
        The share of served trips, None without eligible trips.
    """
    return served / eligible if eligible else None


def count_criteria(differences):
    """Apply the three criteria of Step 1.

    Parameters
    ----------
    differences : dict of str to float or None
        RMSE with the count minus RMSE without it, for the groups
        ``supplied``, ``absent``, and ``withheld``. None means that
        the group has no trip.

    Returns
    -------
    dict of str to bool
        Whether each criterion passes. A supplied count must lower the RMSE
        strictly. An absent or withheld count may raise it by at most
        ``MARGIN``. A group without trips fails.
    """
    def kept(name, limit, strict):
        value = differences[name]
        if value is None:
            return False
        return value < limit if strict else value <= limit

    return {"supplied": kept("supplied", 0.0, True),
            "absent": kept("absent", MARGIN, False),
            "withheld": kept("withheld", MARGIN, False)}


def sufficient(trips, dates):
    """Check the June minimums of a direction.

    Parameters
    ----------
    trips : int
        Eligible June trips of the direction.
    dates : int
        Distinct local pickup dates of those trips.

    Returns
    -------
    bool
        Whether both ``MINIMUM_TRIPS`` and ``MINIMUM_DATES`` are reached.
    """
    return trips >= MINIMUM_TRIPS and dates >= MINIMUM_DATES


def coverage_kept(rise):
    """Apply the existing-coverage check of Step 2.

    Parameters
    ----------
    rise : float or None
        Internal RMSE of the extended model minus that of the reference.

    Returns
    -------
    bool
        Whether the rise is at most ``MARGIN``.
    """
    return rise is not None and rise <= MARGIN


def opens(enough, coverage_passed, rmse, baseline):
    """Decide whether Step 2 enables a direction.

    Parameters
    ----------
    enough : bool
        Whether the direction reaches the June minimums.
    coverage_passed : bool
        Whether the existing-coverage check passes.
    rmse, baseline : float or None
        June RMSE of the extended model and of the constant baseline on the
        trips of the direction.

    Returns
    -------
    bool
        Whether the direction is enabled. Its RMSE must be strictly below
        the baseline and strictly below ``TARGET_RMSE``.
    """
    return bool(enough and coverage_passed and rmse is not None
                and baseline is not None and rmse < baseline
                and rmse < TARGET_RMSE)


def select(entries):
    """Apply the three rules of Step 3.

    Parameters
    ----------
    entries : list of dict
        One entry per candidate with ``candidate``, ``internalRmse``
        on the same June internal trips, and ``servedTrips``.

    Returns
    -------
    dict
        The candidates kept by each rule and the selected candidate.

    Raises
    ------
    ValueError
        If a candidate has no internal RMSE.
    """
    if any(e["internalRmse"] is None for e in entries):
        raise ValueError("every candidate needs an internal RMSE")
    best = min(e["internalRmse"] for e in entries)
    first = [e for e in entries if e["internalRmse"] <= best + MARGIN]
    most = max(e["servedTrips"] for e in first)
    second = [e for e in first if e["servedTrips"] == most]
    lowest = min(e["internalRmse"] for e in second)
    third = [e for e in second if e["internalRmse"] == lowest]
    chosen = min(third,
                 key=lambda e: candidates.PREFERENCE.index(e["candidate"]))
    return {"minimumInternalRmse": best,
            "rule1": [e["candidate"] for e in first],
            "rule2": [e["candidate"] for e in second],
            "rule3": [e["candidate"] for e in third],
            "selected": chosen["candidate"]}


def direction_counts(june):
    """Count the June trips and distinct pickup dates of each direction.

    Parameters
    ----------
    june : datasets.Trips
        Eligible June trips.

    Returns
    -------
    dict of str to dict
        ``trips``, ``dates``, and ``sufficientData`` of each direction.
    """
    found = {}
    for direction in datasets.DIRECTIONS:
        trips = june.of(direction)
        dates = len(np.unique(trips.date))
        found[direction] = {"trips": len(trips), "dates": dates,
                            "sufficientData": sufficient(len(trips), dates)}
    return found


def step1(candidate, may, june):
    """Decide on the passenger count of one candidate.

    Parameters
    ----------
    candidate : str
        Name of ``candidates.PREFERENCE``.
    may, june : datasets.Trips
        Eligible May and June trips.

    Returns
    -------
    report : dict
        Trips, both RMSEs, and their difference for each group, and the
        decision.
    reference : object
        The fitted model that Step 2 extends.
    keep : bool
        Whether the passenger count is kept.
    """
    training = may.of("internal")
    with_count = candidates.fit(candidate, training, True, True)
    without = candidates.fit(candidate, training, False, True)
    internal = june.of("internal")
    supplied = internal.select(~np.isnan(internal.passengers))
    absent = internal.select(np.isnan(internal.passengers))
    groups = {"supplied": (supplied, supplied), "absent": (absent, absent),
              "withheld": (supplied.withheld(), supplied)}
    rows = {}
    for name, (shown, trips) in groups.items():
        rmse_with = scores(trips.total, with_count.predict(shown))["rmse"]
        rmse_without = scores(trips.total, without.predict(trips))["rmse"]
        difference = (None if rmse_with is None
                      else rmse_with - rmse_without)
        rows[name] = {"trips": len(trips), "rmseWithCount": rmse_with,
                      "rmseWithoutCount": rmse_without,
                      "difference": difference}
    passed = count_criteria({n: r["difference"] for n, r in rows.items()})
    for name, row in rows.items():
        row["passed"] = passed[name]
    keep = all(passed.values())
    report = {"trainingTrips": len(training),
              "fits": {"withCount": candidates.describe(with_count),
                       "withoutCount": candidates.describe(without)},
              "groups": rows, "passengerCount": keep}
    return report, (with_count if keep else without), keep


def step2(candidate, may, june, reference, keep, baselines, counts):
    """Decide on the directions of one candidate.

    Parameters
    ----------
    candidate : str
        Name of ``candidates.PREFERENCE``.
    may, june : datasets.Trips
        Eligible May and June trips.
    reference : object
        Step 1 model of the candidate.
    keep : bool
        Passenger-count decision of Step 1.
    baselines : dict of str to float or None
        Constant May baseline of each category.
    counts : dict of str to dict
        June counts of each direction, from ``direction_counts``.

    Returns
    -------
    report : dict
        The existing-coverage check and each direction.
    served : object
        The extended model when a direction is enabled, the reference
        otherwise.
    directions : tuple of str
        Enabled directions.
    """
    report = {"directions": {}}
    if not any(c["sufficientData"] for c in counts.values()):
        for direction, count in counts.items():
            report["directions"][direction] = {
                **count, "status": "insufficient data", "enabled": False,
                "newlyCovered": 0}
        report["extended"] = None
        report["existingCoverage"] = None
        report["enabled"] = []
        return report, reference, ()
    training = may.of(*datasets.CATEGORIES)
    extended = candidates.fit(candidate, training, keep, True)
    internal = june.of("internal")
    before = scores(internal.total, reference.predict(internal))["rmse"]
    after = scores(internal.total, extended.predict(internal))["rmse"]
    rise = after - before
    passed = coverage_kept(rise)
    report["extended"] = {"trainingTrips": len(training),
                          **candidates.describe(extended)}
    report["existingCoverage"] = {"trips": len(internal),
                                  "rmseReference": before,
                                  "rmseExtended": after, "rise": rise,
                                  "passed": passed}
    enabled = []
    for direction, count in counts.items():
        entry = {**count}
        if not count["sufficientData"]:
            entry.update(status="insufficient data", enabled=False,
                         newlyCovered=0)
        else:
            trips = june.of(direction)
            rmse = scores(trips.total, extended.predict(trips))["rmse"]
            baseline = (None if baselines[direction] is None else scores(
                trips.total, np.full(len(trips), baselines[direction])
            )["rmse"])
            on = opens(True, passed, rmse, baseline)
            entry.update(rmseExtended=rmse, rmseBaseline=baseline,
                         belowBaseline=(rmse is not None
                                        and baseline is not None
                                        and rmse < baseline),
                         belowTarget=rmse is not None and rmse < TARGET_RMSE,
                         status="enabled" if on else "disabled", enabled=on,
                         newlyCovered=len(trips) if on else 0)
            if on:
                enabled.append(direction)
        report["directions"][direction] = entry
    report["enabled"] = enabled
    return report, (extended if enabled else reference), tuple(enabled)


def categories(model, trips, directions, baselines):
    """Score a served model by category on the eligible trips of a month.

    Parameters
    ----------
    model : object
        Model that serves internal trips and the enabled directions.
    trips : datasets.Trips
        Eligible trips of the month.
    directions : tuple of str
        Enabled directions.
    baselines : dict of str to float or None
        Constant May baseline of each category.

    Returns
    -------
    dict
        The columns of each category with the baseline on the same trips,
        the overall scores of the served trips with their larger errors
        under ``errors``, as ``large_errors`` gives them, both coverage
        figures with their denominators, and the refusal counts by reason.
    """
    found, observed, predicted = {}, [], []
    for category in datasets.CATEGORIES:
        part = trips.of(category)
        served = category == "internal" or category in directions
        entry = {"supported": served, "eligibleTrips": len(part),
                 "servedTrips": len(part) if served else 0}
        entry["coverage"] = coverage(entry["servedTrips"], len(part))
        estimate = model.predict(part) if served else np.empty(0)
        entry.update(scores(part.total if served else np.empty(0),
                            estimate))
        baseline = baselines[category]
        entry["baseline"] = (scores(part.total,
                                    np.full(len(part), baseline))
                             if served and baseline is not None else None)
        if served:
            observed.append(part.total)
            predicted.append(estimate)
        found[category] = entry
    served = sum(e["servedTrips"] for e in found.values())
    servable = sum(e["eligibleTrips"] for e in found.values())
    groups = trips.counts()
    refusals = {reason: groups[reason] for reason in datasets.REFUSALS}
    for direction in datasets.DIRECTIONS:
        refusals[f"{direction}_disabled"] = (
            0 if direction in directions else groups[direction])
    observed, predicted = np.concatenate(observed), np.concatenate(predicted)
    return {"categories": found,
            "overall": {"servedTrips": served,
                        **scores(observed, predicted),
                        "errors": large_errors(observed, predicted)},
            "servableTrips": servable, "datasetTrips": len(trips),
            "servableCoverage": coverage(served, servable),
            "datasetCoverage": coverage(served, len(trips)),
            "refusals": refusals}


def step3(served, june, baselines):
    """Score the model of each candidate in June and select one.

    Parameters
    ----------
    served : dict of str to tuple
        For each candidate, its served model, its passenger-count decision,
        and its enabled directions.
    june : datasets.Trips
        Eligible June trips.
    baselines : dict of str to float or None
        Constant May baseline of each category.

    Returns
    -------
    dict
        The June columns of each candidate and the rules of the selection.
    """
    report, entries = {"candidates": {}}, []
    for candidate in candidates.PREFERENCE:
        model, keep, directions = served[candidate]
        scored = categories(model, june, directions, baselines)
        report["candidates"][candidate] = {
            "passengerCount": keep, "directions": list(directions),
            **scored}
        entries.append({
            "candidate": candidate,
            "internalRmse": scored["categories"]["internal"]["rmse"],
            "servedTrips": scored["overall"]["servedTrips"]})
    report["selection"] = select(entries)
    return report


def freeze(candidate, passenger_count, directions, may, baselines,
           receipts):
    """Freeze the choices of June before the July test.

    Parameters
    ----------
    candidate : str
        Selected candidate.
    passenger_count : bool
        Its passenger-count decision.
    directions : tuple of str
        Its enabled directions.
    may : datasets.Trips
        Eligible May trips, to count its training trips.
    baselines : dict of str to float or None
        Constant May baseline of each category.
    receipts : dict of str to dict
        Publication receipt of each partition read before the freeze.

    Returns
    -------
    Selection
        The frozen selection.
    """
    cohort = datasets.CATEGORIES if directions else ("internal",)
    return Selection(candidate, bool(passenger_count), tuple(directions),
                     len(may.of(*cohort)),
                     tuple((c, baselines[c]) for c in datasets.CATEGORIES),
                     tuple((month, json.dumps(receipt, sort_keys=True))
                           for month, receipt in receipts.items()))


def destination_value(selection, may, june, model):
    """Measure the value of the destination for the selected model.

    Parameters
    ----------
    selection : Selection
        Frozen selection.
    may, june : datasets.Trips
        Eligible May and June trips.
    model : object
        Served model of the selection.

    Returns
    -------
    dict
        Scores with and without the destination on the same June internal
        trips, and the RMSE without it minus the RMSE with it.
    """
    training = may.of(*selection.training_categories)
    without = candidates.fit(selection.candidate, training,
                             selection.passenger_count, False)
    internal = june.of("internal")
    found = {"trips": len(internal), "trainingTrips": len(training),
             "features": list(candidates.features(
                 selection.candidate, selection.passenger_count, False)),
             "withDestination": scores(internal.total,
                                       model.predict(internal)),
             "withoutDestination": scores(internal.total,
                                          without.predict(internal))}
    found["rmseDifference"] = (found["withoutDestination"]["rmse"]
                               - found["withDestination"]["rmse"])
    return found


def july_test(selection, filesystem, bucket):
    """Test the frozen selection once on the July pickups.

    The May and June partitions are read again, and their receipts must be
    those of the frozen selection. Their May pickups give the same training
    trips as in June, and the frozen model is refitted on them with the
    frozen settings. Only then is the July partition opened. The July
    pickups of the three partitions form the test dataset, and the May and
    June pickups of the July partition are counted and never used.

    Parameters
    ----------
    selection : Selection
        Frozen selection of June.
    filesystem : pyarrow.fs.FileSystem
        Filesystem that holds the bucket.
    bucket : str
        Bucket of the data lake.

    Returns
    -------
    report : dict
        The inputs of each receipt, the reads, the test dataset, the
        refitted model, and the July columns by category and overall.
    model : ZonePairMean or GradientBoosting
        The refitted model that the July columns score.

    Raises
    ------
    ValueError
        If a receipt of May or June differs from the frozen one, or if the
        May training trips differ from the frozen count.
    """
    receipts, reads, early = datasets.read(
        (datasets.TRAINING, datasets.VALIDATION),
        (datasets.TRAINING, datasets.TEST), filesystem, bucket)
    frozen = dict(selection.receipts)
    for month, receipt in receipts.items():
        # The whole receipt is compared, so a republication that keeps the
        # three inputs of the report, such as new files or a new
        # completedAt, also stops the test.
        if json.dumps(receipt, sort_keys=True) != frozen.get(month):
            raise ValueError(f"{month} changed before the July test")
    training = early[datasets.TRAINING].of(*selection.training_categories)
    if len(training) != selection.training_trips:
        raise ValueError("the May trips of the frozen selection changed")
    model = candidates.fit(selection.candidate, training,
                           selection.passenger_count, True)
    late_receipts, late_reads, late = datasets.read(
        (datasets.TEST,), (datasets.TEST,), filesystem, bucket)
    test = datasets.Trips.concatenate([early[datasets.TEST],
                                       late[datasets.TEST]])
    reads += late_reads
    report = {"receipts": {month: datasets.inputs(receipt) for month, receipt
                           in {**receipts, **late_receipts}.items()},
              "reads": reads,
              "dataset": datasets.summary(reads, {datasets.TEST: test}),
              "model": {"trainingTrips": len(training),
                        **candidates.describe(model)},
              **categories(model, test, selection.directions,
                           dict(selection.baselines))}
    return report, model
