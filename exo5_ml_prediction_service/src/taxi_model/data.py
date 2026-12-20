"""Chargement, validation et préparation des courses de taxi NYC."""
import os

import pandas as pd
import pyarrow.dataset as ds
from pyarrow import fs

TARGET = "total_amount"
INPUT_COLUMNS = [
    "tpep_pickup_datetime",
    "trip_distance",
    "PULocationID",
    "DOLocationID",
    "RatecodeID",
    "VendorID",
    "passenger_count",
]
FEATURES = [
    "trip_distance",
    "PULocationID",
    "DOLocationID",
    "RatecodeID",
    "VendorID",
    "passenger_count",
    "pickup_hour",
    "pickup_day_of_week",
]
VALID_VENDORS = {1, 2, 6, 7}
VALID_RATE_CODES = {1, 2, 3, 4, 5, 6, 99}
MAX_TOTAL_AMOUNT = 500


def load_trips(year, month):
    """Lit le parquet propre d'un mois depuis RustFS.

    Parameters
    ----------
    year : int
        Année du fichier, par exemple 2025.
    month : int
        Mois du fichier, de 1 à 12.

    Returns
    -------
    pandas.DataFrame
        Les colonnes d'entrée du modèle et la cible ``total_amount``.
    """
    s3 = fs.S3FileSystem(
        access_key=os.environ.get("S3_ACCESS_KEY", "rustfsadmin"),
        secret_key=os.environ.get("S3_SECRET_KEY", "rustfsadmin"),
        endpoint_override=os.environ.get("S3_ENDPOINT", "localhost:9000"),
        scheme="http",
    )
    path = f"nyc-taxi/nyc_clean/yellow_tripdata_{year}-{month:02d}.parquet"
    dataset = ds.dataset(path, filesystem=s3, format="parquet")
    return dataset.to_table(columns=INPUT_COLUMNS + [TARGET]).to_pandas()


def validate_input(df):
    """Vérifie que les courses respectent le contrat des données d'entrée.

    Les règles reprennent celles du nettoyage Spark de l'exercice 2.

    Parameters
    ----------
    df : pandas.DataFrame
        Courses à vérifier, avec au moins les colonnes ``INPUT_COLUMNS``.

    Raises
    ------
    ValueError
        Si une colonne manque ou si une valeur est invalide.
    """
    missing = [col for col in INPUT_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"Colonnes manquantes : {missing}")

    if df[INPUT_COLUMNS].isna().any().any():
        raise ValueError("Valeurs manquantes dans les données d'entrée")

    errors = []
    if not df["trip_distance"].between(0, 100, inclusive="neither").all():
        errors.append("trip_distance doit être entre 0 et 100 miles")
    for col in ["PULocationID", "DOLocationID"]:
        if not df[col].between(1, 265).all():
            errors.append(f"{col} doit être entre 1 et 265")
    if not df["RatecodeID"].isin(VALID_RATE_CODES).all():
        errors.append(f"RatecodeID doit être dans {sorted(VALID_RATE_CODES)}")
    if not df["VendorID"].isin(VALID_VENDORS).all():
        errors.append(f"VendorID doit être dans {sorted(VALID_VENDORS)}")
    if not (df["passenger_count"] > 0).all():
        errors.append("passenger_count doit être supérieur à 0")

    if errors:
        raise ValueError(" ; ".join(errors))


def remove_outliers(df):
    """Retire les courses au prix aberrant (plus de 500 $).

    Parameters
    ----------
    df : pandas.DataFrame
        Courses contenant la colonne ``total_amount``.

    Returns
    -------
    pandas.DataFrame
        Les courses dont le prix est inférieur ou égal à 500 $.
    """
    return df[df[TARGET] <= MAX_TOTAL_AMOUNT]


def build_features(df):
    """Construit les variables explicatives connues avant la course.

    Parameters
    ----------
    df : pandas.DataFrame
        Courses validées par ``validate_input``.

    Returns
    -------
    pandas.DataFrame
        Les colonnes ``FEATURES``, dans cet ordre.
    """
    pickup = pd.to_datetime(df["tpep_pickup_datetime"])
    features = df.assign(
        pickup_hour=pickup.dt.hour,
        pickup_day_of_week=pickup.dt.day_of_week,
    )
    return features[FEATURES]
