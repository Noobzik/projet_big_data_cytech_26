"""Small synthetic trips shared by the tests (no data lake needed)."""

import numpy as np
import pandas as pd
import pytest

from taxi_fare import data


def make_trips(n=400, seed=0, month="2024-02"):
    """Build ``n`` fake trips with the columns of nyc-clean.

    The price grows with the distance, so models have something to learn.

    Parameters
    ----------
    n : int, optional
        Number of trips.
    seed : int, optional
        Random seed.
    month : str, optional
        Month of the pickups, ``YYYY-MM``.

    Returns
    -------
    pandas.DataFrame
        Trips with the columns of ``config.SOURCE_COLUMNS``.
    """
    rng = np.random.default_rng(seed)
    pickup = pd.Timestamp(f"{month}-01") + pd.to_timedelta(
        rng.integers(0, 28 * 24 * 60, n), unit="min")
    distance = rng.uniform(0.5, 15, n).round(2)
    duration = pd.to_timedelta((distance * 4 + rng.uniform(1, 10, n)).round(), unit="min")
    fare = (3 + 2.5 * distance).round(2)
    tip = np.where(rng.random(n) < 0.7, (fare * 0.2).round(2), 0.0)
    return pd.DataFrame({
        "vendor_id": rng.choice([1, 2], n).astype("int32"),
        "pickup_datetime": pickup,
        "dropoff_datetime": pickup + duration,
        "passenger_count": pd.array(rng.choice([1, 2, 3, None], n), dtype="Int32"),
        "trip_distance": distance,
        "rate_code_id": rng.choice([1, 1, 1, 2, 99], n).astype("int32"),
        "pickup_location_id": rng.choice([132, 161, 236, 237], n).astype("int32"),
        "dropoff_location_id": rng.choice([132, 161, 236, 237], n).astype("int32"),
        "payment_type_id": rng.choice([1, 2, 3], n).astype("int32"),
        "tip_amount": tip,
        "total_amount": (fare + 3.5 + tip).round(2),
    })


@pytest.fixture
def raw_trips():
    """Fake trips as read from nyc-clean."""
    return make_trips()


@pytest.fixture
def trips(raw_trips):
    """Fake trips with the target, filtered as for training."""
    return data.apply_filters(data.add_target(raw_trips), data.FilterConfig())


@pytest.fixture
def request_rows():
    """Two valid rides to price."""
    return pd.DataFrame({
        "pickup_location_id": [132, 236],
        "dropoff_location_id": [236, 161],
        "pickup_datetime": ["2024-04-10 08:30", "2024-04-13 23:15"],
        "passenger_count": [1, None],
        "rate_code_id": [2, 1],
        "vendor_id": [2, 1],
    })
