"""Données de test communes : un petit ``nyc_clean`` local partitionné."""

from datetime import datetime

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from taxi_fare.loader import CONTRACT_COLUMNS

_INT_COLUMNS = {
    "vendor_id", "passenger_count", "ratecode_id", "pu_location_id",
    "do_location_id", "payment_type",
}


def make_trip(**overrides):
    """Construit une course valide, modifiable champ par champ.

    Parameters
    ----------
    **overrides
        Valeurs à remplacer dans la course par défaut.

    Returns
    -------
    dict
        Une course au format du contrat de données.
    """
    trip = {
        "vendor_id": 2,
        "pickup_datetime": datetime(2025, 1, 10, 8, 0),
        "dropoff_datetime": datetime(2025, 1, 10, 8, 20),
        "passenger_count": 1,
        "trip_distance": 3.2,
        "ratecode_id": 1,
        "store_and_fwd_flag": "N",
        "pu_location_id": 161,
        "do_location_id": 237,
        "payment_type": 1,
        "fare_amount": 17.0,
        "extra": 0.0,
        "mta_tax": 0.5,
        "tip_amount": 3.0,
        "tolls_amount": 0.0,
        "improvement_surcharge": 1.0,
        "total_amount": 25.25,
        "congestion_surcharge": 2.5,
        "airport_fee": 0.0,
        "cbd_congestion_fee": 0.75,
    }
    trip.update(overrides)
    return trip


def trips_table(trips):
    """Convertit des courses en table pyarrow aux types du contrat.

    Parameters
    ----------
    trips : list of dict
        Courses construites avec :func:`make_trip`.

    Returns
    -------
    pyarrow.Table
        Table aux types de ``nyc_clean`` (entiers int32, dates en µs).
    """
    fields = []
    for name in CONTRACT_COLUMNS:
        if name in _INT_COLUMNS:
            fields.append(pa.field(name, pa.int32()))
        elif name.endswith("datetime"):
            fields.append(pa.field(name, pa.timestamp("us")))
        elif name == "store_and_fwd_flag":
            fields.append(pa.field(name, pa.string()))
        else:
            fields.append(pa.field(name, pa.float64()))
    return pa.Table.from_pylist(trips, schema=pa.schema(fields))


@pytest.fixture
def local_clean(tmp_path):
    """Écrit un ``nyc_clean`` miniature : 2024-12 (10 courses), 2025-01 (30).

    Parameters
    ----------
    tmp_path : pathlib.Path
        Dossier temporaire fourni par pytest.

    Returns
    -------
    pathlib.Path
        Racine du jeu partitionné ``year=AAAA/month=M``.
    """
    root = tmp_path / "nyc_clean"
    months = {(2024, 12): 10, (2025, 1): 30}
    for (year, month), count in months.items():
        trips = [
            make_trip(
                pickup_datetime=datetime(year, month, 1 + i % 28, 9, 0),
                dropoff_datetime=datetime(year, month, 1 + i % 28, 9, 30),
                passenger_count=None if i % 5 == 0 else 1,
            )
            for i in range(count)
        ]
        folder = root / f"year={year}" / f"month={month}"
        folder.mkdir(parents=True)
        pq.write_table(trips_table(trips), folder / "part-0.parquet")
    return root
