"""Entraînement du modèle de prédiction du prix d'une course."""
import os

import joblib
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_squared_error
from sklearn.model_selection import train_test_split

from src.data import FEATURES, TARGET, load_data, prepare_training_frame

DATA_PATH = os.getenv(
    "DATA_PATH", "s3://nyc-processed/yellow_tripdata_2025-01.parquet"
)
MODEL_PATH = "model.joblib"


def main():
    """Entraîne le modèle, affiche le RMSE et sauvegarde le résultat."""
    raw = load_data(DATA_PATH)
    print(f"Lignes chargées : {len(raw)}")
    df = prepare_training_frame(raw)
    print(f"Lignes après nettoyage : {len(df)}")
    df = df.sample(n=min(len(df), 500_000), random_state=42)

    x_train, x_test, y_train, y_test = train_test_split(
        df[FEATURES], df[TARGET], test_size=0.2, random_state=42
    )
    model = HistGradientBoostingRegressor(max_iter=300, random_state=42)
    model.fit(x_train, y_train)

    rmse = mean_squared_error(y_test, model.predict(x_test)) ** 0.5
    print(f"RMSE sur le jeu de test : {rmse:.2f}")
    joblib.dump(model, MODEL_PATH)
    print(f"Modèle sauvegardé dans {MODEL_PATH}")


if __name__ == "__main__":
    main()
