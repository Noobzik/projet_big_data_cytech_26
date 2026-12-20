"""Contrôles du contrat d'inférence et de la prédiction rechargée."""

import joblib
import numpy as np
import pandas as pd
import pytest
import sklearn

from model import FEATURES, build_model, make_features, predict_prices
from predict import load_model, predict_trip
from preprocessing import validate_prediction_frame


@pytest.fixture
def artifact(tmp_path):
    """Crée un modèle synthétique persistant pour les tests d'inférence."""
    frame = pd.DataFrame({
        "tpep_pickup_datetime": pd.date_range("2024-01-01", periods=30),
        "trip_distance": np.linspace(1, 15, 30),
        "passenger_count": 1,
        "PULocationID": 161,
        "DOLocationID": 236,
    })
    model = build_model("ridge").fit(make_features(frame),
                                     4 + 3 * frame["trip_distance"])
    path = tmp_path / "model.joblib"
    joblib.dump({"pipeline": model, "features": FEATURES,
                 "model_name": "ridge",
                 "sklearn_version": sklearn.__version__}, path)
    return path, model, frame


def test_reload_predict(artifact):
    path, original, frame = artifact
    restored = load_model(path)
    row = frame.iloc[0]
    actual = predict_trip(restored, row.tpep_pickup_datetime,
                          row.trip_distance, 1, 161, 236)
    expected = predict_prices(original, frame.head(1))[0]
    assert actual == pytest.approx(expected)
    assert np.isfinite(actual) and actual >= 0


@pytest.mark.parametrize("position,value", [
    (0, "invalid"), (0, "2024-01-25T18:30:00+00:00"),
    (0, None), (1, 0), (1, -1), (1, 101), (1, np.inf), (1, np.nan),
    (1, "5"), (1, True), (2, 0), (2, 9), (2, 1.5), (2, True),
    (3, 0), (3, 266), (3, 1.5), (4, 0), (4, 266), (4, None),
])
def test_invalid_trip(position, value):
    args = ["2024-01-25T18:30:00", 5., 1, 161, 236]
    args[position] = value
    # None prouve que le contrôle intervient avant l'appel du modèle.
    with pytest.raises(ValueError):
        predict_trip(None, *args)


def test_boundary_and_unknown_zone(artifact):
    model = load_model(artifact[0])
    value = predict_trip(model, "2024-01-25T18:30:00", 100., 8, 265, 1)
    assert np.isfinite(value) and value >= 0


def test_missing_column(artifact):
    frame = artifact[2].drop(columns="DOLocationID")
    with pytest.raises(ValueError, match="Colonnes manquantes"):
        validate_prediction_frame(frame)


def test_empty_frame(artifact):
    with pytest.raises(ValueError, match="Dataset vide"):
        validate_prediction_frame(artifact[2].head(0))


def test_bad_artifact(tmp_path):
    path = tmp_path / "bad.joblib"
    joblib.dump({"features": []}, path)
    with pytest.raises(ValueError, match="Artefact incompatible"):
        load_model(path)


def test_missing_model(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_model(tmp_path / "missing.joblib")
