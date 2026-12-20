"""Tests de bout en bout des scripts train.py et predict.py, sur le lac
local."""
import json

import pandas as pd

import predict
import train as train_script
from taxi_fare import data
from taxi_fare.model import FareModel
from tests.conftest import LAKE_ROWS_PER_MONTH, LAKE_ZERO_DISTANCE_ROWS


def test_train_script_trains_on_past_months_and_tests_on_the_last(
        lake_dataset, tmp_path, monkeypatch):
    model_path = tmp_path / "model.joblib"
    metrics_path = tmp_path / "metrics.json"
    monkeypatch.setenv("MODEL_PATH", str(model_path))
    code = train_script.main(["--max-iter", "50",
                              "--metrics", str(metrics_path)])
    metrics = json.loads(metrics_path.read_text())
    assert code == 0
    assert metrics["train_months"] == ["2026-08", "2026-09"]
    assert metrics["test_month"] == "2026-10"
    assert metrics["test_rows_read"] == LAKE_ROWS_PER_MONTH
    assert metrics["test_rows"] == (LAKE_ROWS_PER_MONTH
                                    - LAKE_ZERO_DISTANCE_ROWS)
    assert metrics["model"]["rmse"] < metrics["rmse_target"]
    assert (metrics["model"]["rmse"]
            < metrics["baselines"]["droite_distance"]["rmse"])
    assert set(metrics["by_payment_type"]) == {"0", "1", "2"}
    assert "absent" in metrics["by_rate_code"]
    assert FareModel.load(model_path).metadata["test_month"] == "2026-10"


def test_train_script_reports_an_unreachable_data_lake(monkeypatch,
                                                       tmp_path):
    def unreachable(config, filesystem=None):
        raise OSError("connexion refusée")

    monkeypatch.setattr(data, "clean_dataset", unreachable)
    monkeypatch.setenv("MODEL_PATH", str(tmp_path / "model.joblib"))
    assert train_script.main([]) == 1
    assert not (tmp_path / "model.joblib").exists()


def test_train_script_refuses_a_test_month_without_history(lake_dataset,
                                                           tmp_path,
                                                           monkeypatch):
    monkeypatch.setenv("MODEL_PATH", str(tmp_path / "model.joblib"))
    assert train_script.main(["--test-month", "2026-08"]) == 1
    assert train_script.main(["--test-month", "2027-01"]) == 1


def test_predict_script_scores_a_month(fare_model, lake_dataset, tmp_path,
                                       monkeypatch, capsys):
    model_path = tmp_path / "model.joblib"
    fare_model.save(model_path)
    monkeypatch.setenv("MODEL_PATH", str(model_path))
    output = tmp_path / "predictions.parquet"
    assert predict.main(["--month", "2026-10", "--limit", "500",
                         "--output", str(output)]) == 0
    assert "RMSE" in capsys.readouterr().out
    predictions = pd.read_parquet(output)
    assert 0 < len(predictions) <= 500
    assert predictions["predicted_total_amount"].notna().all()
    assert predict.main(["--month", "2025-01"]) == 1
