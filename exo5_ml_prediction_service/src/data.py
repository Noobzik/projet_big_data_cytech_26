"""Chargement, validation et préparation des données de courses."""
import os

import pandas as pd

TARGET = "total_amount"
FEATURES = [
    "hour",
    "weekday",
    "PULocationID",
    "DOLocationID",
    "trip_distance",
    "passenger_count",
    "RatecodeID",
]
TRAIN_COLUMNS = [
    "tpep_pickup_datetime",
    "PULocationID",
    "DOLocationID",
    "trip_distance",
    "passenger_count",
    "RatecodeID",
    TARGET,
]
INPUT_KEYS = [
    "pickup_datetime",
    "PULocationID",
    "DOLocationID",
    "trip_distance",
    "passenger_count",
    "RatecodeID",
]
STORAGE_OPTIONS = {
    "key": os.getenv("S3_ACCESS_KEY", "rustfsadmin"),
    "secret": os.getenv("S3_SECRET_KEY", "rustfsadmin"),
    "client_kwargs": {
        "endpoint_url": os.getenv("S3_ENDPOINT", "http://localhost:9000")
    },
    "config_kwargs": {"s3": {"addressing_style": "path"}},
}


def load_data(path):
    """Charge un parquet depuis RustFS (colonnes utiles seulement).

    Parameters
    ----------
    path : str
        Chemin du fichier, par exemple ``s3://bucket/fichier.parquet``.

    Returns
    -------


    """
    return pd.read_parquet(
        path, columns=TRAIN_COLUMNS, storage_options=STORAGE_OPTIONS
    )


def validate_dataframe(df):
    """Vérifie qu'un jeu d'entraînement est exploitable.

    Parameters
    ----------
    df : pandas.DataFrame
        Données à contrôler.

    Returns
    -------


    """
    if df.empty:
        raise ValueError("Le jeu de données est vide.")
    missing = [c for c in TRAIN_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"Colonnes manquantes : {missing}")
    if (df["trip_distance"] < 0).any():
        raise ValueError("trip_distance contient des valeurs négatives.")
    if (df[TARGET] <= 0).any():
        raise ValueError(f"{TARGET} contient des valeurs non positives.")


def validate_input(trip):
    """Vérifie les données d'une course soumise à l'inférence.

    Parameters
    ----------
    trip : dict
        Course à prédire, avec les clés de ``INPUT_KEYS``.

    Returns
    -------


    """
    missing = [k for k in INPUT_KEYS if k not in trip]
    if missing:
        raise ValueError(f"Clés manquantes : {missing}")
    if trip["trip_distance"] < 0:
        raise ValueError("trip_distance doit être positif.")
    if not 1 <= trip["passenger_count"] <= 9:
        raise ValueError("passenger_count doit être entre 1 et 9.")
    for key in ("PULocationID", "DOLocationID"):
        if not 1 <= trip[key] <= 265:
            raise ValueError(f"{key} doit être entre 1 et 265.")
    pd.to_datetime(trip["pickup_datetime"])  # lève ValueError si invalide


def add_time_features(df, datetime_col):
    """Ajoute l'heure et le jour de la semaine.

    Parameters
    ----------
    df : pandas.DataFrame
        Données contenant une colonne datetime.
    datetime_col : str
        Nom de la colonne datetime.

    Returns
    -------


    """
    out = df.copy()
    stamps = pd.to_datetime(out[datetime_col])
    out["hour"] = stamps.dt.hour
    out["weekday"] = stamps.dt.weekday
    return out


def prepare_training_frame(df):
    """Valide, nettoie et enrichit le jeu d'entraînement.

    Parameters
    ----------
    df : pandas.DataFrame
        Données issues du parquet nettoyé.

    Returns
    -------


    """
    validate_dataframe(df)
    df = df.dropna(subset=TRAIN_COLUMNS)
    # Les valeurs extrêmes dégradent fortement le RMSE
    df = df[(df[TARGET] < 200) & (df["trip_distance"] < 100)]
    return add_time_features(df, "tpep_pickup_datetime")
