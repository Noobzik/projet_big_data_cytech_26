"""Contrat des données d'entrée du modèle, à l'entraînement et à l'inférence.

Les bornes reprennent celles de la validation de l'Ex 2
(``exo2_data_ingestion/.../Validation.scala``, d'après le contrat de la TLC).
Le modèle y ajoute son périmètre, une distance et un prix strictement
positifs.
"""
import pandas as pd

ZONE_IDS = range(1, 266)
VENDOR_IDS = (1, 2, 6, 7)
RATE_CODES = (1, 2, 3, 4, 5, 6, 99)
PAYMENT_TYPES = tuple(range(0, 7))
MAX_DISTANCE_MILES = 100.0
MAX_PASSENGERS = 9
MAX_AMOUNT = 1000.0

INPUT_COLUMNS = [
    "tpep_pickup_datetime", "PULocationID", "DOLocationID", "trip_distance",
    "passenger_count", "VendorID", "RatecodeID", "payment_type",
]
"""Colonnes lues pour construire les variables du modèle."""

TARGET = "total_amount"
"""La cible : le prix payé, pourboire par carte compris."""


class InputDataError(ValueError):
    """Données d'entrée hors du contrat du modèle."""


def check_inputs(frame, require_target=False):
    """Liste les écarts des données au contrat du modèle.

    Le nombre de passagers et le code tarifaire peuvent manquer, comme dans
    les courses Flex Fare (``payment_type`` = 0).

    Parameters
    ----------
    frame : pandas.DataFrame
        Les courses, une par ligne, avec au moins les colonnes
        ``INPUT_COLUMNS``.
    require_target : bool, default False
        Vérifier aussi la cible ``total_amount`` (à l'entraînement).

    Returns
    -------
    list of str
        Un message par règle non respectée, avec le nombre de lignes en
        cause ; une liste vide si les données respectent le contrat.
    """
    missing = [column for column in INPUT_COLUMNS if column not in frame]
    if require_target and TARGET not in frame:
        missing.append(TARGET)
    if missing:
        return [f"colonnes absentes : {', '.join(missing)}"]
    if frame.empty:
        return ["aucune ligne"]

    pickup = pd.to_datetime(frame["tpep_pickup_datetime"], errors="coerce")
    distance = pd.to_numeric(frame["trip_distance"], errors="coerce")
    passengers = pd.to_numeric(frame["passenger_count"], errors="coerce")
    rate_code = pd.to_numeric(frame["RatecodeID"], errors="coerce")
    checks = {
        "date de prise en charge absente ou illisible": pickup.isna(),
        "zone de départ hors de 1 à 265":
            ~frame["PULocationID"].isin(ZONE_IDS),
        "zone d'arrivée hors de 1 à 265":
            ~frame["DOLocationID"].isin(ZONE_IDS),
        "distance absente, nulle, négative ou de plus de 100 miles":
            ~distance.between(0, MAX_DISTANCE_MILES, inclusive="right"),
        "nombre de passagers hors de 0 à 9":
            passengers.notna() & ~passengers.between(0, MAX_PASSENGERS),
        "fournisseur (VendorID) hors contrat":
            ~frame["VendorID"].isin(VENDOR_IDS),
        "code tarifaire (RatecodeID) hors contrat":
            rate_code.notna() & ~rate_code.isin(RATE_CODES),
        "mode de paiement hors de 0 à 6":
            ~frame["payment_type"].isin(PAYMENT_TYPES),
    }
    if require_target:
        target = pd.to_numeric(frame[TARGET], errors="coerce")
        checks["prix payé absent, nul, négatif ou de plus de 1 000 $"] = (
            ~target.between(0, MAX_AMOUNT, inclusive="right"))
    return [f"{message} ({int(mask.sum())} ligne(s))"
            for message, mask in checks.items() if mask.any()]


def validate_inputs(frame, require_target=False):
    """Vérifie les données d'entrée et lève une erreur au moindre écart.

    Parameters
    ----------
    frame : pandas.DataFrame
        Les courses à vérifier.
    require_target : bool, default False
        Vérifier aussi la cible ``total_amount``.

    Raises
    ------
    InputDataError
        Si une règle de ``check_inputs`` n'est pas respectée ; le message
        les liste toutes.
    """
    problems = check_inputs(frame, require_target)
    if problems:
        raise InputDataError("données hors contrat : " + " ; ".join(problems))


def in_scope(frame):
    """Masque des courses du périmètre du modèle (distance et prix > 0).

    Parameters
    ----------
    frame : pandas.DataFrame
        Des courses, avec ``trip_distance`` et, si elle est là, la cible
        ``total_amount``.

    Returns
    -------
    pandas.Series of bool
        Vrai pour une distance dans ]0, 100] miles et, si la cible est
        là, un prix dans ]0, 1 000] $.
    """
    distance = pd.to_numeric(frame["trip_distance"], errors="coerce")
    mask = distance.between(0, MAX_DISTANCE_MILES, inclusive="right")
    if TARGET in frame:
        target = pd.to_numeric(frame[TARGET], errors="coerce")
        mask &= target.between(0, MAX_AMOUNT, inclusive="right")
    return mask
