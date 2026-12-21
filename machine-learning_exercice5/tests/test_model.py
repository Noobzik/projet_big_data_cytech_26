"""Tests des variables, du pipeline et de l'inférence de bout en bout."""

import numpy as np
import pytest

from predict import predict
from taxi_ml import config
from taxi_ml.data import build_features, clean_paths
from taxi_ml.model import build_pipeline, evaluate, load_model, save_model


def test_clean_paths():
    """Les chemins suivent la sortie de la branche 1 de l'ex. 2."""
    assert clean_paths(["2025-01"]) == [
        "datalake/nyc_clean/yellow_tripdata_2025-01.parquet"
    ]


def test_build_features_columns_and_values(one_course):
    """Les variables dérivées de la date sont correctes."""
    features = build_features(one_course)
    expected = (config.HIGH_CARDINALITY_FEATURES
                + config.LOW_CARDINALITY_FEATURES
                + config.NUMERIC_FEATURES)
    assert list(features.columns) == list(expected)
    row = features.iloc[0]
    assert row["pickup_hour"] == 18
    assert row["pickup_dayofweek"] == 4  # vendredi 14 février 2025
    assert row["is_weekend"] == 0


def test_build_features_keeps_unknown_passengers(one_course):
    """Un nombre de passagers vide reste vide (NaN), sans erreur."""
    one_course["passenger_count"] = None
    assert np.isnan(build_features(one_course).iloc[0]["passenger_count"])


def test_build_features_has_no_target(courses):
    """Les montants ne servent jamais de variable d'entrée."""
    features = build_features(courses)
    for leak in ("fare_amount", "total_amount"):
        assert leak not in features.columns


def test_evaluate_perfect_prediction():
    """Une prédiction parfaite donne RMSE = MAE = 0 et R2 = 1."""
    y = np.array([10.0, 20.0, 30.0])
    assert evaluate(y, y) == {"rmse": 0.0, "mae": 0.0, "r2": 1.0}


def test_evaluate_known_rmse():
    """RMSE calculé sur un exemple à la main."""
    metrics = evaluate(np.array([0.0, 0.0]), np.array([3.0, 4.0]))
    assert metrics["rmse"] == pytest.approx(np.sqrt(12.5))
    assert metrics["mae"] == pytest.approx(3.5)


@pytest.fixture
def trained(courses):
    """Entraîne le pipeline sur les fausses courses.

    Returns
    -------
    sklearn.pipeline.Pipeline
        Pipeline entraîné sur ``courses``.
    """
    pipeline = build_pipeline()
    pipeline.fit(build_features(courses), courses["total_amount"])
    return pipeline


def test_pipeline_learns_price(trained, courses):
    """Le modèle apprend la relation distance -> prix (R2 élevé)."""
    pred = trained.predict(build_features(courses))
    assert evaluate(courses["total_amount"], pred)["r2"] > 0.8


def test_predict_returns_positive_prices(trained, one_course):
    """L'inférence renvoie un prix fini et positif par course."""
    prices = predict(trained, one_course)
    assert prices.shape == (1,)
    assert np.isfinite(prices).all() and (prices >= 0).all()


def test_predict_rejects_invalid_course(trained, one_course):
    """L'inférence refuse une course invalide avant de prédire."""
    one_course.loc[0, "PULocationID"] = 999
    with pytest.raises(ValueError, match="PULocationID"):
        predict(trained, one_course)


def test_save_and_load_model(trained, one_course, tmp_path):
    """Un modèle rechargé donne les mêmes prédictions."""
    path = tmp_path / "model.joblib"
    save_model(trained, path, {"target": "total_amount"})
    loaded, meta = load_model(path)
    assert meta["target"] == "total_amount"
    np.testing.assert_allclose(predict(loaded, one_course),
                               predict(trained, one_course))
