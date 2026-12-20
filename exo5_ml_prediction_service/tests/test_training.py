"""Tests de l'entraînement. Le modèle apprend et refuse les mauvaises
données.
"""
import numpy as np
import pytest

from taxi_fare.features import CATEGORIES
from taxi_fare.model import make_pipeline, regression_metrics, train
from taxi_fare.validation import InputDataError


def test_metrics_are_computed_as_expected():
    scores = regression_metrics([10.0, 20.0, 30.0], [12.0, 18.0, 30.0])
    assert scores["rmse"] == pytest.approx(np.sqrt(8 / 3))
    assert scores["mae"] == pytest.approx(4 / 3)
    assert scores["rows"] == 3


def test_pipeline_encodes_zones_then_boosts_trees():
    pipeline = make_pipeline()
    assert list(pipeline.named_steps) == ["encode", "model"]
    model = pipeline.named_steps["model"]
    assert model.categorical_features == "from_dtype"
    assert model.early_stopping is True


def test_model_learns_much_better_than_the_mean(fare_model, test_trips):
    predictions = fare_model.predict(test_trips)
    model = regression_metrics(test_trips["total_amount"], predictions)
    mean = regression_metrics(
        test_trips["total_amount"],
        np.full(len(test_trips), test_trips["total_amount"].mean()))
    assert model["rmse"] < 0.25 * mean["rmse"]
    assert model["rmse"] < 3.0


def test_model_learns_the_jfk_flat_fare(fare_model, test_trips):
    flat = test_trips[test_trips["RatecodeID"] == 2]
    predictions = fare_model.predict(flat)
    assert np.abs(predictions - flat["total_amount"]).mean() < 6.0


def test_training_rejects_data_outside_the_contract(train_trips, zones):
    broken = train_trips.head(200).copy()
    broken.loc[0, "total_amount"] = -5.0
    with pytest.raises(InputDataError, match="prix payé"):
        train(broken, zones, max_iter=5)


def test_training_is_reproducible(train_trips, zones):
    sample = train_trips.head(1000)
    first = train(sample, zones, max_iter=20).predict(sample)
    second = train(sample, zones, max_iter=20).predict(sample)
    np.testing.assert_allclose(first, second)


def test_small_categories_reach_the_trees_as_categories(fare_model):
    # Le ColumnTransformer doit garder le type category des colonnes
    model = fare_model.pipeline.named_steps["model"]
    assert int(model.is_categorical_.sum()) == len(CATEGORIES)
