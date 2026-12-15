"""Cible, nettoyage de l'entraînement et variables explicatives.

Chaîne commune à l'entraînement et à l'inférence ::

    courses nyc_clean ──compute_target / clean_training_rows──┐
                                                              ▼
    to_requests (ce qu'on sait à la réservation) ──► build_features ──► X

``predict.py`` reçoit directement des requêtes (``TripRequestSchema``) et
appelle le même :func:`build_features` : aucune variable ne peut dépendre
d'une information postérieure à la course.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import pandas as pd

from taxi_fare.config import REPO_ROOT
from taxi_fare.schema import TripRequestSchema

TARGET = "prix"
"""Prix payé hors pourboire : ``total_amount - tip_amount``."""

ZONE_LOOKUP_PATH = REPO_ROOT / "references" / "taxi_zone_lookup.csv"

AIRPORT_ZONES = {1: "EWR", 132: "JFK", 138: "LGA"}
"""Zones TLC des aéroports (Newark, JFK, LaGuardia)."""

AIRPORT_FEE_ZONES = frozenset({132, 138})
"""Départs soumis à ``airport_fee`` : JFK et LaGuardia (pas Newark)."""

CBD_START = pd.Timestamp("2025-01-05")
"""Entrée en vigueur du péage urbain de Manhattan."""

CBD_ZONES = frozenset({
    4, 12, 13, 45, 48, 50, 68, 79, 87, 88, 90, 100, 107, 113, 114, 125,
    137, 144, 148, 158, 161, 162, 163, 164, 170, 186, 209, 211, 224, 229,
    230, 231, 232, 233, 234, 246, 249, 261,
})
"""Zones TLC dans la zone de péage urbain (Manhattan au sud de la 60ᵉ rue).

Déduites des données de janvier-février 2025 (après le 5 janvier) : dans
ces zones, 91 à 100 % des courses qui y commencent et y finissent paient
``cbd_congestion_fee``, contre moins de 2 % au nord de la 60ᵉ rue. Battery
Park (12, 70 % sur 10 courses) est ajoutée car elle est géographiquement
dans la zone. Les zones coupées par la 60ᵉ rue (43, 140, 141, 142, 143,
237 : 14 à 42 %) restent hors de la liste ; le modèle les distingue par
leur identifiant. Mars 2025, réservé au test, n'a pas servi.
"""

# Seuils de nettoyage de l'entraînement, tirés de l'EDA
# (notebooks/1.0-hj-eda.py, section 4) : 0,36 % des courses.
MAX_PRICE = 500.0
MAX_DISTANCE = 100.0
MIN_DURATION_MIN = 1.0
MAX_DURATION_MIN = 180.0
MAX_SPEED_MPH = 80.0

NUMERIC_FEATURES = ("trip_distance", "passenger_count", "hour",
                    "day_of_week")
"""Variables numériques (``passenger_count`` : NaN si inconnu)."""

CATEGORICAL_FEATURES = ("pu_location_id", "do_location_id", "pu_borough",
                        "do_borough", "ratecode_id", "vendor_id")
"""Variables catégorielles (codes et noms de quartier)."""

BOOLEAN_FEATURES = ("flex_fare", "is_weekend", "is_peak_hour",
                    "is_overnight", "pu_airport_fee", "do_jfk", "do_lga",
                    "do_ewr", "cbd_trip")
"""Indicateurs 0/1."""

FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES + BOOLEAN_FEATURES
"""Toutes les colonnes produites par :func:`build_features`, dans l'ordre."""


def compute_target(trips: pd.DataFrame) -> pd.Series:
    """Calcule la cible : montant total hors pourboire.

    Parameters
    ----------
    trips : pandas.DataFrame
        Courses avec ``total_amount`` et ``tip_amount``.

    Returns
    -------
    pandas.Series
        Prix hors pourboire, nommé ``prix``.
    """
    return (trips["total_amount"] - trips["tip_amount"]).rename(TARGET)


def training_rules(trips: pd.DataFrame) -> pd.DataFrame:
    """Évalue les règles de nettoyage de l'entraînement, ligne par ligne.

    Les règles sur la durée et la vitesse utilisent l'heure de dépose :
    elles servent uniquement à écarter des lignes d'entraînement
    aberrantes, jamais de variable au modèle.

    Parameters
    ----------
    trips : pandas.DataFrame
        Courses de ``nyc_clean``.

    Returns
    -------
    pandas.DataFrame
        Une colonne booléenne par règle, vraie si la ligne est **rejetée**.
    """
    price = compute_target(trips)
    duration = (
        trips["dropoff_datetime"] - trips["pickup_datetime"]
    ).dt.total_seconds() / 60
    speed = trips["trip_distance"] / (duration / 60)
    return pd.DataFrame({
        "prix_nul": price <= 0,
        "prix_trop_eleve": price > MAX_PRICE,
        "distance_trop_longue": trips["trip_distance"] > MAX_DISTANCE,
        "duree_trop_courte": duration < MIN_DURATION_MIN,
        "duree_trop_longue": duration > MAX_DURATION_MIN,
        "vitesse_impossible": speed > MAX_SPEED_MPH,
    })


def clean_training_rows(trips: pd.DataFrame) -> pd.DataFrame:
    """Retire les courses aberrantes de l'entraînement.

    Parameters
    ----------
    trips : pandas.DataFrame
        Courses de ``nyc_clean``.

    Returns
    -------
    pandas.DataFrame
        Les courses qui ne déclenchent aucune règle de
        :func:`training_rules`.
    """
    rejected = training_rules(trips).any(axis=1)
    return trips.loc[~rejected]


def to_requests(trips: pd.DataFrame) -> pd.DataFrame:
    """Réduit des courses à ce que l'on sait au moment de la réservation.

    Parameters
    ----------
    trips : pandas.DataFrame
        Courses de ``nyc_clean``.

    Returns
    -------
    pandas.DataFrame
        Requêtes au format :class:`~taxi_fare.schema.TripRequestSchema` ;
        ``flex_fare`` vaut vrai pour ``payment_type = 0``.
    """
    columns = [c for c in TripRequestSchema.to_schema().columns
               if c != "flex_fare"]
    requests = trips[columns].copy()
    requests["flex_fare"] = trips["payment_type"].eq(0).astype(bool)
    return requests


@lru_cache(maxsize=4)
def load_boroughs(path: Path = ZONE_LOOKUP_PATH) -> pd.Series:
    """Lit le quartier (borough) de chaque zone TLC.

    Parameters
    ----------
    path : pathlib.Path, optional
        Fichier ``taxi_zone_lookup.csv`` du dépôt (dossier ``references``).

    Returns
    -------
    pandas.Series
        Quartier indexé par ``LocationID`` ; « Unknown » si absent.
    """
    lookup = pd.read_csv(path, usecols=["LocationID", "Borough"])
    return (lookup.set_index("LocationID")["Borough"]
            .fillna("Unknown").astype(str))


def build_features(requests: pd.DataFrame) -> pd.DataFrame:
    """Construit les variables explicatives à partir de requêtes.

    Parameters
    ----------
    requests : pandas.DataFrame
        Requêtes au format :class:`~taxi_fare.schema.TripRequestSchema`
        (validées et typées ici).

    Returns
    -------
    pandas.DataFrame
        Colonnes :data:`FEATURES`, même index que ``requests``.
    """
    req = TripRequestSchema.validate(requests)
    pickup = req["pickup_datetime"]
    hour = pickup.dt.hour
    day = pickup.dt.day_of_week
    weekday = day < 5
    boroughs = load_boroughs()
    pu, do = req["pu_location_id"], req["do_location_id"]
    passengers = req["passenger_count"].astype("Float64")
    in_cbd = pu.isin(CBD_ZONES) | do.isin(CBD_ZONES)

    features = pd.DataFrame(
        {
            "trip_distance": req["trip_distance"].astype(float),
            # 0 passager = saisie oubliée : traité comme inconnu
            "passenger_count": passengers.mask(passengers == 0)
            .astype(float),
            "hour": hour.astype(int),
            "day_of_week": day.astype(int),
            "pu_location_id": pu.astype(int),
            "do_location_id": do.astype(int),
            "pu_borough": pu.map(boroughs).fillna("Unknown").astype(str),
            "do_borough": do.map(boroughs).fillna("Unknown").astype(str),
            "ratecode_id": req["ratecode_id"].astype(int),
            "vendor_id": req["vendor_id"].astype(int),
            "flex_fare": req["flex_fare"].astype(int),
            "is_weekend": (~weekday).astype(int),
            # supplément de pointe TLC : 16 h-20 h en semaine
            "is_peak_hour": (weekday & hour.between(16, 19)).astype(int),
            # supplément de nuit TLC : 20 h-6 h
            "is_overnight": ((hour >= 20) | (hour < 6)).astype(int),
            "pu_airport_fee": pu.isin(AIRPORT_FEE_ZONES).astype(int),
            "do_jfk": (do == 132).astype(int),
            "do_lga": (do == 138).astype(int),
            "do_ewr": (do == 1).astype(int),
            "cbd_trip": (in_cbd & (pickup >= CBD_START)).astype(int),
        },
        index=req.index,
    )
    return features.loc[:, list(FEATURES)]


def make_training_set(
    trips: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.Series]:
    """Prépare ``X`` et ``y`` à partir de courses de ``nyc_clean``.

    Parameters
    ----------
    trips : pandas.DataFrame
        Courses de ``nyc_clean`` (par exemple :func:`load_clean_trips`).

    Returns
    -------
    X : pandas.DataFrame
        Variables explicatives (:data:`FEATURES`).
    y : pandas.Series
        Cible ``prix`` alignée sur ``X``.
    """
    kept = clean_training_rows(trips)
    return build_features(to_requests(kept)), compute_target(kept)
