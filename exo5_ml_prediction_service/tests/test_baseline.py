"""Tests de la baseline tarifaire TLC."""

from datetime import datetime

import pytest

from conftest import make_trip, trips_table
from taxi_fare.baseline import TlcFareBaseline, tlc_fare
from taxi_fare.features import build_features, to_requests
from taxi_fare.loader import to_pandas


def price_of(**overrides):
    trips = to_pandas(trips_table([make_trip(**overrides)]))
    return tlc_fare(build_features(to_requests(trips)))[0]


def test_course_ordinaire_dans_manhattan():
    # vendredi 10 janvier 2025, 8 h, Midtown Center -> Upper East Side South
    # 3 + 3,5 x 3,2 + MTA 0,5 + amélioration 1 + congestion 2,5 + CBD 0,75
    assert price_of() == pytest.approx(18.95)


def test_forfait_jfk_en_heure_de_pointe():
    # 70 + pointe JFK 5 + 0,5 + 1 + congestion 2,5 + aéroport 1,75 + CBD 0,75
    prix = price_of(
        ratecode_id=2, pu_location_id=132, do_location_id=161,
        trip_distance=18.0,
        pickup_datetime=datetime(2025, 1, 10, 17, 0),
        dropoff_datetime=datetime(2025, 1, 10, 18, 0),
    )
    assert prix == pytest.approx(81.5)


def test_depart_laguardia_la_nuit_avant_le_peage():
    # 3 + 3,5 x 8 + nuit 1 + LGA 5 + 0,5 + 1 + congestion 2,5 + aéroport 1,75
    prix = price_of(
        pu_location_id=138, do_location_id=161, trip_distance=8.0,
        pickup_datetime=datetime(2024, 12, 2, 23, 0),
        dropoff_datetime=datetime(2024, 12, 2, 23, 25),
    )
    assert prix == pytest.approx(42.75)


def test_newark_hors_zone_de_congestion():
    # 3 + 3,5 x 15 + Newark 20 + 0,5 + 1, départ et arrivée hors Manhattan
    prix = price_of(
        ratecode_id=3, pu_location_id=181, do_location_id=1,
        trip_distance=15.0,
    )
    assert prix == pytest.approx(77.0)


def test_estimateur_scikit_learn():
    trips = to_pandas(trips_table([make_trip(), make_trip()]))
    X = build_features(to_requests(trips))
    model = TlcFareBaseline().fit(X)
    assert model.predict(X) == pytest.approx(tlc_fare(X))
