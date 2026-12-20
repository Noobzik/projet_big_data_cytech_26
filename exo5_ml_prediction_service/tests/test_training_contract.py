"""Compléments de tests des entrées à l'entraînement."""

import numpy as np
import pandas as pd
import pytest

from preprocessing import filter_scope, validate_training_frame


@pytest.fixture
def training_frame():
    """Fournit un exemple de dataset propre minimal."""
    return pd.DataFrame({
        "tpep_pickup_datetime": pd.to_datetime(["2024-01-01"]),
        "trip_distance": [4.], "passenger_count": [1],
        "PULocationID": [161], "DOLocationID": [236],
        "total_amount": [18.],
    })


@pytest.mark.parametrize("column", ["total_amount", "PULocationID",
                                    "tpep_pickup_datetime"])
def test_missing_training_column(training_frame, column):
    with pytest.raises(ValueError, match="Colonnes manquantes"):
        validate_training_frame(training_frame.drop(columns=column))


def test_invalid_timestamp(training_frame):
    training_frame["tpep_pickup_datetime"] = "invalid"
    with pytest.raises(ValueError, match="Horodatage"):
        validate_training_frame(training_frame)


def test_infinite_target(training_frame):
    training_frame["total_amount"] = np.inf
    with pytest.raises(ValueError, match="Valeur non finie"):
        validate_training_frame(training_frame)


def test_empty_training_set(training_frame):
    with pytest.raises(ValueError, match="Dataset vide"):
        validate_training_frame(training_frame.head(0))


def test_entirely_outside_scope(training_frame):
    training_frame["trip_distance"] = 101.
    with pytest.raises(ValueError, match="Aucune course"):
        filter_scope(training_frame)
