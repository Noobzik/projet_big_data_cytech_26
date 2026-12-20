"""Données de test, des courses fabriquées sans accès à RustFS.

Le prix suit une règle connue (prise en charge, prix au mille, forfait JFK,
pourboire par carte, supplément aéroport, bruit), qu'un modèle qui apprend
bien doit retrouver.
"""
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from pyarrow import fs

from taxi_fare import data
from taxi_fare.config import Config
from taxi_fare.features import load_zone_lookup
from taxi_fare.model import train

ZONES_USED = np.array([132, 138, 161, 162, 230, 236, 237, 48, 79, 68])
LAKE_MONTHS = [(2026, 8), (2026, 9), (2026, 10)]
LAKE_ROWS_PER_MONTH = 1500
LAKE_ZERO_DISTANCE_ROWS = 5
"""Courses de distance nulle glissées dans chaque mois du lac local."""


def make_trips(rows, seed=0, year=2026, month=9):
    """Fabrique des courses réalistes dont le prix suit une règle connue.

    Parameters
    ----------
    rows : int
        Nombre de courses.
    seed : int, default 0
        Graine du tirage.
    year : int, default 2026
        Année de prise en charge.
    month : int, default 9
        Mois de prise en charge.

    Returns
    -------
    pandas.DataFrame
        Les courses, avec les colonnes du contrat et ``total_amount``.
    """
    rng = np.random.default_rng(seed)
    pickup_zone = rng.choice(ZONES_USED, rows)
    dropoff_zone = rng.choice(ZONES_USED, rows)
    distance = np.round(rng.gamma(2.0, 1.7, rows) + 0.1, 2)
    pickup = pd.to_datetime(pd.DataFrame({
        "year": year, "month": month, "day": rng.integers(1, 29, rows),
        "hour": rng.integers(0, 24, rows),
        "minute": rng.integers(0, 60, rows)}))
    payment = rng.choice([0, 1, 2], rows, p=[0.3, 0.6, 0.1])
    flex = payment == 0
    jfk_flat = (pickup_zone == 132) & (rng.random(rows) < 0.5) & ~flex
    rate_code = np.where(flex, np.nan, np.where(jfk_flat, 2.0, 1.0))
    fare = np.where(jfk_flat, 70.0, 3.0 + 2.8 * distance)
    tip = np.where(payment == 1, 0.2 * fare, 0.0)
    airport_fee = np.where(pickup_zone == 132, 1.75, 0.0)
    total = fare + tip + airport_fee + 4.0 + rng.normal(0, 1.0, rows)
    return pd.DataFrame({
        "tpep_pickup_datetime": pickup,
        "PULocationID": pickup_zone.astype("int32"),
        "DOLocationID": dropoff_zone.astype("int32"),
        "trip_distance": distance,
        "passenger_count": np.where(flex, np.nan,
                                    rng.integers(1, 4, rows)),
        "VendorID": np.where(flex, 2, rng.choice([1, 2], rows)).astype(
            "int32"),
        "RatecodeID": rate_code,
        "payment_type": payment.astype("int32"),
        "total_amount": np.round(total, 2).clip(1.0),
    })


def valid_trip(**changes):
    """Une course conforme au contrat, en dictionnaire, modifiable.

    Parameters
    ----------
    **changes
        Les valeurs à remplacer.

    Returns
    -------
    dict
        La course.
    """
    trip = {"tpep_pickup_datetime": "2026-12-14 08:30:00",
            "PULocationID": 161, "DOLocationID": 237, "trip_distance": 3.2,
            "passenger_count": 1, "VendorID": 2, "RatecodeID": 1,
            "payment_type": 1}
    trip.update(changes)
    return trip


@pytest.fixture(scope="session")
def zones():
    """La table des zones de la TLC (references/taxi_zone_lookup.csv)."""
    return load_zone_lookup(Config.from_env({}).zone_lookup_path)


@pytest.fixture(scope="session")
def train_trips():
    """Courses d'entraînement fabriquées."""
    return make_trips(4000, seed=0)


@pytest.fixture(scope="session")
def test_trips():
    """Courses de test fabriquées, distinctes de l'entraînement."""
    return make_trips(1500, seed=1)


@pytest.fixture(scope="session")
def fare_model(train_trips, zones):
    """Modèle entraîné une seule fois pour toute la série de tests."""
    return train(train_trips, zones, max_iter=100)


@pytest.fixture(scope="session")
def local_lake(tmp_path_factory):
    """Un Data Lake local de trois mois, partitionné comme RustFS.

    Mêmes chemins que la zone propre de l'Ex 2,
    ``nyc-datalake/nyc_clean/year=AAAA/month=M/``.
    """
    root = tmp_path_factory.mktemp("lake")
    frames = []
    for index, (year, month) in enumerate(LAKE_MONTHS):
        trips = make_trips(LAKE_ROWS_PER_MONTH, seed=10 + index, year=year,
                           month=month)
        trips.loc[:LAKE_ZERO_DISTANCE_ROWS - 1, "trip_distance"] = 0.0
        frames.append(trips.assign(year=year, month=month))
    table = pa.Table.from_pandas(pd.concat(frames, ignore_index=True),
                                 preserve_index=False)
    pq.write_to_dataset(table, str(root / "nyc-datalake" / "nyc_clean"),
                        partition_cols=["year", "month"])
    return fs.SubTreeFileSystem(str(root), fs.LocalFileSystem())


@pytest.fixture
def lake_dataset(local_lake, monkeypatch):
    """Fait lire aux scripts le Data Lake local au lieu de RustFS."""
    original = data.clean_dataset

    def local_dataset(config, filesystem=None):
        return original(config, filesystem=local_lake)

    monkeypatch.setattr(data, "clean_dataset", local_dataset)
    return local_dataset(Config.from_env({}))
