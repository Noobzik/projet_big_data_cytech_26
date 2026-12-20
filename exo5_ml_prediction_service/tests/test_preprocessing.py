"""Contrôles synthétiques de la qualité et de la baseline."""

import numpy as np
import pandas as pd
import pytest

from baseline import evaluate_baseline
from preprocessing import filter_scope, temporal_split, validate_training_frame


@pytest.fixture
def frame():
    return pd.DataFrame({
        "tpep_pickup_datetime": pd.date_range("2024-01-01", periods=5),
        "trip_distance": [1., 2., 3., 4., 5.],
        "passenger_count": [1, 2, 1, 1, 1],
        "PULocationID": [1, 2, 3, 4, 5],
        "DOLocationID": [6, 7, 8, 9, 10],
        "total_amount": [10., 20., 30., 40., 50.],
    })


def test_valid_frame(frame):
    validate_training_frame(frame)


@pytest.mark.parametrize("name,value", [
    ("trip_distance", 0), ("trip_distance", np.inf),
    ("total_amount", -1), ("total_amount", np.nan),
    ("passenger_count", 0), ("PULocationID", 266),
    ("DOLocationID", 0),
])
def test_invalid_values(frame, name, value):
    frame.loc[0, name] = value
    with pytest.raises(ValueError):
        validate_training_frame(frame)


def test_invalid_type(frame):
    frame["trip_distance"] = "2"
    with pytest.raises(ValueError, match="Type numérique"):
        validate_training_frame(frame)


def test_fractional_passengers(frame):
    frame["passenger_count"] = 1.5
    with pytest.raises(ValueError, match="Entier positif"):
        validate_training_frame(frame)


def test_scope(frame):
    frame.loc[0, "trip_distance"] = 15400
    frame.loc[1, "passenger_count"] = 9
    assert len(filter_scope(frame)) == 3


def test_split_and_baseline(frame):
    train, test, cutoff = temporal_split(frame)
    assert len(train) == 4
    assert len(test) == 1
    assert cutoff == pd.Timestamp("2024-01-05")
    assert evaluate_baseline(train, test) == {
        "mean_price": 25.0, "rmse": 25.0,
    }


def test_same_day_is_not_split(frame):
    frame["tpep_pickup_datetime"] = pd.Timestamp("2024-01-01")
    with pytest.raises(ValueError, match="deux jours"):
        temporal_split(frame)
