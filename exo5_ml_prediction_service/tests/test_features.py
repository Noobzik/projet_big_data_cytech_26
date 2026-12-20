"""Tests de la cible, du nettoyage et des variables explicatives."""

from datetime import datetime

import pandas as pd
import pytest

from conftest import make_trip, trips_table
from taxi_fare.features import (
    FEATURES,
    TARGET,
    build_features,
    clean_training_rows,
    compute_target,
    make_training_set,
    to_requests,
    training_rules,
)
from taxi_fare.loader import to_pandas
from taxi_fare.schema import TripRequestSchema


def frame(*trips):
    return to_pandas(trips_table(list(trips)))


def features_of(**overrides):
    return build_features(to_requests(frame(make_trip(**overrides)))).iloc[0]


def test_cible_hors_pourboire():
    target = compute_target(frame(make_trip(total_amount=25.25,
                                            tip_amount=3.0)))
    assert target.name == TARGET
    assert target.iloc[0] == pytest.approx(22.25)


@pytest.mark.parametrize(
    "regle, champs",
    [
        ("prix_nul", {"total_amount": 3.0, "tip_amount": 3.0}),
        ("prix_trop_eleve", {"total_amount": 900.0}),
        ("distance_trop_longue", {"trip_distance": 250.0}),
        ("duree_trop_courte",
         {"dropoff_datetime": datetime(2025, 1, 10, 8, 0, 30)}),
        ("duree_trop_longue",
         {"dropoff_datetime": datetime(2025, 1, 10, 12, 0)}),
        ("vitesse_impossible", {"trip_distance": 60.0}),
    ],
)
def test_regles_de_nettoyage(regle, champs):
    rules = training_rules(frame(make_trip(**champs)))
    assert rules[regle].iloc[0]
    assert clean_training_rows(frame(make_trip(**champs))).empty


def test_course_normale_gardee():
    assert not training_rules(frame(make_trip())).any(axis=None)
    assert len(clean_training_rows(frame(make_trip()))) == 1


def test_requete_sans_information_posterieure():
    requests = to_requests(frame(make_trip()))
    assert set(requests.columns) == set(TripRequestSchema.to_schema().columns)
    for interdit in ("dropoff_datetime", "fare_amount", "tip_amount",
                     "total_amount", "tolls_amount", "payment_type"):
        assert interdit not in requests.columns


def test_flex_fare_depuis_payment_type():
    trips = frame(make_trip(payment_type=0, ratecode_id=99), make_trip())
    assert to_requests(trips)["flex_fare"].tolist() == [True, False]


def test_colonnes_et_index():
    trips = frame(make_trip(), make_trip())
    trips.index = [10, 20]
    features = build_features(to_requests(trips))
    assert list(features.columns) == list(FEATURES)
    assert list(features.index) == [10, 20]


def test_peage_urbain_selon_la_date():
    avant = features_of(pickup_datetime=datetime(2025, 1, 4, 8, 0),
                        dropoff_datetime=datetime(2025, 1, 4, 8, 20))
    apres = features_of()  # 161 Midtown Center, 10 janvier 2025
    assert avant["cbd_trip"] == 0
    assert apres["cbd_trip"] == 1


def test_course_hors_zone_de_peage():
    row = features_of(pu_location_id=236, do_location_id=238)
    assert row["cbd_trip"] == 0


def test_aeroports_et_quartiers():
    row = features_of(pu_location_id=132, do_location_id=1)
    assert row["pu_airport_fee"] == 1
    assert row["do_ewr"] == 1 and row["do_jfk"] == 0
    assert row["pu_borough"] == "Queens"
    assert row["do_borough"] == "EWR"


def test_heures_de_pointe_et_de_nuit():
    pointe = features_of(pickup_datetime=datetime(2025, 1, 10, 17, 0),
                         dropoff_datetime=datetime(2025, 1, 10, 17, 30))
    samedi = features_of(pickup_datetime=datetime(2025, 1, 11, 17, 0),
                         dropoff_datetime=datetime(2025, 1, 11, 17, 30))
    nuit = features_of(pickup_datetime=datetime(2025, 1, 10, 23, 0),
                       dropoff_datetime=datetime(2025, 1, 10, 23, 30))
    assert pointe["is_peak_hour"] == 1 and pointe["is_weekend"] == 0
    assert samedi["is_peak_hour"] == 0 and samedi["is_weekend"] == 1
    assert nuit["is_overnight"] == 1 and nuit["hour"] == 23


@pytest.mark.parametrize("passagers", [0, None])
def test_passagers_inconnus(passagers):
    assert pd.isna(features_of(passenger_count=passagers)["passenger_count"])


def test_jeu_d_entrainement_aligne():
    trips = frame(make_trip(), make_trip(trip_distance=250.0), make_trip())
    X, y = make_training_set(trips)
    assert len(X) == len(y) == 2
    assert list(X.index) == list(y.index)
