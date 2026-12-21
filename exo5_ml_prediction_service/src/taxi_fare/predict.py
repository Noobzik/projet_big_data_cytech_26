"""Inférence : estimation du prix d'une ou plusieurs courses.

Usage ::

    uv run taxi-predict --pickup "2025-03-14 18:30" --distance 17.5 \\
        --pu 132 --do 236
    uv run taxi-predict --csv courses.csv
"""

import argparse

import joblib
import pandas as pd

from taxi_fare.config import Settings
from taxi_fare.data import validate_inference_input
from taxi_fare.features import build_features


def load_model(path=None):
    """Charge le modèle entraîné.

    Parameters
    ----------
    path : pathlib.Path or str, optional
        Fichier du modèle (par défaut celui de ``Settings``).

    Returns
    -------
    dict
        ``model``, ``features`` et ``metrics`` sauvegardés par l'entraînement.
    """
    path = path or Settings().model_path
    return joblib.load(path)


def predict(bundle, trips):
    """Prédit le prix payé pour des courses.

    Parameters
    ----------
    bundle : dict
        Modèle chargé par :func:`load_model`.
    trips : pandas.DataFrame
        Courses (colonnes ``taxi_fare.data.INFERENCE_COLUMNS``).

    Returns
    -------
    numpy.ndarray
        Prix estimés en dollars, arrondis au centime et jamais négatifs.
    """
    trips = validate_inference_input(trips)
    features = build_features(trips)[bundle["features"]]
    return bundle["model"].predict(features).clip(min=0).round(2)


def main():
    """Point d'entrée en ligne de commande."""
    parser = argparse.ArgumentParser(
        description="Estime le prix d'une course de taxi NYC"
    )
    parser.add_argument(
        "--csv", help="fichier CSV de courses (colonnes INFERENCE_COLUMNS)"
    )
    parser.add_argument(
        "--pickup", help="date/heure de départ, ex. '2025-03-14 18:30'"
    )
    parser.add_argument("--distance", type=float, help="distance en miles")
    parser.add_argument("--pu", type=int, help="zone de départ (1-265)")
    parser.add_argument("--do", type=int, help="zone d'arrivée (1-265)")
    parser.add_argument("--passengers", type=int, default=1)
    parser.add_argument("--rate-code", type=int, default=1)
    parser.add_argument("--payment-type", type=int, default=1)
    parser.add_argument("--vendor", type=int, default=2)
    args = parser.parse_args()

    if args.csv:
        trips = pd.read_csv(args.csv)
    else:
        if None in (args.pickup, args.distance, args.pu, args.do):
            parser.error(
                "--pickup, --distance, --pu et --do obligatoires sans --csv"
            )
        trips = pd.DataFrame(
            [
                {
                    "vendor_id": args.vendor,
                    "pickup_datetime": args.pickup,
                    "passenger_count": args.passengers,
                    "trip_distance": args.distance,
                    "rate_code_id": args.rate_code,
                    "pu_location_id": args.pu,
                    "do_location_id": args.do,
                    "payment_type": args.payment_type,
                }
            ]
        )

    trips["predicted_total_amount"] = predict(load_model(), trips)
    print(trips.to_string(index=False))


if __name__ == "__main__":
    main()
