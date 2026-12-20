"""Tests de l'inférence (une course, un lot, la sauvegarde)."""
import json

import joblib
import numpy as np
import pandas as pd
import pytest

import predict
from taxi_fare.model import FareModel
from taxi_fare.validation import InputDataError
from tests.conftest import valid_trip


def test_predict_one_returns_a_plausible_price(fare_model):
    price = fare_model.predict_one(valid_trip())
    assert isinstance(price, float)
    assert 5.0 < price < 60.0


def test_jfk_flat_fare_costs_more_than_a_short_trip(fare_model):
    short = fare_model.predict_one(valid_trip(trip_distance=1.0))
    jfk = fare_model.predict_one(valid_trip(PULocationID=132,
                                            DOLocationID=161,
                                            trip_distance=17.0,
                                            RatecodeID=2))
    assert jfk > short + 40


def test_batch_prediction_keeps_one_price_per_trip(fare_model, test_trips):
    predictions = fare_model.predict(test_trips)
    assert predictions.shape == (len(test_trips),)
    assert np.isfinite(predictions).all()


def test_unseen_zones_still_get_a_finite_price(fare_model):
    # Zones 4 et 7 jamais vues à l'entraînement, elles reçoivent le prix moyen
    # des zones
    price = fare_model.predict_one(valid_trip(PULocationID=4,
                                              DOLocationID=7))
    assert np.isfinite(price)


@pytest.mark.parametrize("changes", [{"PULocationID": 0},
                                     {"trip_distance": -2.0},
                                     {"payment_type": 8}])
def test_inference_rejects_trips_outside_the_contract(fare_model, changes):
    with pytest.raises(InputDataError):
        fare_model.predict_one(valid_trip(**changes))


def test_inference_rejects_missing_columns(fare_model):
    trip = valid_trip()
    del trip["trip_distance"]
    with pytest.raises(InputDataError, match="colonnes absentes"):
        fare_model.predict(pd.DataFrame([trip]))


def test_saved_model_predicts_the_same(fare_model, test_trips, tmp_path):
    path = tmp_path / "model.joblib"
    fare_model.save(path)
    loaded = FareModel.load(path)
    np.testing.assert_allclose(loaded.predict(test_trips),
                               fare_model.predict(test_trips))


def test_loading_refuses_a_missing_or_foreign_model(fare_model, tmp_path):
    with pytest.raises(FileNotFoundError, match="train.py"):
        FareModel.load(tmp_path / "absent.joblib")
    path = tmp_path / "old.joblib"
    fare_model.save(path)
    bundle = joblib.load(path)
    bundle["sklearn_version"] = "0.0"
    joblib.dump(bundle, path)
    with pytest.raises(RuntimeError, match="scikit-learn"):
        FareModel.load(path)


def test_predict_script_prices_one_trip(fare_model, tmp_path, monkeypatch,
                                        capsys):
    path = tmp_path / "model.joblib"
    fare_model.save(path)
    monkeypatch.setenv("MODEL_PATH", str(path))
    assert predict.main(["--trip", json.dumps(valid_trip())]) == 0
    assert "Prix estimé" in capsys.readouterr().out
    assert predict.main(["--trip", "{pas du json"]) == 2
    bad_trip = json.dumps(valid_trip(PULocationID=0))
    assert predict.main(["--trip", bad_trip]) == 2
    assert predict.main(["--trip", "[1, 2]"]) == 2
