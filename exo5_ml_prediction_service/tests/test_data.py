"""Tests unitaires de la validation des données."""
import pandas as pd
import pytest

from src.data import validate_dataframe, validate_input

VALID_TRIP = {
    "pickup_datetime": "2025-01-15 18:30:00",
    "PULocationID": 161,
    "DOLocationID": 236,
    "trip_distance": 2.4,
    "passenger_count": 1,
    "RatecodeID": 1,
}


def test_valid_input_passes():
    """Une course valide ne lève aucune erreur."""
    validate_input(VALID_TRIP)


def test_negative_distance_rejected():
    """Une distance négative est rejetée."""
    with pytest.raises(ValueError):
        validate_input({**VALID_TRIP, "trip_distance": -1.0})


def test_missing_key_rejected():
    """Une clé manquante est rejetée."""
    trip = dict(VALID_TRIP)
    del trip["PULocationID"]
    with pytest.raises(ValueError):
        validate_input(trip)


def test_unknown_zone_rejected():
    """Une zone hors référentiel est rejetée."""
    with pytest.raises(ValueError):
        validate_input({**VALID_TRIP, "DOLocationID": 999})


def test_bad_date_rejected():
    """Une date illisible est rejetée."""
    with pytest.raises(ValueError):
        validate_input({**VALID_TRIP, "pickup_datetime": "pas une date"})


def test_empty_dataframe_rejected():
    """Un jeu d'entraînement vide est rejeté."""
    with pytest.raises(ValueError):
        validate_dataframe(pd.DataFrame())
