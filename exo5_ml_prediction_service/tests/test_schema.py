"""Tests des schémas pandera."""

from datetime import datetime

import pandas as pd
import pandera.errors
import pytest

from conftest import make_trip, trips_table
from taxi_fare.loader import to_pandas
from taxi_fare.schema import CleanTripSchema, TripRequestSchema


def clean_frame(*trips):
    return to_pandas(trips_table(list(trips)))


def test_course_valide():
    CleanTripSchema.validate(clean_frame(make_trip()))


def test_flex_fare_avec_nulls():
    flex = make_trip(
        payment_type=0, ratecode_id=99, passenger_count=None,
        store_and_fwd_flag=None, congestion_surcharge=None, airport_fee=None,
    )
    CleanTripSchema.validate(clean_frame(flex))


@pytest.mark.parametrize(
    "champ, valeur",
    [
        ("vendor_id", 3),
        ("ratecode_id", 7),
        ("payment_type", 8),
        ("pu_location_id", 266),
        ("trip_distance", 0.0),
        ("fare_amount", -1.0),
        ("store_and_fwd_flag", "X"),
    ],
)
def test_regles_du_contrat(champ, valeur):
    with pytest.raises(pandera.errors.SchemaError):
        CleanTripSchema.validate(clean_frame(make_trip(**{champ: valeur})))


def test_depose_avant_prise_en_charge():
    trip = make_trip(dropoff_datetime=datetime(2025, 1, 10, 7, 0))
    with pytest.raises(pandera.errors.SchemaError):
        CleanTripSchema.validate(clean_frame(trip))


def test_requete_convertit_les_types():
    request = pd.DataFrame(
        {
            "pickup_datetime": pd.to_datetime(["2025-02-03 18:30"]),
            "pu_location_id": [132],
            "do_location_id": [230],
            "trip_distance": [17.5],
            "passenger_count": [2],
            "ratecode_id": [2],
            "vendor_id": [1],
            "flex_fare": [False],
        }
    )
    validated = TripRequestSchema.validate(request)
    assert validated["pu_location_id"].dtype == pd.Int32Dtype()


def test_requete_colonne_manquante():
    request = pd.DataFrame({"pickup_datetime": pd.to_datetime(["2025-02-03"])})
    with pytest.raises(pandera.errors.SchemaError):
        TripRequestSchema.validate(request)
