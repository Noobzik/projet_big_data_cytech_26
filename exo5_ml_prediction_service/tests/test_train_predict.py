"""Every registered model trains and predicts; the scripts run end to end."""

import json

import numpy as np
import pandas as pd
import pytest

from conftest import make_trips
from taxi_fare import config, data, evaluation
from taxi_fare.features import CATEGORICAL_FEATURES
from taxi_fare.models import REGISTRY, get_model
from taxi_fare.models.baseline import PAIR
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


def test_group_mean_falls_back_to_less_detailed_groups():
    from taxi_fare.models.baseline import GroupMean
    rides = pd.DataFrame({"pickup_location_id": [1, 1, 1, 2], "dropoff_location_id": [5, 5, 5, 6],
                          "hour": [8, 8, 9, 8]})
    prices = [10.0, 20.0, 40.0, 100.0]
    model = GroupMean(levels=(PAIR + ("hour",), PAIR), min_count=2).fit(rides, prices)
    query = pd.DataFrame({"pickup_location_id": [1, 1, 2, 3], "dropoff_location_id": [5, 5, 6, 3],
                          "hour": [8, 9, 8, 8]})
    # same hour seen twice; hour 9 seen once: whole pair; pair 2->6 seen once and 3->3
    # never: mean of every training ride
    assert model.predict(query).tolist() == [15.0, 70 / 3, 42.5, 42.5]


def test_route_linear_beats_mean(trips):
    scores = {}
    for name in ("mean", "route_linear"):
        pipeline = get_model(name, min_pair_count=2).fit(trips, trips[config.TARGET])
        scores[name] = evaluation.evaluate(pipeline, trips)["overall"]["rmse"]
    assert scores["route_linear"] < scores["mean"]


def test_lightgbm_uses_the_categories(trips):
    pipeline = get_model("lightgbm", {"n_estimators": 5}, min_pair_count=2)
    pipeline.fit(trips, trips[config.TARGET])
    model = pipeline.named_steps["model"]
    used = model.booster_.dump_model()["pandas_categorical"], model.booster_.params
    assert used[1]["categorical_column"] == list(range(len(CATEGORICAL_FEATURES)))


def test_model_needing_actual_distance_rejects_rides_without_it(trips, request_rows):
    pipeline = get_model("route_linear", use_actual_distance=True)
    pipeline.fit(trips, trips[config.TARGET])
    with pytest.raises(DataValidationError, match="trip distance"):
        predict_script.predict(pipeline, {"use_actual_distance": True}, request_rows)


@pytest.mark.parametrize("zone, warned", [(265, True), (264, True), (236, False)])
def test_predict_warns_when_dropoff_is_unknown(request_rows, capsys, zone, warned):
    request_rows["dropoff_location_id"] = zone
    predict_script.warn_unknown_dropoff(request_rows)
    assert ("not reliable" in capsys.readouterr().err) == warned


def test_metrics_separate_unknown_dropoffs(trips):
    trips.loc[:9, "dropoff_location_id"] = 265
    groups = evaluation.segment_metrics(trips, trips[config.TARGET])["dropoff_zone"]
    assert groups["unknown"]["n"] == 10
    assert groups["known"]["n"] == len(trips) - 10


def test_parse_param():
    assert train_script.parse_param("learning_rate=0.05") == ("learning_rate", 0.05)
    assert train_script.parse_param("strategy=median") == ("strategy", "median")
    assert train_script.parse_param("max_depth=None") == ("max_depth", None)


@pytest.fixture
def fake_months(monkeypatch, tmp_path):
    """Replace the data lake by fake months, and write the files in a temporary folder."""
    monkeypatch.setattr(data, "load_month", lambda year, month, refresh=False: make_trips(
        seed=month, month=f"{year}-{month:02d}"))
    monkeypatch.setattr(config, "RESULTS_DIR", tmp_path / "results")
    monkeypatch.setattr(config, "MODELS_DIR", tmp_path / "models")
    return tmp_path


def _train(*options):
    train_script.main(["--model", "route_linear", "--min-pair-count", "2",
                       "--sample-frac", "1", "--run-name", "smoke", *options])
    return json.loads((config.RESULTS_DIR / "smoke.json").read_text(encoding="utf-8"))


def test_train_and_predict_scripts(fake_months, capsys):
    """Run train.py and predict.py with the random split."""
    result = _train("--months", "2024-02", "2024-03")
    assert list(result["metrics"]) == ["train", "validation"]  # the test part stays unseen
    assert set(result["metrics"]["validation"]["segments"]["month"]) == {"2024-02", "2024-03"}
    table = evaluation.load_results(config.RESULTS_DIR)
    assert table.loc[0, "model"] == "route_linear"

    predict_script.main(["--model", str(fake_months / "models" / "smoke.joblib"),
                         "--pickup-zone", "132", "--dropoff-zone", "236",
                         "--pickup-datetime", "2024-04-10 08:30"])
    assert "predicted price" in capsys.readouterr().out


def test_train_evaluates_test_part_only_when_asked(fake_months):
    result = _train("--months", "2024-02", "--evaluate-test")
    assert list(result["metrics"]) == ["train", "validation", "test"]


def test_train_split_by_time(fake_months):
    result = _train("--train-months", "2024-02", "--test-months", "2024-03")
    assert result["config"]["split"] == "time"
    assert set(result["metrics"]["test"]["segments"]["month"]) == {"2024-03"}


@pytest.mark.parametrize("options", [
    ["--train-months", "2024-02"],
    ["--train-months", "2024-02", "--test-months", "2024-02"],
])
def test_train_rejects_inconsistent_months(options):
    with pytest.raises(SystemExit):
        train_script.parse_args(["--model", "mean", *options])


def test_usual_rate_code_is_applied_at_prediction(trips, request_rows):
    pipeline = get_model("lightgbm", {"n_estimators": 5}, min_pair_count=2,
                         usual_rate_code=True)
    pipeline.fit(trips, trips[config.TARGET])
    rows = request_rows.copy()
    changed = rows.assign(rate_code_id=5)
    price = predict_script.predict(pipeline, {}, rows)["predicted_price"]
    price_changed = predict_script.predict(pipeline, {}, changed)["predicted_price"]
    assert np.allclose(price, price_changed)


def test_with_tip_option_keeps_the_rides_and_predicts_the_total(fake_months):
    without = _train("--months", "2024-02")
    with_tip = _train("--months", "2024-02", "--with-tip")
    assert with_tip["config"]["with_tip"] and not without["config"]["with_tip"]
    for part in ("train", "validation"):
        assert (with_tip["metrics"][part]["overall"]["n"]
                == without["metrics"][part]["overall"]["n"])
