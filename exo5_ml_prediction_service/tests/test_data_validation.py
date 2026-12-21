"""Tests des contrôles de données à l'entraînement et à l'inférence."""

import pandas as pd
import pytest

from taxi_fare.data import (
    MAX_TRAIN_AMOUNT,
    DataValidationError,
    validate_inference_input,
    validate_training_data,
)


def test_training_accepts_valid_data(trips):
    """Des données d'entraînement conformes passent la validation."""
    assert len(validate_training_data(trips)) == len(trips)


def test_training_removes_extreme_amounts(trips):
    """Les montants supérieurs au seuil d'entraînement sont écartés."""
    trips.loc[0, "total_amount"] = MAX_TRAIN_AMOUNT + 1
    assert len(validate_training_data(trips)) == len(trips) - 1


@pytest.mark.parametrize(
    "column", ["trip_distance", "pu_location_id", "total_amount"]
)
def test_training_rejects_missing_column(trips, column):
    """Une colonne obligatoire absente lève une erreur."""
    with pytest.raises(DataValidationError, match="manquantes"):
        validate_training_data(trips.drop(columns=column))


@pytest.mark.parametrize(
    "column, value",
    [
        ("vendor_id", 3),
        ("rate_code_id", 7),
        ("payment_type", 9),
        ("pu_location_id", 0),
        ("do_location_id", 266),
        ("trip_distance", -1.0),
        ("passenger_count", 12),
    ],
)
def test_training_rejects_out_of_domain_values(trips, column, value):
    """Une valeur hors du dictionnaire NYC TLC lève une erreur."""
    trips.loc[0, column] = value
    with pytest.raises(DataValidationError, match=column):
        validate_training_data(trips)


def test_training_rejects_negative_target(trips):
    """Un prix total négatif lève une erreur."""
    trips.loc[0, "total_amount"] = -3.0
    with pytest.raises(DataValidationError, match="cible"):
        validate_training_data(trips)


def test_training_rejects_missing_values(trips):
    """Des valeurs manquantes dans les variables lèvent une erreur."""
    trips.loc[0, "trip_distance"] = None
    with pytest.raises(DataValidationError, match="manquantes"):
        validate_training_data(trips)


def test_training_requires_enough_rows(trips):
    """Un jeu trop petit pour entraîner le modèle lève une erreur."""
    with pytest.raises(DataValidationError, match="Pas assez"):
        validate_training_data(trips.head(10))


def test_inference_accepts_valid_input(one_trip):
    """Une course conforme passe la validation d'inférence."""
    checked = validate_inference_input(one_trip)
    assert pd.api.types.is_datetime64_any_dtype(checked["pickup_datetime"])


def test_inference_does_not_need_target(one_trip):
    """L'inférence n'exige pas la colonne cible."""
    assert "total_amount" not in one_trip.columns
    validate_inference_input(one_trip)


def test_inference_allows_unknown_passenger_count(one_trip):
    """Un nombre de passagers inconnu est accepté à l'inférence."""
    one_trip.loc[0, "passenger_count"] = None
    validate_inference_input(one_trip)


def test_inference_rejects_missing_column(one_trip):
    """Une colonne obligatoire absente à l'inférence lève une erreur."""
    with pytest.raises(DataValidationError, match="manquantes"):
        validate_inference_input(one_trip.drop(columns="trip_distance"))


def test_inference_rejects_bad_date(one_trip):
    """Une date de prise en charge illisible lève une erreur."""
    one_trip["pickup_datetime"] = "pas une date"
    with pytest.raises(DataValidationError, match="pickup_datetime"):
        validate_inference_input(one_trip)


def test_inference_rejects_unknown_zone(one_trip):
    """Une zone hors de 1 à 265 lève une erreur."""
    one_trip.loc[0, "pu_location_id"] = 999
    with pytest.raises(DataValidationError, match="pu_location_id"):
        validate_inference_input(one_trip)


def test_inference_rejects_empty_input(one_trip):
    """Une entrée vide lève une erreur."""
    with pytest.raises(DataValidationError, match="Aucune ligne"):
        validate_inference_input(one_trip.iloc[0:0])
