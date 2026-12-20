"""Tests de l'API FastAPI, avec un petit modèle entraîné sur place."""

import os

import pytest
from fastapi.testclient import TestClient

from taxi_fare import api, config, train
from taxi_fare.api import MAX_BATCH, create_app

COURSE = {
    "pickup_datetime": "2025-01-15T18:30:00",
    "pu_location_id": 161,
    "do_location_id": 236,
    "trip_distance": 2.1,
    "passenger_count": 1,
    "ratecode_id": 1,
    "vendor_id": 2,
    "flex_fare": False,
}


@pytest.fixture
def client(local_clean, tmp_path):
    """Client de test branché sur une ridge entraînée sur 2024-12."""
    out = tmp_path / "artifacts"
    assert train.main([
        "--model", "ridge", "--train-months", "2024-12",
        "--test-months", "2025-01", "--fraction", "1",
        "--source", str(local_clean), "--output", str(out), "--no-mlflow",
    ]) == 0
    with TestClient(create_app(out / train.MODEL_FILE)) as test_client:
        yield test_client


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["modele"] == "ridge"
    assert body["mois_entrainement"] == ["2024-12"]


def test_accueil_redirige_vers_la_doc(client):
    response = client.get("/", follow_redirects=False)
    assert response.status_code in (302, 307)
    assert response.headers["location"] == "/docs"


def test_predict_une_course(client):
    response = client.post("/predict", json=COURSE)
    assert response.status_code == 200
    body = response.json()
    assert body["prix_estime"] >= 0
    assert body["devise"] == "USD" and body["modele"] == "ridge"


def test_valeurs_par_defaut(client):
    minimal = {k: COURSE[k] for k in ("pickup_datetime", "pu_location_id",
                                      "do_location_id", "trip_distance")}
    assert client.post("/predict", json=minimal).status_code == 200


def test_fuseau_horaire_ramene_a_new_york(client):
    utc = {**COURSE, "pickup_datetime": "2025-01-15T23:30:00Z"}
    local = client.post("/predict", json=COURSE).json()["prix_estime"]
    assert client.post("/predict", json=utc).json()["prix_estime"] == local


@pytest.mark.parametrize("champ, valeur", [
    ("pu_location_id", 300),
    ("trip_distance", 0),
    ("ratecode_id", 7),
    ("vendor_id", 3),
    ("pickup_datetime", "pas une date"),
])
def test_demande_invalide_refusee(client, champ, valeur):
    response = client.post("/predict", json={**COURSE, champ: valeur})
    assert response.status_code == 422
    assert champ in str(response.json()["detail"])


def test_champ_obligatoire_manquant(client):
    incomplete = {k: v for k, v in COURSE.items() if k != "trip_distance"}
    assert client.post("/predict", json=incomplete).status_code == 422


def test_predict_batch_dans_l_ordre(client):
    longue = {**COURSE, "trip_distance": 15.0}
    response = client.post("/predict/batch", json=[COURSE, longue, COURSE])
    assert response.status_code == 200
    prix = response.json()["prix_estimes"]
    assert len(prix) == 3 and prix[0] == prix[2]
    seul = client.post("/predict", json=COURSE).json()["prix_estime"]
    assert prix[0] == seul


def test_batch_vide_ou_trop_grand(client):
    assert client.post("/predict/batch", json=[]).status_code == 422
    trop = [COURSE] * (MAX_BATCH + 1)
    assert client.post("/predict/batch", json=trop).status_code == 422


@pytest.fixture
def registre(local_clean, tmp_path, monkeypatch):
    """Ridge entraînée et enregistrée dans un registre MLflow temporaire.

    Renvoie le dossier ``artifacts`` écrit par le même entraînement.
    """
    uri = "sqlite:///" + (tmp_path / "mlruns" / "mlflow.db").as_posix()
    monkeypatch.setenv("MLFLOW_TRACKING_URI", uri)
    monkeypatch.delenv(api.MODEL_ENV, raising=False)
    out = tmp_path / "artifacts"
    assert train.main([
        "--model", "ridge", "--train-months", "2024-12",
        "--test-months", "2025-01", "--fraction", "1",
        "--source", str(local_clean), "--output", str(out),
    ]) == 0
    return out


@pytest.mark.filterwarnings("ignore")
@pytest.mark.parametrize("source", [None, "models:/taxi-fare/1"])
def test_modele_lu_dans_le_registre(registre, source):
    with TestClient(create_app(source)) as test_client:
        health = test_client.get("/health").json()
        prix = test_client.post("/predict", json=COURSE).json()
    assert health["source"] == (source or "models:/taxi-fare/latest")
    assert health["modele"] == "ridge"
    with TestClient(create_app(registre / train.MODEL_FILE)) as fichier:
        assert fichier.get("/health").json()["source"].endswith(
            train.MODEL_FILE)
        assert fichier.post("/predict", json=COURSE).json() == prix


@pytest.mark.filterwarnings("ignore")
def test_registre_vide_repli_sur_le_fichier(registre, tmp_path,
                                            monkeypatch):
    vide = "sqlite:///" + (tmp_path / "vide.db").as_posix()
    monkeypatch.setenv("MLFLOW_TRACKING_URI", vide)
    monkeypatch.setattr(api, "DEFAULT_OUTPUT", registre)
    with TestClient(create_app()) as test_client:
        health = test_client.get("/health").json()
    assert health["source"] == str(registre / train.MODEL_FILE)
    assert not (tmp_path / "vide.db").exists()  # base non créée


@pytest.mark.filterwarnings("ignore")
def test_adresse_mlflow_lue_dans_le_env(registre, tmp_path, monkeypatch):
    uri = os.environ["MLFLOW_TRACKING_URI"]
    monkeypatch.delenv("MLFLOW_TRACKING_URI")
    depot = tmp_path / "depot"
    depot.mkdir()
    (depot / ".env").write_text(f"MLFLOW_TRACKING_URI={uri}\n")
    monkeypatch.setattr(config, "REPO_ROOT", depot)
    monkeypatch.setattr(api, "DEFAULT_OUTPUT", tmp_path / "sans_fichier")
    with TestClient(create_app()) as test_client:
        health = test_client.get("/health").json()
    assert health["source"] == "models:/taxi-fare/latest"


@pytest.mark.filterwarnings("ignore")
def test_version_absente_503(registre):
    with TestClient(create_app("models:/taxi-fare/99")) as test_client:
        response = test_client.get("/health")
    assert response.status_code == 503
    assert "indisponible" in response.json()["detail"]


def test_sans_modele_503(tmp_path):
    app = create_app(tmp_path / "absent.joblib")
    with TestClient(app) as test_client:
        response = test_client.get("/health")
        assert response.status_code == 503
        assert "train.py" in response.json()["detail"]
        assert test_client.post("/predict", json=COURSE).status_code == 503
