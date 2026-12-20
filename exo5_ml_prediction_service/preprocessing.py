"""Contrôles des données et périmètre du modèle tarifaire."""

import numpy as np
import pandas as pd

from data_loader import FEATURE_COLUMNS, TRAIN_COLUMNS, TARGET

# Hypothèses métier du modèle, pas des paramètres de déploiement.
MAX_DISTANCE = 100.0  # miles
MAX_PASSENGERS = 8
TRAIN_FRACTION = 0.8


def _validate_frame(frame, columns):
    """Contrôle les colonnes, types et valeurs du contrat ML.

    Parameters
    ----------
    frame : pandas.DataFrame
        Données à contrôler.
    columns : tuple of str
        Colonnes requises, avec ou sans cible.

    Raises
    ------
    ValueError
        Si une colonne, un type ou une valeur obligatoire est invalide.
    """
    missing = set(columns) - set(frame.columns)
    if missing:
        raise ValueError("Colonnes manquantes : " + ", ".join(sorted(missing)))
    if frame.empty:
        raise ValueError("Dataset vide")
    if frame.loc[:, list(columns)].isna().any().any():
        raise ValueError("Valeurs nulles dans les colonnes ML")
    if not pd.api.types.is_datetime64_any_dtype(frame["tpep_pickup_datetime"]):
        raise ValueError("Horodatage de prise en charge invalide")
    numeric = ("trip_distance", "passenger_count", "PULocationID",
               "DOLocationID") + ((TARGET,) if TARGET in columns else ())
    for name in numeric:
        series = frame[name]
        if (not pd.api.types.is_numeric_dtype(series)
                or pd.api.types.is_bool_dtype(series)
                or pd.api.types.is_complex_dtype(series)):
            raise ValueError(f"Type numérique attendu : {name}")
        if not np.isfinite(series.to_numpy(dtype=float)).all():
            raise ValueError(f"Valeur non finie : {name}")
    if (frame["trip_distance"] <= 0).any():
        raise ValueError("Distance non positive")
    if TARGET in columns and (frame[TARGET] < 0).any():
        raise ValueError("Montant total négatif")
    for name in ("passenger_count", "PULocationID", "DOLocationID"):
        values = frame[name]
        if ((values < 1) | (values % 1 != 0)).any():
            raise ValueError(f"Entier positif attendu : {name}")
        if name != "passenger_count" and (values > 265).any():
            raise ValueError(f"Zone TLC hors limites : {name}")


def validate_training_frame(frame):
    """Contrôle les données d'entraînement avant le filtrage métier.

    Parameters
    ----------
    frame : pandas.DataFrame
        Caractéristiques et cible issues du dataset propre.

    Raises
    ------
    ValueError
        Si les données ne respectent pas le contrat ML.
    """
    _validate_frame(frame, TRAIN_COLUMNS)


def validate_prediction_frame(frame):
    """Contrôle les entrées d'inférence sans exiger la cible.

    Parameters
    ----------
    frame : pandas.DataFrame
        Caractéristiques de la course, sans montant réel.

    Raises
    ------
    ValueError
        Si le contrat ou le périmètre de prédiction est violé.
    """
    _validate_frame(frame, FEATURE_COLUMNS)
    if frame["tpep_pickup_datetime"].dt.tz is not None:
        raise ValueError("Date locale NYC attendue, sans fuseau horaire")
    if (frame["trip_distance"] > MAX_DISTANCE).any():
        raise ValueError("Distance hors périmètre : maximum 100 miles")
    if (frame["passenger_count"] > MAX_PASSENGERS).any():
        raise ValueError("Passagers hors périmètre : maximum 8")


def filter_scope(frame):
    """Sélectionne les courses du périmètre de prédiction.

    Parameters
    ----------
    frame : pandas.DataFrame
        Données d'entraînement brutes provenant de nyc-clean.

    Returns
    -------
    pandas.DataFrame
        Courses de distance <= 100 miles et de 1 à 8 passagers.
    """
    validate_training_frame(frame)
    mask = ((frame["trip_distance"] <= MAX_DISTANCE)
            & (frame["passenger_count"] <= MAX_PASSENGERS))
    result = frame.loc[mask, list(TRAIN_COLUMNS)].copy()
    if result.empty:
        raise ValueError("Aucune course dans le périmètre du modèle")
    return result


def temporal_split(frame, fraction=TRAIN_FRACTION):
    """Sépare les jours anciens des jours récents sans fuite temporelle.

    Parameters
    ----------
    frame : pandas.DataFrame
        Courses du périmètre du modèle.
    fraction : float
        Fraction des jours distincts réservée à l'entraînement.

    Returns
    -------
    tuple of pandas.DataFrame and pandas.Timestamp
        Train, test et premier jour de test.
    """
    if not 0 < fraction < 1:
        raise ValueError("Fraction attendue entre 0 et 1")
    days = frame["tpep_pickup_datetime"].dt.normalize()
    unique = days.drop_duplicates().sort_values().reset_index(drop=True)
    if len(unique) < 2:
        raise ValueError("Au moins deux jours distincts sont nécessaires")
    index = min(max(int(len(unique) * fraction), 1), len(unique) - 1)
    cutoff = unique.iloc[index]
    return frame.loc[days < cutoff], frame.loc[days >= cutoff], cutoff
