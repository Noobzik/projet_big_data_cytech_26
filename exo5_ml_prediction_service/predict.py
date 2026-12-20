"""Inférence du montant d'une course, sans réentraînement."""

import argparse
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.utils.validation import check_is_fitted

from model import CANDIDATES, FEATURES, predict_prices
from preprocessing import validate_prediction_frame

DEFAULT_MODEL = Path(__file__).resolve().parent / "models" / "model.joblib"


def load_model(path=DEFAULT_MODEL):
    """Charge un artefact local de confiance et contrôle sa compatibilité.

    Parameters
    ----------
    path : pathlib.Path or str
        Modèle Joblib produit par train.py. Ne jamais charger un fichier tiers.

    Returns
    -------
    sklearn.pipeline.Pipeline
        Pipeline entraîné, avec son encodeur et son régresseur.

    Raises
    ------
    ValueError
        Si le format ou la version du modèle est incompatible.
    """
    artifact = joblib.load(path)
    if (not isinstance(artifact, dict)
            or artifact.get("features") != FEATURES
            or artifact.get("model_name") not in CANDIDATES
            or "pipeline" not in artifact):
        raise ValueError("Artefact incompatible avec les features du modèle")
    if artifact.get("sklearn_version") != sklearn.__version__:
        raise ValueError("Version sklearn incompatible : utiliser uv.lock")
    pipeline = artifact["pipeline"]
    check_is_fitted(pipeline)
    return pipeline


def predict_trip(model, pickup, distance, passengers, pu, do):
    """Estime le montant enregistré d'une course avant son départ.

    Parameters
    ----------
    model : sklearn.pipeline.Pipeline
        Pipeline entraîné et rechargé.
    pickup : str or datetime
        Date et heure locales NYC, ISO 8601, sans fuseau horaire.
    distance : float
        Distance estimée en miles, strictement positive et au plus 100.
    passengers : int
        Nombre de passagers, de 1 à 8.
    pu, do : int
        Identifiants TLC de départ et d'arrivée, de 1 à 265.

    Returns
    -------
    float
        Montant prédit en dollars, non négatif.
    """
    if isinstance(pickup, str):
        try:
            pickup = datetime.fromisoformat(pickup)
        except ValueError as exc:
            raise ValueError("Date ISO invalide") from exc
    if not isinstance(pickup, datetime) or pickup.tzinfo is not None:
        raise ValueError("Date locale NYC attendue, sans fuseau horaire")
    frame = pd.DataFrame({
        "tpep_pickup_datetime": [pickup],
        "trip_distance": [distance],
        "passenger_count": [passengers],
        "PULocationID": [pu],
        "DOLocationID": [do],
    })
    validate_prediction_frame(frame)
    prediction = float(predict_prices(model, frame)[0])
    if not np.isfinite(prediction):
        raise ValueError("Prédiction non finie")
    return prediction


def main():
    """Lit les paramètres CLI, valide et affiche le montant prédit."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pickup", required=True, help="Date locale NYC ISO")
    parser.add_argument("--distance", required=True, type=float, help="Miles")
    parser.add_argument("--passengers", required=True, type=int)
    parser.add_argument("--pu", required=True, type=int, help="Zone de départ")
    parser.add_argument("--do", required=True, type=int, help="Zone d'arrivée")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    args = parser.parse_args()
    try:
        pipeline = load_model(args.model)
        price = predict_trip(pipeline, args.pickup, args.distance,
                             args.passengers, args.pu, args.do)
    except (ValueError, OSError) as exc:
        parser.exit(2, f"Erreur : {exc}\n")
    print(f"Montant estimé : {price:.2f} USD")


if __name__ == "__main__":
    main()
