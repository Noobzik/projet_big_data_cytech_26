"""Données de test : de fausses courses valides, générées sans RustFS."""

import numpy as np
import pandas as pd
import pytest


def make_courses(n=400, seed=0):
    """Génère des courses valides avec un prix réaliste.

    Parameters
    ----------
    n : int, optional
        Nombre de courses.
    seed : int, optional
        Graine du générateur aléatoire.

    Returns
    -------
    pandas.DataFrame
        Colonnes d'entrée, ``fare_amount`` et ``total_amount``.
    """
    rng = np.random.default_rng(seed)
    distance = rng.uniform(0.3, 25.0, n).round(2)
    pickup = pd.Timestamp("2025-01-01") + pd.to_timedelta(
        rng.integers(0, 59 * 24 * 60, n), unit="min"
    )
    passengers = rng.integers(1, 5, n).astype("float64")
    passengers[::25] = np.nan
    fare = (3.0 + 2.8 * distance + rng.normal(0, 1.5, n)).clip(min=3.0)
    df = pd.DataFrame({
        "tpep_pickup_datetime": pickup,
        "VendorID": rng.choice([1, 2], n),
        "RatecodeID": rng.choice([1, 1, 1, 2, 99], n),
        "payment_type": rng.choice([1, 2, 0], n),
        "PULocationID": rng.integers(1, 266, n),
        "DOLocationID": rng.integers(1, 266, n),
        "passenger_count": passengers,
        "trip_distance": distance,
        "fare_amount": fare.round(2),
    })
    df["total_amount"] = (df["fare_amount"] * 1.25 + 2.5).round(2)
    return df


@pytest.fixture
def courses():
    """Fournit un jeu de courses valides.

    Returns
    -------
    pandas.DataFrame
        Résultat de ``make_courses()``.
    """
    return make_courses()


@pytest.fixture
def one_course():
    """Fournit une course valide unique, comme à l'inférence.

    Returns
    -------
    pandas.DataFrame
        Une ligne, sans colonne cible.
    """
    return pd.DataFrame([{
        "tpep_pickup_datetime": "2025-02-14 18:30",
        "VendorID": 2,
        "RatecodeID": 1,
        "payment_type": 1,
        "PULocationID": 161,
        "DOLocationID": 236,
        "passenger_count": 1,
        "trip_distance": 2.4,
    }])
