"""Tests de la démo de l'effet du péage."""

import json
import math
from datetime import datetime

import numpy as np
import pandas as pd
import pytest

from conftest import make_trip, trips_table
from taxi_fare import toll_effect
from taxi_fare.loader import to_pandas
from taxi_fare.toll_effect import AFTER_TOLL, BEFORE_TOLL


class ConstantModel:
    """Modèle factice qui prédit toujours le même prix."""

    def __init__(self, price):
        self.price = price

    def predict(self, X):
        return np.full(len(X), self.price)


def frame_of(*trips):
    return to_pandas(trips_table(list(trips)))


def test_zones_du_peage():
    trips = frame_of(
        make_trip(pu_location_id=161, do_location_id=230),  # Midtown
        make_trip(pu_location_id=161, do_location_id=236),  # sort
        make_trip(pu_location_id=236, do_location_id=230),  # entre
        make_trip(pu_location_id=236, do_location_id=237),  # Upper East
    )
    assert toll_effect.toll_zone(trips).tolist() == [
        "dans la zone", "entre ou sort", "entre ou sort", "hors zone"]


def test_periodes_janvier_coupe_au_5():
    dates = [datetime(2024, 12, 20), datetime(2025, 1, 4, 23, 59),
             datetime(2025, 1, 5), datetime(2025, 2, 1)]
    trips = frame_of(*[make_trip(pickup_datetime=d,
                                 dropoff_datetime=d.replace(hour=1))
                       for d in dates])
    labels = toll_effect.period(trips).tolist()
    assert labels == ["2024-12", BEFORE_TOLL, AFTER_TOLL, "2025-02"]
    assert labels == sorted(labels)  # ordre alphabétique = chronologique


def test_trip_frame_vitesse_erreur_et_jeu():
    trips = frame_of(
        make_trip(pickup_datetime=datetime(2024, 11, 5, 8),
                  dropoff_datetime=datetime(2024, 11, 5, 8, 30),
                  trip_distance=3.0, cbd_congestion_fee=None),
        make_trip(pickup_datetime=datetime(2025, 2, 5, 8),
                  dropoff_datetime=datetime(2025, 2, 5, 8, 15),
                  trip_distance=2.0, cbd_congestion_fee=0.75),
    )
    frame = toll_effect.trip_frame(trips, ConstantModel(25.0),
                                   train_months=["2024-11"])
    assert frame["jeu"].tolist() == ["entrainement", "test"]
    assert frame["vitesse"].tolist() == pytest.approx([6.0, 8.0])
    assert frame["minutes"].tolist() == pytest.approx([30.0, 15.0])
    assert frame["peage"].tolist() == [0.0, 0.75]
    # prix = total_amount - tip_amount = 25.25 - 3.0
    assert frame["erreur"].tolist() == pytest.approx([2.75, 2.75])


def test_trip_frame_retire_les_aberrations():
    trips = frame_of(make_trip(), make_trip(  # 4 h : durée aberrante
        dropoff_datetime=datetime(2025, 1, 10, 12, 0)))
    assert len(toll_effect.trip_frame(trips, ConstantModel(20.0))) == 1


def test_period_table_rmse_et_biais():
    frame = pd.DataFrame({
        "periode": ["2025-02"] * 2 + ["2024-12"],
        "zone": ["dans la zone"] * 3,
        "jeu": ["test"] * 3,
        "prix": [10.0, 20.0, 30.0],
        "peage": [0.75, 0.75, 0.0],
        "vitesse": [6.0, 10.0, 8.0],
        "minutes": [10.0, 20.0, 15.0],
        "prediction": [13.0, 16.0, 30.0],
        "erreur": [3.0, -4.0, 0.0],
    })
    table = toll_effect.period_table(frame).set_index("periode")
    assert list(table.index) == ["2024-12", "2025-02"]
    fevrier = table.loc["2025-02"]
    assert fevrier["courses"] == 2
    assert fevrier["rmse"] == pytest.approx(math.sqrt((9 + 16) / 2))
    assert fevrier["biais"] == pytest.approx(-0.5)
    assert fevrier["vitesse_mediane"] == pytest.approx(8.0)
    assert fevrier["peage_moyen"] == pytest.approx(0.75)


def test_chiffres_cles_avant_apres():
    table = pd.DataFrame({
        "zone": ["dans la zone"] * 5,
        "periode": ["2024-11", "2024-12", BEFORE_TOLL, AFTER_TOLL,
                    "2025-02"],
        "courses": [100, 100, 10, 100, 300],
        "jeu": ["entrainement", "test", "test", "test", "test"],
        "peage_moyen": [0.0, 0.0, 0.0, 0.75, 0.75],
        "prix_moyen": [18.0, 20.0, 99.0, 17.0, 18.0],
        "vitesse_mediane": [7.0, 7.5, 99.0, 8.0, 9.0],
        "minutes_mediane": [12.0, 12.0, 9.0, 10.0, 10.0],
        "rmse": [3.0, 4.0, 9.0, 3.5, 3.5],
        "biais": [0.0, -1.0, 9.0, 1.0, 0.0],
    })
    zone = toll_effect.key_figures(table)["dans la zone"]
    assert zone["avant"]["periodes"] == ["2024-11", "2024-12"]
    assert zone["apres"]["periodes"] == [AFTER_TOLL, "2025-02"]
    assert zone["avant"]["vitesse_mediane"] == pytest.approx(7.25)
    assert zone["apres"]["vitesse_mediane"] == pytest.approx(8.75)
    assert zone["avant"]["biais_test"] == pytest.approx(-1.0)  # 2024-12
    assert zone["apres"]["biais_test"] == pytest.approx(0.25)
    assert zone["apres"]["peage_moyen"] == pytest.approx(0.75)


@pytest.mark.filterwarnings("ignore")
def test_main_ecrit_csv_et_json(local_clean, tmp_path):
    out = tmp_path / "reports"
    assert toll_effect.main([
        "--model", "ridge", "--train-months", "2024-12",
        "--eval-months", "2024-12", "2025-01", "--train-fraction", "1",
        "--fraction", "1", "--source", str(local_clean),
        "--output", str(out), "--no-mlflow",
    ]) == 0
    table = pd.read_csv(out / "exo5-effet-peage.csv")
    assert set(table["periode"]) == {"2024-12", BEFORE_TOLL, AFTER_TOLL}
    assert table["courses"].sum() == 40
    assert table.set_index("periode").loc["2024-12", "jeu"] == "entrainement"
    summary = json.loads((out / "exo5-effet-peage.json").read_text(
        encoding="utf-8"))
    assert summary["n_train"] == 10
    assert summary["toll_start"] == "2025-01-05"
    assert len(summary["periodes"]) == len(table)
    assert "mlflow_run_id" not in summary


@pytest.mark.filterwarnings("ignore")
def test_run_mlflow_sans_modele_enregistre(local_clean, tmp_path,
                                           monkeypatch):
    import mlflow

    uri = "sqlite:///" + (tmp_path / "mlruns" / "mlflow.db").as_posix()
    monkeypatch.setenv("MLFLOW_TRACKING_URI", uri)
    out = tmp_path / "reports"
    assert toll_effect.main([
        "--model", "ridge", "--train-months", "2024-12",
        "--eval-months", "2024-12", "2025-01", "--train-fraction", "1",
        "--fraction", "1", "--source", str(local_clean),
        "--output", str(out),
    ]) == 0
    summary = json.loads((out / "exo5-effet-peage.json").read_text(
        encoding="utf-8"))
    client = mlflow.MlflowClient(uri)
    history = client.get_metric_history(summary["mlflow_run_id"],
                                        "entre_sort_biais")
    assert sorted(m.step for m in history) == [0, 1, 2]
    assert client.search_registered_models() == []
