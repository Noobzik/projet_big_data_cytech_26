"""Tests des variables explicatives, de l'entraînement et de la prédiction."""

import numpy as np
import pytest

from taxi_fare.data import DataValidationError, validate_training_data
from taxi_fare.features import FEATURES, build_features
from taxi_fare.predict import predict
from taxi_fare.train import build_model, evaluate


@pytest.fixture
def bundle(trips):
    """Modèle entraîné sur les courses factices.

    Returns
    -------
    dict
        Même format que le fichier sauvegardé par ``taxi_fare.train``.
    """
    data = validate_training_data(trips)
    model = (
        build_model()
        .set_params(max_iter=50)
        .fit(build_features(data), data["total_amount"])
    )
    return {"model": model, "features": FEATURES}


def test_build_features_columns_and_values(one_trip):
    """Les variables explicatives ont les bonnes colonnes et valeurs."""
    features = build_features(one_trip)
    assert list(features.columns) == FEATURES
    row = features.iloc[0]
    assert row["pickup_hour"] == 18
    assert row["pickup_dow"] == 4  # vendredi
    assert row["is_weekend"] == 0
    assert row["pu_airport"] == 1 and row["do_airport"] == 0


def test_evaluate_perfect_prediction():
    """Une prédiction parfaite donne RMSE 0, MAE 0 et R² 1."""
    y = np.array([10.0, 20.0, 30.0])
    assert evaluate(y, y) == {"rmse": 0.0, "mae": 0.0, "r2": 1.0}


def test_model_learns_synthetic_relation(trips, bundle):
    """Le modèle atteint un RMSE inférieur à 10 sur des courses factices."""
    preds = bundle["model"].predict(build_features(trips))
    assert evaluate(trips["total_amount"], preds)["rmse"] < 10


def test_predict_returns_positive_rounded_prices(bundle, one_trip):
    """La prédiction renvoie des prix positifs arrondis au centime."""
    price = predict(bundle, one_trip)
    assert price.shape == (1,)
    assert price[0] >= 0
    assert price[0] == round(price[0], 2)


def test_predict_validates_input(bundle, one_trip):
    """La prédiction rejette une entrée hors du dictionnaire NYC TLC."""
    one_trip.loc[0, "vendor_id"] = 42
    with pytest.raises(DataValidationError):
        predict(bundle, one_trip)
