"""Every registered model trains and predicts; the scripts run end to end."""

import numpy as np
import pytest

from taxi_fare import config, evaluation
from taxi_fare.models import REGISTRY, get_model
from taxi_fare.validation import DataValidationError

import predict as predict_script
import train as train_script


@pytest.mark.parametrize("name", sorted(REGISTRY))
def test_model_trains_and_predicts_from_request_columns(name, trips, request_rows):
    pipeline = get_model(name, min_pair_count=2)
    pipeline.fit(trips, trips[config.TARGET])
    prediction = predict_script.predict(pipeline, {}, request_rows)["predicted_price"]
    assert len(prediction) == len(request_rows)
    assert np.isfinite(prediction).all()


def test_unknown_model():
    with pytest.raises(KeyError, match="unknown model"):
        get_model("nope")


def test_route_linear_beats_mean(trips):
    scores = {}
    for name in ("mean", "route_linear"):
        pipeline = get_model(name, min_pair_count=2).fit(trips, trips[config.TARGET])
        scores[name] = evaluation.evaluate(pipeline, trips)["overall"]["rmse"]
    assert scores["route_linear"] < scores["mean"]


def test_model_needing_actual_distance_rejects_rides_without_it(trips, request_rows):
    pipeline = get_model("route_linear", use_actual_distance=True)
    pipeline.fit(trips, trips[config.TARGET])
    with pytest.raises(DataValidationError, match="trip distance"):
        predict_script.predict(pipeline, {"use_actual_distance": True}, request_rows)


def test_parse_param():
    assert train_script.parse_param("learning_rate=0.05") == ("learning_rate", 0.05)
    assert train_script.parse_param("strategy=median") == ("strategy", "median")
    assert train_script.parse_param("max_depth=None") == ("max_depth", None)


def test_train_and_predict_scripts(monkeypatch, tmp_path, raw_trips, capsys):
    """Run train.py and predict.py on fake months, without the data lake."""
    from taxi_fare import data
    from conftest import make_trips
    months = {"2024-02": raw_trips, "2024-04": make_trips(seed=1)}
    monkeypatch.setattr(data, "load_months", lambda ms, refresh=False: months[ms[0]])
    monkeypatch.setattr(config, "RESULTS_DIR", tmp_path / "results")
    monkeypatch.setattr(config, "MODELS_DIR", tmp_path / "models")

    train_script.main(["--model", "route_linear", "--train-months", "2024-02",
                       "--test-months", "2024-04", "--min-pair-count", "2",
                       "--run-name", "smoke"])
    assert (tmp_path / "results" / "smoke.json").exists()
    table = evaluation.load_results(tmp_path / "results")
    assert table.loc[0, "model"] == "route_linear"

    predict_script.main(["--model", str(tmp_path / "models" / "smoke.joblib"),
                         "--pickup-zone", "132", "--dropoff-zone", "236",
                         "--pickup-datetime", "2024-04-10 08:30"])
    assert "predicted price" in capsys.readouterr().out
