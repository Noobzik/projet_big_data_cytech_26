"""Contrôle des données en entrée, à l'entraînement comme à l'inférence.

Les règles reprennent le dictionnaire de données TLC et les règles de
nettoyage de l'exercice 2. Une donnée invalide lève une ``ValueError``
qui liste toutes les anomalies trouvées, au lieu de produire en
silence un modèle ou une prédiction faux.
"""

import numpy as np
import pandas as pd

from taxi_ml import config


def check_columns(df, required):
    """Vérifie que toutes les colonnes nécessaires sont présentes.

    Parameters
    ----------
    df : pandas.DataFrame
        Données à contrôler.
    required : iterable of str
        Noms des colonnes attendues.

    Returns
    -------
    list of str
        Messages d'erreur, vide si toutes les colonnes sont là.
    """
    missing = [c for c in required if c not in df.columns]
    if missing:
        return ["colonnes manquantes : " + ", ".join(missing)]
    return []


def _count_invalid(mask):
    """Compte les lignes invalides d'un masque booléen.

    Parameters
    ----------
    mask : pandas.Series of bool
        ``True`` pour les lignes valides.

    Returns
    -------
    int
        Nombre de lignes pour lesquelles le masque vaut ``False``.
    """
    return int((~mask).sum())


def check_feature_values(df):
    """Vérifie les valeurs des colonnes utilisées pour prédire.

    Parameters
    ----------
    df : pandas.DataFrame
        Données contenant les colonnes de ``config.INPUT_COLUMNS``.

    Returns
    -------
    list of str
        Un message par règle enfreinte, avec le nombre de lignes fautives.
    """
    errors = []
    pickup = pd.to_datetime(df["tpep_pickup_datetime"], errors="coerce")
    distance = pd.to_numeric(df["trip_distance"], errors="coerce")
    passengers = pd.to_numeric(df["passenger_count"], errors="coerce")
    rules = {
        "date de prise en charge absente ou illisible": pickup.notna(),
        "VendorID hors de {}".format(config.VALID_VENDORS):
            df["VendorID"].isin(config.VALID_VENDORS),
        "RatecodeID hors de {}".format(config.VALID_RATE_CODES):
            df["RatecodeID"].isin(config.VALID_RATE_CODES),
        "payment_type hors de {}".format(config.VALID_PAYMENT_TYPES):
            df["payment_type"].isin(config.VALID_PAYMENT_TYPES),
        "PULocationID hors de 1 à 265":
            df["PULocationID"].between(config.ZONE_MIN, config.ZONE_MAX),
        "DOLocationID hors de 1 à 265":
            df["DOLocationID"].between(config.ZONE_MIN, config.ZONE_MAX),
        # round(..., 2) : comme l'ex. 2, 0.004 mile deviendrait 0.00
        "trip_distance hors de ]0, 100] miles":
            (distance.round(2) > 0) & (distance <= config.MAX_DISTANCE_MILES),
        # Vide autorisé : l'ex. 2 remplace 0 passager par « inconnu »
        "passenger_count hors de 1 à 9 (vide autorisé)":
            passengers.isna()
            | passengers.between(1, config.MAX_PASSENGERS),
    }
    for message, valid in rules.items():
        n_bad = _count_invalid(valid.fillna(False))
        if n_bad:
            errors.append("{} : {} ligne(s)".format(message, n_bad))
    return errors


def check_target_values(df, target):
    """Vérifie la colonne cible utilisée pour l'entraînement.

    Parameters
    ----------
    df : pandas.DataFrame
        Données d'entraînement.
    target : str
        Nom de la colonne cible, l'une de ``config.TARGETS``.

    Returns
    -------
    list of str
        Messages d'erreur, vide si la cible est exploitable.
    """
    y = pd.to_numeric(df[target], errors="coerce")
    upper = config.MAX_TOTAL_AMOUNT
    if target == "total_amount":
        valid = (y > 0) & (y <= upper)
        rule = "]0, {:.0f}] $".format(upper)
    else:
        valid = (y >= 0) & (y <= upper)
        rule = "[0, {:.0f}] $".format(upper)
    valid = valid & np.isfinite(y)
    n_bad = _count_invalid(valid.fillna(False))
    if n_bad:
        return ["{} hors de {} : {} ligne(s)".format(target, rule, n_bad)]
    return []


def validate_training_data(df, target=config.DEFAULT_TARGET):
    """Contrôle les données d'entraînement avant de construire le modèle.

    Parameters
    ----------
    df : pandas.DataFrame
        Courses lues dans ``nyc_clean``.
    target : str, optional
        Colonne à prédire (par défaut ``total_amount``).

    Returns
    -------
    pandas.DataFrame
        Les mêmes données, inchangées, si elles sont valides.

    Raises
    ------
    ValueError
        Si la cible est inconnue, si les données sont vides ou si au
        moins une règle est enfreinte.
    """
    if target not in config.TARGETS:
        raise ValueError(
            "cible inconnue : {} (attendu : {})".format(target, config.TARGETS)
        )
    if df.empty:
        raise ValueError("données d'entraînement vides")
    errors = check_columns(df, config.INPUT_COLUMNS + (target,))
    if not errors:
        errors = check_feature_values(df) + check_target_values(df, target)
    if errors:
        raise ValueError(
            "données d'entraînement invalides :\n- " + "\n- ".join(errors)
        )
    return df


def validate_inference_input(df):
    """Contrôle les courses envoyées au modèle pour prédiction.

    Parameters
    ----------
    df : pandas.DataFrame
        Une ligne par course à estimer, avec les colonnes de
        ``config.INPUT_COLUMNS``.

    Returns
    -------
    pandas.DataFrame
        Les mêmes données, inchangées, si elles sont valides.

    Raises
    ------
    ValueError
        Si aucune course n'est fournie ou si au moins une règle est
        enfreinte.
    """
    if df.empty:
        raise ValueError("aucune course à prédire")
    errors = check_columns(df, config.INPUT_COLUMNS)
    if not errors:
        errors = check_feature_values(df)
    if errors:
        raise ValueError("entrée invalide :\n- " + "\n- ".join(errors))
    return df
