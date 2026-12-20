"""Tests du pipeline ML sur des courses synthétiques."""

import json

import joblib
import numpy as np
import pandas as pd
import pytest
from threadpoolctl import threadpool_limits

from model import CANDIDATES, FEATURES, build_model, make_features
from model import predict_prices
from train import fit_and_evaluate, metrics, save_and_verify


@pytest.fixture
def courses():
    """Crée des entrées valides réparties sur douze jours."""
    rng = np.random.default_rng(42)
    n = 480
    distance = rng.uniform(0.5, 10, n)
    return pd.DataFrame({
        "tpep_pickup_datetime": pd.date_range(
            "2024-01-01", periods=n, freq="36min"),
        "trip_distance": distance,
        "passenger_count": rng.integers(1, 4, n),
        "PULocationID": rng.integers(1, 6, n),
        "DOLocationID": rng.integers(6, 12, n),
        "total_amount": 4 + 3 * distance,
    })


def test_no_leakage(courses):
    x = make_features(courses)
    assert list(x.columns) == FEATURES
    changed = courses.assign(total_amount=9999.)
    pd.testing.assert_frame_equal(x, make_features(changed))


@pytest.mark.parametrize("name", CANDIDATES)
def test_unknown_zone(name, courses):
    with threadpool_limits(limits=1):
        model = build_model(name).fit(make_features(courses),
                                      courses["total_amount"])
        unseen = courses.head(4).assign(PULocationID=265)
        result = predict_prices(model, unseen)
    assert len(result) == 4
    assert np.isfinite(result).all() and (result >= 0).all()


def test_high_cardinality(courses):
    courses = courses.assign(PULocationID=np.arange(len(courses)) % 265 + 1)
    with threadpool_limits(limits=1):
        model = build_model("hist_gradient_boosting")
        model.fit(make_features(courses), courses["total_amount"])
        assert np.isfinite(predict_prices(model, courses.head())).all()


def test_metric():
    assert metrics([0., 2.], [0., 0.]) == {
        "rmse": np.sqrt(2), "mae": 1.,
    }


def test_training_and_reload(courses, tmp_path):
    model, report, examples = fit_and_evaluate(courses, threads=1)
    assert report["first_validation_day"] < report["first_test_day"]
    assert report["rows_train"] + report["rows_test"] == len(courses)
    assert report["rows_inner_train"] + report["rows_validation"] == (
        report["rows_train"]
    )
    winner = min(report["validation"],
                 key=lambda n: report["validation"][n]["rmse"])
    assert report["selected_model"] == winner
    with threadpool_limits(limits=1):
        path = save_and_verify(model, report, examples, tmp_path)
        loaded = joblib.load(path)["pipeline"]
        np.testing.assert_allclose(predict_prices(model, examples),
                                   predict_prices(loaded, examples))
    saved = json.loads((tmp_path / "metrics.json").read_text())
    assert saved["reload_verified"] is True
