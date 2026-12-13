"""Target, filters and sampling."""

import pandas as pd
import pytest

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


def test_sample_fraction(trips):
    assert len(data.sample(trips, 0.5)) == round(len(trips) * 0.5)
    assert data.sample(trips, 1.0) is trips


@pytest.mark.parametrize("fraction", [0, -0.1, 1.5])
def test_sample_invalid_fraction(trips, fraction):
    with pytest.raises(ValueError):
        data.sample(trips, fraction)
