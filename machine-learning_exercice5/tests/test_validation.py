"""Tests du contrôle des données d'entrée (entraînement et inférence)."""

import numpy as np
import pytest

from taxi_ml.validation import validate_inference_input, validate_training_data

# Une valeur invalide par règle : (colonne, valeur, morceau du message)
INVALID_VALUES = [
    ("VendorID", 3, "VendorID"),
    ("RatecodeID", 7, "RatecodeID"),
    ("payment_type", 9, "payment_type"),
    ("PULocationID", 0, "PULocationID"),
    ("DOLocationID", 266, "DOLocationID"),
    ("trip_distance", 0.0, "trip_distance"),
    ("trip_distance", 0.004, "trip_distance"),
    ("trip_distance", 150.0, "trip_distance"),
    ("trip_distance", np.nan, "trip_distance"),
    ("passenger_count", 12, "passenger_count"),
    ("tpep_pickup_datetime", "pas une date", "date"),
]


# --- Entraînement -----------------------------------------------------------

def test_training_accepts_valid_data(courses):
    """Des données propres passent le contrôle, sans être modifiées."""
    assert validate_training_data(courses) is courses


@pytest.mark.parametrize("target", ["total_amount", "fare_amount"])
def test_training_accepts_both_targets(courses, target):
    """Les deux cibles prévues sont acceptées."""
    validate_training_data(courses, target)


def test_training_rejects_unknown_target(courses):
    """Une cible hors de la liste est refusée."""
    with pytest.raises(ValueError, match="cible inconnue"):
        validate_training_data(courses, "tip_amount")


def test_training_rejects_empty_data(courses):
    """Des données vides sont refusées."""
    with pytest.raises(ValueError, match="vides"):
        validate_training_data(courses.iloc[0:0])


def test_training_rejects_missing_column(courses):
    """Une colonne d'entrée absente est signalée par son nom."""
    with pytest.raises(ValueError, match="trip_distance"):
        validate_training_data(courses.drop(columns="trip_distance"))


def test_training_rejects_missing_target(courses):
    """La colonne cible doit être présente."""
    with pytest.raises(ValueError, match="total_amount"):
        validate_training_data(courses.drop(columns="total_amount"))


@pytest.mark.parametrize("value", [0.0, -5.0, 1500.0, np.nan, np.inf])
def test_training_rejects_bad_total_amount(courses, value):
    """total_amount doit être dans ]0, 1000] et fini (règle R9)."""
    courses.loc[3, "total_amount"] = value
    with pytest.raises(ValueError, match="total_amount"):
        validate_training_data(courses, "total_amount")


def test_training_accepts_zero_fare_amount(courses):
    """fare_amount = 0 est autorisé (R9 : fare_amount >= 0)."""
    courses.loc[3, "fare_amount"] = 0.0
    validate_training_data(courses, "fare_amount")


@pytest.mark.parametrize("column,value,message", INVALID_VALUES)
def test_training_rejects_invalid_feature(courses, column, value, message):
    """Chaque règle sur les variables d'entrée est vérifiée."""
    courses[column] = courses[column].astype("object")
    courses.loc[5, column] = value
    with pytest.raises(ValueError, match=message):
        validate_training_data(courses)


def test_training_reports_every_error(courses):
    """Toutes les anomalies sont listées dans le même message."""
    courses.loc[0, "VendorID"] = 3
    courses.loc[1, "PULocationID"] = 0
    with pytest.raises(ValueError) as err:
        validate_training_data(courses)
    assert "VendorID" in str(err.value)
    assert "PULocationID" in str(err.value)


# --- Inférence --------------------------------------------------------------

def test_inference_accepts_valid_course(one_course):
    """Une course correcte, sans cible, passe le contrôle."""
    assert validate_inference_input(one_course) is one_course


def test_inference_accepts_unknown_passengers(one_course):
    """Un nombre de passagers vide signifie « inconnu » et est accepté."""
    one_course["passenger_count"] = None
    validate_inference_input(one_course)


def test_inference_rejects_empty_input(one_course):
    """Une requête sans course est refusée."""
    with pytest.raises(ValueError, match="aucune course"):
        validate_inference_input(one_course.iloc[0:0])


def test_inference_rejects_missing_column(one_course):
    """Une colonne d'entrée absente est signalée par son nom."""
    with pytest.raises(ValueError, match="DOLocationID"):
        validate_inference_input(one_course.drop(columns="DOLocationID"))


@pytest.mark.parametrize("column,value,message", INVALID_VALUES)
def test_inference_rejects_invalid_feature(one_course, column, value,
                                           message):
    """Les mêmes règles qu'à l'entraînement s'appliquent à l'inférence."""
    one_course[column] = one_course[column].astype("object")
    one_course.loc[0, column] = value
    with pytest.raises(ValueError, match=message):
        validate_inference_input(one_course)
