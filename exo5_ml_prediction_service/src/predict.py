"""Prédiction du prix d'une course avec le modèle entraîné."""
import joblib
import pandas as pd

from src.data import FEATURES, add_time_features, validate_input

MODEL_PATH = "model.joblib"


def predict_price(trip, model_path=MODEL_PATH):
    """Prédit le prix total d'une course.

    Parameters
    ----------
    trip : dict
        Course à prédire (voir ``validate_input``).
    model_path : str, optional
        Chemin du modèle sauvegardé. (Default value = MODEL_PATH)

    Returns
    -------


    """
    validate_input(trip)
    model = joblib.load(model_path)
    frame = add_time_features(pd.DataFrame([trip]), "pickup_datetime")
    return float(model.predict(frame[FEATURES])[0])


if __name__ == "__main__":
    example = {
        "pickup_datetime": "2025-01-15 18:30:00",
        "PULocationID": 161,
        "DOLocationID": 236,
        "trip_distance": 2.4,
        "passenger_count": 1,
        "RatecodeID": 1,
    }
    print(f"Prix prédit : {predict_price(example):.2f} $")
