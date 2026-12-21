"""Jeux de données factices partagés par les tests."""

import numpy as np
import pandas as pd
import pytest


@pytest.fixture
def trips():
    """Génère des courses valides, au format du parquet nettoyé.

    Returns
    -------
    pandas.DataFrame
        2 000 courses dont le prix dépend linéairement de la distance.
    """
    rng = np.random.default_rng(0)
    n = 2000
    distance = rng.uniform(0.5, 20, n)
    return pd.DataFrame(
        {
            "vendor_id": rng.choice([1, 2], n),
            "pickup_datetime": pd.Timestamp("2025-01-01")
            + pd.to_timedelta(rng.integers(0, 31 * 24 * 60, n), unit="min"),
            "passenger_count": rng.choice([1, 2, 3, np.nan], n),
            "trip_distance": distance,
            "rate_code_id": rng.choice([1, 2, 99], n),
            "pu_location_id": rng.integers(1, 266, n),
            "do_location_id": rng.integers(1, 266, n),
            "payment_type": rng.choice([1, 2], n),
            "total_amount": 5 + 4 * distance + rng.normal(0, 1, n).clip(-4, 4),
        }
    )


@pytest.fixture
def one_trip():
    """Une demande d'estimation telle qu'envoyée au service.

    Returns
    -------
    pandas.DataFrame
        Une course JFK -> Upper East Side, sans la cible.
    """
    return pd.DataFrame(
        [
            {
                "vendor_id": 2,
                "pickup_datetime": "2025-03-14 18:30",
                "passenger_count": 1,
                "trip_distance": 17.5,
                "rate_code_id": 2,
                "pu_location_id": 132,
                "do_location_id": 236,
                "payment_type": 1,
            }
        ]
    )
