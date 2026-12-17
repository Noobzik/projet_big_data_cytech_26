"""Check the features, the encodings, and the baselines of the candidates."""

from dataclasses import replace

import numpy as np
import pytest
from sklearn.preprocessing import TargetEncoder

import candidates
import datasets
from conftest import trips

ZPM, GBM = candidates.ZONE_PAIR_MEAN, candidates.GRADIENT_BOOSTING
FORBIDDEN = ("distance", "dropoff", "duration", "fare", "tip", "toll",
             "surcharge", "fee", "total", "vendor", "ratecode", "payment",
             "store", "request", "source_month", "flag")


def training(size=600, seed=7):
    """Return internal trips whose totals depend on every input."""
    random = np.random.default_rng(seed)
    origin = random.integers(1, 6, size)
    destination = random.integers(1, 6, size)
    hour = random.integers(0, 24, size)
    count = random.integers(0, 4, size).astype(float)
    count[random.random(size) < 0.3] = np.nan
    total = (10.0 + 3.0 * np.abs(origin - destination) + 0.2 * hour
             + np.where(np.isnan(count), 9.0, count)
             + random.normal(0.0, 0.5, size))
    return trips(*[
        (origin[i], destination[i], hour[i], i % 7, 20600 + i % 30,
         None if np.isnan(count[i]) else count[i], total[i], "internal")
        for i in range(size)])


@pytest.mark.parametrize("candidate, count, destination, expected", [
    (ZPM, True, True, ("pickup_hour", "pickup_weekday", "pickup_zone",
                       "destination_zone", "zone_pair",
                       "passenger_count_or_unknown")),
    (ZPM, False, True, ("pickup_hour", "pickup_weekday", "pickup_zone",
                        "destination_zone", "zone_pair")),
    (ZPM, True, False, ("pickup_hour", "pickup_weekday", "pickup_zone",
                        "passenger_count_or_unknown")),
    (ZPM, False, False, ("pickup_hour", "pickup_weekday", "pickup_zone")),
    (GBM, True, True, ("pickup_hour", "pickup_weekday",
                       "pickup_zone_encoded", "destination_zone_encoded",
                       "zone_pair_encoded", "passenger_count",
                       "passenger_count_unknown")),
    (GBM, False, True, ("pickup_hour", "pickup_weekday",
                        "pickup_zone_encoded", "destination_zone_encoded",
                        "zone_pair_encoded")),
    (GBM, True, False, ("pickup_hour", "pickup_weekday",
                        "pickup_zone_encoded", "passenger_count",
                        "passenger_count_unknown")),
    (GBM, False, False, ("pickup_hour", "pickup_weekday",
                         "pickup_zone_encoded")),
])
def test_feature_list_of_each_version(candidate, count, destination,
                                      expected):
    found = candidates.features(candidate, count, destination)
    assert found == expected
    assert not [name for name in found
                if any(word in name for word in FORBIDDEN)]
    model = candidates.fit(candidate, training(), count, destination)
    assert candidates.describe(model)["features"] == list(expected)
    if candidate == GBM:
        assert model.model_.n_features_in_ == len(expected)


def test_preference_order_and_seeds_are_fixed():
    assert candidates.PREFERENCE == (ZPM, GBM)
    settings = candidates.SETTINGS[GBM]
    assert settings["randomState"] == candidates.SEED
    assert settings["targetEncoder"]["randomState"] == candidates.SEED


@pytest.mark.parametrize("candidate", candidates.PREFERENCE)
def test_inputs_outside_the_features_are_never_read(candidate):
    train = training()
    probe = training(200, seed=11)
    changed = replace(probe, total=probe.total + 100.0, date=probe.date + 31,
                      group=np.full(len(probe),
                                    datasets.GROUPS.index("zone_264")))
    full = candidates.fit(candidate, train, True, True)
    assert np.array_equal(full.predict(probe), full.predict(changed))
    changed = replace(changed, passengers=np.full(len(probe), 9.0))
    without_count = candidates.fit(candidate, train, False, True)
    assert np.array_equal(without_count.predict(probe),
                          without_count.predict(changed))
    changed = replace(changed,
                      destination_zone=probe.destination_zone % 5 + 1)
    without_destination = candidates.fit(candidate, train, False, False)
    assert np.array_equal(without_destination.predict(probe),
                          without_destination.predict(changed))


@pytest.mark.parametrize("candidate", candidates.PREFERENCE)
def test_unknown_count_differs_from_zero(candidate):
    model = candidates.fit(candidate, training(2000), True, True)
    unknown = trips((1, 2, 9, 2, 20600, None, 0.0, "internal"))
    zero = trips((1, 2, 9, 2, 20600, 0, 0.0, "internal"))
    assert model.predict(unknown)[0] - model.predict(zero)[0] > 4.0


@pytest.mark.parametrize("candidate", candidates.PREFERENCE)
def test_no_trip_gets_an_empty_estimate(candidate):
    model = candidates.fit(candidate, training(), True, True)
    found = model.predict(training().select(np.zeros(0, dtype=int)))
    assert found.shape == (0,) and found.dtype == np.float64


@pytest.mark.parametrize("candidate", candidates.PREFERENCE)
def test_fits_are_repeatable(candidate):
    probe = training(200, seed=3)
    first = candidates.fit(candidate, training(), True, True).predict(probe)
    second = candidates.fit(candidate, training(), True, True).predict(probe)
    assert np.array_equal(first, second)


def test_target_encoding_cross_fits_the_training_trips(monkeypatch):
    calls = []

    class Recorded(TargetEncoder):
        def fit(self, *arguments, **options):
            calls.append("fit")
            return super().fit(*arguments, **options)

        def transform(self, *arguments, **options):
            calls.append("transform")
            return super().transform(*arguments, **options)

        def fit_transform(self, *arguments, **options):
            calls.append("fit_transform")
            return super().fit_transform(*arguments, **options)

    monkeypatch.setattr(candidates, "TargetEncoder", Recorded)
    train = training()
    model = candidates.fit(GBM, train, True, True)
    assert calls == ["fit_transform"]
    crossed = model.encoder_.fit_transform(model._zones(train), train.total)
    assert not np.allclose(crossed, model.encoder_.transform(
        model._zones(train)))
    model.predict(train)
    assert calls[-1] == "transform"


def test_zone_pair_mean_backs_off_to_the_zones_and_the_mean():
    model = candidates.fit(ZPM, training(), False, True)
    cell = 2 * 24 + 9
    ratio = candidates._lookup(model.time_, np.array([cell]), 1.0)[0]
    pickup = candidates._lookup(model.pickup_, np.array([1]), 0.0)[0]
    destination = candidates._lookup(model.destination_, np.array([3]),
                                     0.0)[0]
    unseen = trips((1, 99, 9, 2, 20600, 1, 0.0, "internal"),
                   (98, 3, 9, 2, 20600, 1, 0.0, "internal"),
                   (98, 99, 9, 2, 20600, 1, 0.0, "internal"))
    mean = model.mean_
    assert model.predict(unseen) == pytest.approx([
        pickup * ratio, destination * ratio, mean * ratio])


def test_zone_pair_mean_follows_a_frequent_pair():
    rows = [(1, 2, 9, 2, 20600, 1, 30.0 + (i % 2), "internal")
            for i in range(10000)]
    model = candidates.fit(ZPM, trips(*rows), False, True)
    probe = trips((1, 2, 9, 2, 20600, 1, 0.0, "internal"))
    assert model.predict(probe)[0] == pytest.approx(30.5)


def test_baselines_are_the_eligible_means_of_each_category():
    may = trips((1, 2, 0, 0, 20600, None, 0.0, "internal"),
                (1, 2, 0, 0, 20600, 0, 30.0, "internal"),
                (1, 265, 0, 0, 20600, 1, 90.0, "outbound"),
                (265, 265, 0, 0, 20600, 1, 500.0, "zone_265_both_ends"),
                (264, 2, 0, 0, 20600, 1, 700.0, "zone_264"))
    assert candidates.baselines(may) == {"internal": 15.0, "inbound": None,
                                         "outbound": 90.0}


def test_fit_refuses_no_trip_and_an_unknown_candidate():
    with pytest.raises(ValueError, match="at least one"):
        candidates.fit(ZPM, training().select(np.zeros(0, dtype=int)),
                       True, True)
    with pytest.raises(ValueError, match="not a candidate"):
        candidates.fit("linear", training(), True, True)
    with pytest.raises(ValueError, match="not a candidate"):
        candidates.features("linear", True, True)
