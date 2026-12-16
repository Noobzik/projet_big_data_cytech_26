"""Tests de bout en bout : train.py puis predict.py, sur un nyc_clean local."""

import io
import json
import sys

import pandas as pd
import pytest

from taxi_fare import predict, train


@pytest.fixture
def trained(local_clean, tmp_path):
    """Entraîne une ridge sur 2024-12 et l'évalue sur 2025-01."""
    out = tmp_path / "artifacts"
    code = train.main([
        "--model", "ridge", "--train-months", "2024-12",
        "--test-months", "2025-01", "--fraction", "1",
        "--source", str(local_clean), "--output", str(out), "--no-mlflow",
    ])
    assert code == 0
    return out


def test_train_ecrit_modele_et_metriques(trained):
    assert (trained / train.MODEL_FILE).is_file()
    report = json.loads((trained / train.METRICS_FILE).read_text("utf-8"))
    assert report["model"] == "ridge"
    assert report["n_train"] == 10 and report["n_test"] == 30
    assert {"rmse", "mae", "biais"} <= set(report["test_metrics"])
    assert "rmse" in report["baseline_test_metrics"]


def test_train_refuse_un_test_dans_le_passe(local_clean, tmp_path):
    with pytest.raises(ValueError):
        train.main(["--train-months", "2025-01", "--test-months", "2024-12",
                    "--source", str(local_clean),
                    "--output", str(tmp_path)])


def test_predict_course_unique(trained, capsys):
    code = predict.main([
        "--model", str(trained / train.MODEL_FILE),
        "--pickup", "2025-01-20 09:00", "--pu", "161", "--do", "237",
        "--distance", "3.2",
    ])
    assert code == 0
    assert "Prix estimé" in capsys.readouterr().out


def test_predict_fichier(trained, tmp_path):
    demandes = pd.DataFrame({
        "pickup_datetime": ["2025-01-20 09:00", "2025-01-21 18:30"],
        "pu_location_id": [161, 132],
        "do_location_id": [237, 161],
        "trip_distance": [3.2, 17.0],
        "passenger_count": [1, None],
        "ratecode_id": [1, 2],
        "vendor_id": [2, 1],
        "flex_fare": ["False", "true"],
    })
    entree, sortie = tmp_path / "demandes.csv", tmp_path / "devis.csv"
    demandes.to_csv(entree, index=False)
    code = predict.main(["--model", str(trained / train.MODEL_FILE),
                         "--input", str(entree), "--output", str(sortie)])
    assert code == 0
    devis = pd.read_csv(sortie)
    assert len(devis) == 2
    assert (devis[predict.PREDICTION] >= 0).all()
    assert devis["flex_fare"].tolist() == [False, True]


def test_predict_refuse_une_zone_inconnue(trained, capsys):
    code = predict.main([
        "--model", str(trained / train.MODEL_FILE),
        "--pickup", "2025-01-20 09:00", "--pu", "300", "--do", "237",
        "--distance", "3.2",
    ])
    assert code == 1
    assert "Erreur" in capsys.readouterr().err


def test_predict_sans_modele(tmp_path, capsys):
    code = predict.main([
        "--model", str(tmp_path / "absent.joblib"),
        "--pickup", "2025-01-20 09:00", "--pu", "161", "--do", "237",
        "--distance", "3.2",
    ])
    assert code == 1
    assert "train.py" in capsys.readouterr().err


def test_predict_options_manquantes():
    with pytest.raises(SystemExit):
        predict.main(["--pickup", "2025-01-20 09:00"])


def test_sortie_cp1252_ne_plante_pas(monkeypatch):
    # Sortie redirigée sous Windows : MLflow y écrit un emoji en fin de run.
    sortie = io.TextIOWrapper(io.BytesIO(), encoding="cp1252",
                              newline="\n")
    monkeypatch.setattr(sys, "stdout", sortie)
    train.tolerant_output()
    print("\U0001f3c3 View run")
    sortie.flush()
    assert sortie.buffer.getvalue() == b"\\U0001f3c3 View run\n"
