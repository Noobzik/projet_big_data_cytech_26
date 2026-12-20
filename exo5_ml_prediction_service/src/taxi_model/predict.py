import argparse

import joblib
import pandas as pd

from taxi_model.data import build_features, validate_input
from taxi_model.train import MODEL_PATH


def predict(model, trips):
    """Prédit le prix de courses après avoir validé les données d'entrée.

    Parameters
    ----------
    model : sklearn.base.RegressorMixin
        Le modèle entraîné par ``train.py``.
    trips : pandas.DataFrame
        Courses avec les colonnes d'entrée du modèle.

    Returns
    -------
    numpy.ndarray
        Le prix prédit de chaque course, en dollars.
    """
    validate_input(trips)
    return model.predict(build_features(trips))


def main():
    """Lit une course en ligne de commande et affiche son prix prédit."""
    parser = argparse.ArgumentParser(
        description="Prédit le prix d'une course."
    )
    parser.add_argument("--distance", type=float, required=True)
    parser.add_argument("--pickup-zone", type=int, required=True)
    parser.add_argument("--dropoff-zone", type=int, required=True)
    parser.add_argument("--datetime", default="2025-01-15 08:30:00")
    parser.add_argument("--rate-code", type=int, default=1)
    parser.add_argument("--vendor", type=int, default=2)
    parser.add_argument("--passengers", type=int, default=1)
    args = parser.parse_args()

    trip = pd.DataFrame([{
        "tpep_pickup_datetime": pd.Timestamp(args.datetime),
        "trip_distance": args.distance,
        "PULocationID": args.pickup_zone,
        "DOLocationID": args.dropoff_zone,
        "RatecodeID": args.rate_code,
        "VendorID": args.vendor,
        "passenger_count": args.passengers,
    }])

    model = joblib.load(MODEL_PATH)
    price = predict(model, trip)[0]
    print(f"Prix prédit : {price:.2f} $")


if __name__ == "__main__":
    main()
