"""Tests unitaires du contrat des données d'entrée du modèle."""
import numpy as np
import pandas as pd
import pytest

from taxi_fare.validation import (InputDataError, check_inputs, in_scope,
                                  validate_inputs)
from tests.conftest import make_trips, valid_trip


def frame(**changes):
    """Une course conforme, modifiée, en DataFrame."""
    return pd.DataFrame([valid_trip(**changes)])


def test_valid_trips_pass_the_contract(train_trips):
    assert check_inputs(train_trips, require_target=True) == []
    assert check_inputs(frame()) == []


def test_flex_fare_trips_may_lack_passengers_and_rate_code():
    flex = frame(passenger_count=None, RatecodeID=None, payment_type=0)
    assert check_inputs(flex) == []


def test_missing_columns_are_reported():
    problems = check_inputs(frame().drop(columns=["trip_distance"]))
    assert problems == ["colonnes absentes : trip_distance"]
    with_target = check_inputs(frame(), require_target=True)
    assert with_target == ["colonnes absentes : total_amount"]


def test_empty_input_is_rejected():
    assert check_inputs(frame().iloc[0:0]) == ["aucune ligne"]


@pytest.mark.parametrize("changes, expected", [
    ({"tpep_pickup_datetime": "pas une date"}, "date de prise en charge"),
    ({"PULocationID": 0}, "zone de départ"),
    ({"DOLocationID": 266}, "zone d'arrivée"),
    ({"trip_distance": 0.0}, "distance"),
    ({"trip_distance": -1.5}, "distance"),
    ({"trip_distance": 150.0}, "distance"),
    ({"trip_distance": None}, "distance"),
    ({"passenger_count": 12}, "nombre de passagers"),
    ({"VendorID": 3}, "fournisseur"),
    ({"RatecodeID": 7}, "code tarifaire"),
    ({"payment_type": 9}, "mode de paiement"),
])
def test_each_rule_of_the_contract_is_checked(changes, expected):
    problems = check_inputs(frame(**changes))
    assert len(problems) == 1
    assert problems[0].startswith(expected)


@pytest.mark.parametrize("total", [0.0, -12.5, 1500.0, np.nan])
def test_training_target_must_be_a_positive_price(total):
    problems = check_inputs(frame(total_amount=total), require_target=True)
    assert len(problems) == 1
    assert problems[0].startswith("prix payé")


def test_errors_count_rows_and_are_all_raised_together():
    trips = make_trips(10)
    trips.loc[[0, 1], "PULocationID"] = 999
    trips.loc[2, "VendorID"] = 4
    with pytest.raises(InputDataError) as error:
        validate_inputs(trips)
    message = str(error.value)
    assert "zone de départ hors de 1 à 265 (2 ligne(s))" in message
    assert "fournisseur (VendorID) hors contrat (1 ligne(s))" in message


def test_scope_keeps_positive_distances_and_prices():
    trips = make_trips(5)
    trips.loc[0, "trip_distance"] = 0.0
    trips.loc[1, "total_amount"] = 0.0
    assert in_scope(trips).tolist() == [False, False, True, True, True]
