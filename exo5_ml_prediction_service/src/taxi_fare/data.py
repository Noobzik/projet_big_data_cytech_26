"""Loading the clean trips from the data lake, target, filters and sampling."""

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd
import pyarrow.dataset as ds
import pyarrow.fs as pafs

from taxi_fare import config


def parse_month(text):
    """Parse a month written as ``YYYY-MM``.

    Parameters
    ----------
    text : str
        Month, for example ``"2024-02"``.

    Returns
    -------
    tuple of int
        ``(year, month)``.

    Raises
    ------
    ValueError
        If the text is not a valid ``YYYY-MM`` month.
    """
    try:
        year_text, month_text = text.split("-")
        year, month = int(year_text), int(month_text)
    except ValueError:
        raise ValueError(f"invalid month {text!r}, expected YYYY-MM") from None
    if not 1 <= month <= 12:
        raise ValueError(f"invalid month {text!r}, month must be between 01 and 12")
    return year, month


def s3_filesystem():
    """Create the pyarrow filesystem of the RustFS data lake.

    Returns
    -------
    pyarrow.fs.S3FileSystem
        Filesystem pointing to the local RustFS service.
    """
    return pafs.S3FileSystem(
        access_key=config.S3_ACCESS_KEY,
        secret_key=config.S3_SECRET_KEY,
        endpoint_override=config.S3_ENDPOINT,
        scheme=config.S3_SCHEME,
    )


def read_month_from_lake(year, month):
    """Read one month of clean trips from ``nyc-clean`` (exercise 2, branch 1).

    Parameters
    ----------
    year : int
        Year of the month.
    month : int
        Month number (1-12).

    Returns
    -------
    pandas.DataFrame
        Trips of the month, with the columns of ``config.SOURCE_COLUMNS``.
    """
    dataset = ds.dataset(
        f"{config.CLEAN_BUCKET}/{config.CLEAN_PREFIX}",
        filesystem=s3_filesystem(),
        format="parquet",
        partitioning="hive",
    )
    month_filter = (ds.field("year") == year) & (ds.field("month") == month)
    table = dataset.to_table(columns=config.SOURCE_COLUMNS, filter=month_filter)
    return table.to_pandas()


def cache_path(year, month):
    """Return the local cache file of one month.

    Parameters
    ----------
    year : int
        Year of the month.
    month : int
        Month number (1-12).

    Returns
    -------
    pathlib.Path
        Parquet file in ``data/processed/exo5/``.
    """
    return config.CACHE_DIR / f"trips_{year:04d}-{month:02d}.parquet"


def load_month(year, month, refresh=False):
    """Load one month, from the local cache if present, otherwise from the data lake.

    Parameters
    ----------
    year : int
        Year of the month.
    month : int
        Month number (1-12).
    refresh : bool, optional
        Read the data lake again even if the month is cached (default False).

    Returns
    -------
    pandas.DataFrame
        Trips of the month.

    Raises
    ------
    ValueError
        If the month is not in the data lake.
    """
    path = cache_path(year, month)
    if path.exists() and not refresh:
        return pd.read_parquet(path)
    trips = read_month_from_lake(year, month)
    if trips.empty:
        raise ValueError(
            f"no trips for {year:04d}-{month:02d} in s3://{config.CLEAN_BUCKET}/"
            f"{config.CLEAN_PREFIX}/: run exercise 2 (ingest) for this month first"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    trips.to_parquet(path, index=False)
    return trips


def add_target(trips):
    """Add the target (price before tip) and the trip duration.

    Parameters
    ----------
    trips : pandas.DataFrame
        Trips with ``total_amount``, ``tip_amount`` and the pickup/dropoff times.

    Returns
    -------
    pandas.DataFrame
        Copy of ``trips`` with the ``price`` and ``duration_min`` columns.
    """
    trips = trips.copy()
    trips[config.TARGET] = trips["total_amount"] - trips["tip_amount"]
    duration = trips["dropoff_datetime"] - trips["pickup_datetime"]
    trips[config.DURATION] = duration.dt.total_seconds() / 60.0
    return trips


@dataclass
class FilterConfig:
    """Rules choosing the trips used to train and evaluate a model.

    The exercise 2 data is valid but still contains cancellations, zero-distance
    trips and unusual payment types (see the exo 2 README). They are removed here.

    Attributes
    ----------
    payment_types : tuple of int
        Payment types kept (1 card, 2 cash by default).
    max_price : float
        Highest price kept.
    """

    payment_types: tuple = config.DEFAULT_PAYMENT_TYPES
    max_price: float = config.DEFAULT_MAX_PRICE

    def to_dict(self):
        """Return the rules as a JSON-friendly dictionary.

        Returns
        -------
        dict
            Filter settings.
        """
        values = asdict(self)
        values["payment_types"] = list(self.payment_types)
        return values


def apply_filters(trips, rules):
    """Keep the trips usable to learn a price.

    Parameters
    ----------
    trips : pandas.DataFrame
        Trips with the target and the duration (see ``add_target``).
    rules : FilterConfig
        Filter settings.

    Returns
    -------
    pandas.DataFrame
        Kept trips, with a new index.
    """
    keep = (
        (trips[config.TARGET] > 0)
        & (trips[config.TARGET] <= rules.max_price)
        & (trips["trip_distance"] > 0)
        & (trips[config.DURATION] > 0)
        & trips["payment_type_id"].isin(rules.payment_types)
    )
    return trips.loc[keep].reset_index(drop=True)


def check_fraction(fraction):
    """Check a sampling fraction.

    Parameters
    ----------
    fraction : float
        Fraction of the trips kept.

    Raises
    ------
    ValueError
        If ``fraction`` is not in ]0, 1].
    """
    if not 0 < fraction <= 1:
        raise ValueError(f"sample fraction must be in ]0, 1], got {fraction}")


def split_month(trips, fraction=1.0, seed=config.DEFAULT_SEED, shares=None):
    """Split the trips of one month at random, then sample each part.

    The trips are shuffled once and cut into consecutive parts, and sampling keeps the
    beginning of each part. So a trip stays in the same part whatever the fraction: a test
    trip is never used for training, even when tuning on a smaller sample.

    Parameters
    ----------
    trips : pandas.DataFrame
        Filtered trips of one month.
    fraction : float, optional
        Fraction of each part kept (default 1, all).
    seed : int or list of int, optional
        Random seed.
    shares : dict, optional
        Share of each part, summing to 1 (default: ``config.SPLIT_SHARES``).

    Returns
    -------
    dict of str to pandas.DataFrame
        Trips of each part.
    """
    check_fraction(fraction)
    shares = shares or config.SPLIT_SHARES
    order = np.random.default_rng(seed).permutation(len(trips))
    parts, start, cumulated = {}, 0, 0.0
    for name, share in shares.items():
        cumulated += share
        end = round(len(trips) * cumulated)
        kept = start + round((end - start) * fraction)
        parts[name] = trips.iloc[order[start:kept]].reset_index(drop=True)
        start = end
    return parts


def prepare_splits(months, rules, fraction=1.0, seed=config.DEFAULT_SEED, refresh=False,
                   shares=None):
    """Load, filter, split and sample some months: the full data step.

    The months are processed one by one, so every month has the same weight in each part
    as in the data, and only one full month is in memory at a time.

    Parameters
    ----------
    months : sequence of str
        Months written as ``YYYY-MM``.
    rules : FilterConfig
        Filter settings.
    fraction : float, optional
        Fraction of the filtered trips kept in each month and part (default 1, all).
    seed : int, optional
        Random seed of the split and of the sampling.
    refresh : bool, optional
        Read the data lake again even if the months are cached.
    shares : dict, optional
        Share of each part (default: ``config.SPLIT_SHARES``).

    Returns
    -------
    dict of str to pandas.DataFrame
        ``train``, ``validation`` and ``test`` trips (or the keys of ``shares``).
    """
    shares = shares or config.SPLIT_SHARES
    parts = {name: [] for name in shares}
    for text in months:
        year, month = parse_month(text)
        trips = apply_filters(add_target(load_month(year, month, refresh=refresh)), rules)
        for name, part in split_month(trips, fraction, [seed, year, month], shares).items():
            parts[name].append(part)
    return {name: pd.concat(frames, ignore_index=True) for name, frames in parts.items()}


def prepare(months, rules, fraction=1.0, seed=config.DEFAULT_SEED, refresh=False):
    """Load, filter and sample whole months, without splitting them.

    Used by the time-based check, where whole months are kept for the test.

    Parameters
    ----------
    months : sequence of str
        Months written as ``YYYY-MM``.
    rules : FilterConfig
        Filter settings.
    fraction : float, optional
        Fraction of the filtered trips kept in each month (default 1, all).
    seed : int, optional
        Random seed of the sampling.
    refresh : bool, optional
        Read the data lake again even if the months are cached.

    Returns
    -------
    pandas.DataFrame
        Trips ready for training or evaluation.
    """
    return prepare_splits(months, rules, fraction, seed, refresh, shares={"all": 1.0})["all"]
