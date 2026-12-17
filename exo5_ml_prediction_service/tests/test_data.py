"""Target, filters, split and sampling."""

import pandas as pd
import pytest

from conftest import make_trips
from taxi_fare import config, data


def test_parse_month():
    assert data.parse_month("2024-02") == (2024, 2)


@pytest.mark.parametrize("text", ["2024-13", "2024", "feb-2024", "2024-00"])
def test_parse_month_invalid(text):
    with pytest.raises(ValueError):
        data.parse_month(text)


def test_target_is_price_before_tip(raw_trips):
    trips = data.add_target(raw_trips)
    expected = raw_trips["total_amount"] - raw_trips["tip_amount"]
    assert (trips[config.TARGET] == expected).all()


def test_duration_in_minutes(raw_trips):
    pickup = raw_trips.loc[0, "pickup_datetime"]
    raw_trips.loc[0, "dropoff_datetime"] = pickup + pd.Timedelta(minutes=90)
    assert data.add_target(raw_trips).loc[0, config.DURATION] == 90


def test_filters_drop_cancellations_and_other_payments(raw_trips):
    raw_trips.loc[0, ["total_amount", "tip_amount"]] = [-20.0, 0.0]
    raw_trips.loc[1, "payment_type_id"] = 4
    trips = data.apply_filters(data.add_target(raw_trips), data.FilterConfig())
    assert (trips[config.TARGET] > 0).all()
    assert set(trips["payment_type_id"]) <= {1, 2}


def test_filters_drop_zero_distance_and_expensive_trips(raw_trips):
    raw_trips.loc[0, "trip_distance"] = 0
    raw_trips.loc[1, "total_amount"] = 900.0
    trips = data.apply_filters(data.add_target(raw_trips), data.FilterConfig(max_price=500))
    assert (trips["trip_distance"] > 0).all()
    assert trips[config.TARGET].max() <= 500


def test_filter_config_to_dict():
    assert data.FilterConfig(payment_types=(1,), max_price=100).to_dict() == {
        "payment_types": [1], "max_price": 100}


def _ids(parts):
    return {name: set(part["id"]) for name, part in parts.items()}


def test_split_month_shares_and_no_overlap():
    trips = pd.DataFrame({"id": range(1000)})
    parts = data.split_month(trips)
    assert {name: len(part) for name, part in parts.items()} == {
        "train": 700, "validation": 150, "test": 150}
    ids = _ids(parts)
    assert ids["train"] | ids["validation"] | ids["test"] == set(range(1000))


def test_split_month_is_reproducible_and_random():
    trips = pd.DataFrame({"id": range(1000)})
    assert _ids(data.split_month(trips, seed=1)) == _ids(data.split_month(trips, seed=1))
    assert _ids(data.split_month(trips, seed=1)) != _ids(data.split_month(trips, seed=2))


def test_split_month_sampling_keeps_trips_in_the_same_part():
    """Tuning on a small sample never trains on a trip of the final test part."""
    trips = pd.DataFrame({"id": range(1000)})
    full, small = _ids(data.split_month(trips)), _ids(data.split_month(trips, fraction=0.2))
    for name in full:
        assert small[name] < full[name]
        assert len(small[name]) == round(len(full[name]) * 0.2)


@pytest.mark.parametrize("fraction", [0, -0.1, 1.5])
def test_split_month_invalid_fraction(trips, fraction):
    with pytest.raises(ValueError):
        data.split_month(trips, fraction)


def test_prepare_splits_every_month_in_every_part(monkeypatch):
    monkeypatch.setattr(data, "load_month", lambda year, month, refresh=False: make_trips(
        n=400 * month, month=f"{year}-{month:02d}"))
    months = ["2024-01", "2024-02", "2024-03"]
    for part in data.prepare_splits(months, data.FilterConfig()).values():
        counts = part["pickup_datetime"].dt.month.value_counts()
        # month 3 has three times the trips of month 1: same proportions in each part
        assert set(counts.index) == {1, 2, 3}
        assert counts[3] / counts[1] == pytest.approx(3, rel=0.15)


def test_prepare_keeps_every_trip(monkeypatch):
    monkeypatch.setattr(data, "load_month", lambda year, month, refresh=False: make_trips())
    expected = data.apply_filters(data.add_target(make_trips()), data.FilterConfig())
    assert len(data.prepare(["2024-02"], data.FilterConfig())) == len(expected)
