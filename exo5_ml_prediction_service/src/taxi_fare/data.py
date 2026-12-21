"""Chargement des données depuis RustFS et contrôles de qualité."""

import pandas as pd
import pyarrow.dataset as ds
from pyarrow import fs

TARGET = "total_amount"

# Colonnes lues dans le parquet nettoyé (branche 1 de l'exercice 2)
SOURCE_COLUMNS = [
    "vendor_id",
    "pickup_datetime",
    "passenger_count",
    "trip_distance",
    "rate_code_id",
    "pu_location_id",
    "do_location_id",
    "payment_type",
    TARGET,
]

# Domaines de valeurs autorisés (dictionnaire de données NYC TLC)
VALID_VENDORS = {1, 2, 6, 7}
VALID_RATE_CODES = {1, 2, 3, 4, 5, 6, 99}
VALID_PAYMENT_TYPES = {0, 1, 2, 3, 4, 5, 6}
MIN_LOCATION, MAX_LOCATION = 1, 265
MAX_DISTANCE = 200.0
MAX_PASSENGERS = 9

# Valeurs extrêmes de la cible exclues de l'entraînement (0,01 % des courses)
MAX_TRAIN_AMOUNT = 500.0

INFERENCE_COLUMNS = [c for c in SOURCE_COLUMNS if c != TARGET]


class DataValidationError(ValueError):
    """Levée quand les données ne respectent pas le contrat attendu."""


def s3_filesystem(settings):
    """Crée un client S3 pointant vers RustFS.

    Parameters
    ----------
    settings : taxi_fare.config.Settings
        Paramètres d'accès au Data Lake.

    Returns
    -------
    pyarrow.fs.S3FileSystem
        Système de fichiers S3 prêt à l'emploi.
    """
    return fs.S3FileSystem(
        endpoint_override=settings.s3_endpoint,
        scheme="http",
        access_key=settings.s3_access_key,
        secret_key=settings.s3_secret_key,
        region="us-east-1",
    )


def load_clean_trips(settings, months, filesystem=None):
    """Charge les courses nettoyées d'un ou plusieurs mois depuis RustFS.

    Parameters
    ----------
    settings : taxi_fare.config.Settings
        Paramètres d'accès au Data Lake.
    months : list of str
        Mois au format ``yyyy-MM``.
    filesystem : pyarrow.fs.FileSystem, optional
        Système de fichiers à utiliser (RustFS par défaut).

    Returns
    -------
    pandas.DataFrame
        Les courses, limitées aux colonnes de ``SOURCE_COLUMNS``.
    """
    filesystem = filesystem or s3_filesystem(settings)
    frames = []
    for month in months:
        dataset = ds.dataset(
            settings.clean_path(month), filesystem=filesystem, format="parquet"
        )
        frames.append(dataset.to_table(columns=SOURCE_COLUMNS).to_pandas())
    return pd.concat(frames, ignore_index=True)


def _check_columns(df, required):
    """Vérifie la présence des colonnes obligatoires.

    Parameters
    ----------
    df : pandas.DataFrame
        Données à contrôler.
    required : list of str
        Colonnes obligatoires.

    Raises
    ------
    DataValidationError
        Si une colonne est absente.
    """
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise DataValidationError(f"Colonnes manquantes : {missing}")


def _check_domains(df):
    """Vérifie les valeurs des variables (entraînement et inférence).

    Parameters
    ----------
    df : pandas.DataFrame
        Données à contrôler.

    Raises
    ------
    DataValidationError
        Si une valeur sort du domaine autorisé.
    """
    if df.empty:
        raise DataValidationError("Aucune ligne à traiter")
    mandatory = [c for c in INFERENCE_COLUMNS if c != "passenger_count"]
    nulls = df[mandatory].isna().sum()
    if nulls.any():
        raise DataValidationError(
            f"Valeurs manquantes : {nulls[nulls > 0].to_dict()}"
        )
    if not pd.api.types.is_datetime64_any_dtype(df["pickup_datetime"]):
        raise DataValidationError(
            "pickup_datetime doit être de type date/heure"
        )

    rules = {
        "vendor_id": df["vendor_id"].isin(VALID_VENDORS),
        "rate_code_id": df["rate_code_id"].isin(VALID_RATE_CODES),
        "payment_type": df["payment_type"].isin(VALID_PAYMENT_TYPES),
        "pu_location_id": df["pu_location_id"].between(
            MIN_LOCATION, MAX_LOCATION
        ),
        "do_location_id": df["do_location_id"].between(
            MIN_LOCATION, MAX_LOCATION
        ),
        "trip_distance": df["trip_distance"].between(0, MAX_DISTANCE),
        "passenger_count": df["passenger_count"].isna()
        | df["passenger_count"].between(0, MAX_PASSENGERS),
    }
    errors = {
        col: int((~ok).sum()) for col, ok in rules.items() if not ok.all()
    }
    if errors:
        raise DataValidationError(
            f"Valeurs hors domaine (nombre de lignes) : {errors}"
        )


def validate_training_data(df, min_rows=1000):
    """Contrôle les données avant l'entraînement.

    Parameters
    ----------
    df : pandas.DataFrame
        Courses nettoyées, cible comprise.
    min_rows : int, optional
        Nombre minimal de lignes pour entraîner un modèle fiable.

    Returns
    -------
    pandas.DataFrame
        Les données, sans les montants extrêmes (> ``MAX_TRAIN_AMOUNT``).

    Raises
    ------
    DataValidationError
        Si le contrat n'est pas respecté.
    """
    _check_columns(df, SOURCE_COLUMNS)
    _check_domains(df)
    if df[TARGET].isna().any() or (df[TARGET] < 0).any():
        raise DataValidationError(
            "La cible total_amount doit être renseignée et positive"
        )
    df = df[df[TARGET] <= MAX_TRAIN_AMOUNT]
    if len(df) < min_rows:
        raise DataValidationError(
            f"Pas assez de lignes pour entraîner : {len(df)} < {min_rows}"
        )
    return df


def validate_inference_input(df):
    """Contrôle les données envoyées au modèle pour une prédiction.

    Parameters
    ----------
    df : pandas.DataFrame
        Une ou plusieurs courses à estimer (sans la cible).

    Returns
    -------
    pandas.DataFrame
        Les données, avec ``pickup_datetime`` converti en date/heure.

    Raises
    ------
    DataValidationError
        Si le contrat n'est pas respecté.
    """
    _check_columns(df, INFERENCE_COLUMNS)
    df = df.copy()
    try:
        df["pickup_datetime"] = pd.to_datetime(df["pickup_datetime"])
    except (ValueError, TypeError) as exc:
        raise DataValidationError(
            f"pickup_datetime illisible : {exc}"
        ) from exc
    _check_domains(df)
    return df
