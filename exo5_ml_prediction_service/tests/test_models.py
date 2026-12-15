"""Tests des modèles candidats sur des données synthétiques."""

from datetime import datetime, timedelta

import numpy as np
import pytest

from conftest import make_trip, trips_table
from taxi_fare.features import build_features, to_requests
from taxi_fare.loader import to_pandas
from taxi_fare.models import MODELS, make_model

ZONES = (161, 237, 236, 132, 138, 48, 79, 230)


def synthetic(n=400, seed=0, zones=ZONES):
    """Courses dont le prix suit (à peu près) le compteur TLC."""
    rng = np.random.default_rng(seed)
    trips = []
    for i in range(n):
        distance = float(rng.uniform(0.5, 20))
        hours = int(rng.integers(0, 500))
        start = datetime(2025, 1, 6) + timedelta(hours=hours)
        fare = 3 + 3.5 * distance + float(rng.normal(0, 1))
        trips.append(make_trip(
            trip_distance=distance,
            pickup_datetime=start,
            dropoff_datetime=start + timedelta(minutes=30),
            pu_location_id=int(rng.choice(zones)),
            do_location_id=int(rng.choice(zones)),
            passenger_count=None if i % 7 == 0 else 1,
            fare_amount=fare,
            total_amount=fare + 5.0,
            tip_amount=0.0,
        ))
    table = to_pandas(trips_table(trips))
    return build_features(to_requests(table)), table["total_amount"]


@pytest.mark.parametrize("name", sorted(MODELS))
def test_entrainement_et_prediction(name):
    X, y = synthetic()
    model = make_model(name).fit(X, y)
    pred = model.predict(X)
    assert pred.shape == (len(X),)
    assert np.isfinite(pred).all()


@pytest.mark.parametrize("name", ["ridge", "hgb"])
def test_apprend_le_prix_au_mile(name):
    X, y = synthetic()
    pred = make_model(name).fit(X, y).predict(X)
    assert np.sqrt(np.mean((pred - y) ** 2)) < 3


@pytest.mark.parametrize("name", ["ridge", "hgb"])
def test_zone_inconnue_a_la_prediction(name):
    X, y = synthetic()
    model = make_model(name).fit(X, y)
    X_new, _ = synthetic(n=5, seed=1, zones=(4, 12))
    assert np.isfinite(model.predict(X_new)).all()


def test_modele_inconnu():
    with pytest.raises(KeyError):
        make_model("xgboost")
