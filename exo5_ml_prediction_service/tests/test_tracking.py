"""Tests du suivi MLflow (base SQLite temporaire, sans serveur)."""

import json

import pytest

from taxi_fare import train
from taxi_fare.tracking import (
    DEFAULT_TRACKING_URI,
    EXPERIMENT,
    REGISTERED_MODEL,
    tracking_uri,
)


def test_adresse_par_defaut(monkeypatch):
    monkeypatch.delenv("MLFLOW_TRACKING_URI", raising=False)
    assert tracking_uri() == DEFAULT_TRACKING_URI
    assert DEFAULT_TRACKING_URI.startswith("sqlite:///")


def test_adresse_depuis_l_environnement(monkeypatch):
    monkeypatch.setenv("MLFLOW_TRACKING_URI", "http://localhost:5000")
    assert tracking_uri() == "http://localhost:5000"
    assert tracking_uri("sqlite:///x.db") == "sqlite:///x.db"


@pytest.mark.filterwarnings("ignore")
def test_train_enregistre_un_run(local_clean, tmp_path):
    mlflow = pytest.importorskip("mlflow")
    uri = "sqlite:///" + (tmp_path / "mlruns" / "mlflow.db").as_posix()
    out = tmp_path / "artifacts"
    code = train.main([
        "--model", "ridge", "--train-months", "2024-12",
        "--test-months", "2025-01", "--fraction", "1",
        "--source", str(local_clean), "--output", str(out),
        "--mlflow-uri", uri,
    ])
    assert code == 0
    report = json.loads((out / train.METRICS_FILE).read_text("utf-8"))

    mlflow.set_tracking_uri(uri)
    runs = mlflow.search_runs(experiment_names=[EXPERIMENT])
    assert len(runs) == 1
    run = runs.iloc[0]
    assert run["run_id"] == report["mlflow_run_id"]
    assert run["params.model"] == "ridge"
    assert run["metrics.test_rmse"] == pytest.approx(
        report["test_metrics"]["rmse"])
    assert "metrics.baseline_rmse" in runs.columns
    assert (tmp_path / "mlruns" / "artifacts").is_dir()

    versions = mlflow.MlflowClient().search_model_versions(
        f"name='{REGISTERED_MODEL}'")
    assert len(versions) == 1
    model = mlflow.sklearn.load_model(
        f"models:/{REGISTERED_MODEL}/{versions[0].version}")
    assert hasattr(model, "predict")
