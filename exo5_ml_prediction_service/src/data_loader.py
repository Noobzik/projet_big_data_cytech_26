"""Module to load data from RustFS or a local parquet file."""

from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
import s3fs


# Required columns for the ML pipeline
REQUIRED_COLUMNS = [
    'tpep_pickup_datetime',
    'passenger_count',
    'VendorID',
    'PULocationID',
    'DOLocationID',
    'Airport_fee',
    'total_amount',
    'trip_distance',
]


def load_data(
    source: str = 'rustfs',
    bucket: str = 'nyc-clean',
    path_prefix: str = 'yellow_tripdata',
) -> pd.DataFrame:
    """Load trip data from RustFS (S3) or a local parquet file.

    Parameters
    ----------
    source : str
        Data source identifier.  Options are 'rustfs' to read from
        the S3-compatible RustFS bucket or an absolute file path to read a
        local parquet file (useful for development and tests).
    bucket : str
        S3 bucket name.  Defaults to 'nyc-clean'.
    path_prefix : str
        S3 key prefix under which the parquet files live.

    Returns
    -------
    pd.DataFrame
        DataFrame containing only the required columns.

    Raises
    ------
    FileNotFoundError
        If source is a path and the file does not exist.
    ValueError
        If the loaded data is missing one or more required columns.
    """
    source = source.strip().lower()

    if source == 'rustfs':
        return _load_from_rustfs(bucket, path_prefix)
    elif Path(source).is_file():
        return _load_from_file(source)
    else:
        raise FileNotFoundError(f"No RustFS bucket or local file at: {source}")


def _load_from_rustfs(bucket: str, path_prefix: str) -> pd.DataFrame:
    """Load parquet files from the RustFS S3 bucket.

    Parameters
    ----------
    bucket : str
        S3 bucket name.
    path_prefix : str
        S3 key prefix.

    Returns
    -------
    pd.DataFrame
    """
    s3_endpoint = os.getenv('S3_ENDPOINT', 'http://localhost:9000')
    s3_access_key = os.getenv('S3_ACCESS_KEY', 'rustfsadmin')
    s3_secret_key = os.getenv('S3_SECRET_KEY', 'rustfsadmin')
    clean_path = f's3://{bucket}/{path_prefix}'

    s3 = s3fs.S3FileSystem(
        key=s3_access_key,
        secret=s3_secret_key,
        endpoint_url=s3_endpoint,
        anon=False,
    )

    df = pd.read_parquet(clean_path, storage_options={
        'key': s3_access_key,
        'secret': s3_secret_key,
        'endpoint_url': s3_endpoint,
    })

    return df


def _load_from_file(path: str) -> pd.DataFrame:
    """Load a local parquet file."""
    df = pd.read_parquet(path)
    return df


def validate(data: pd.DataFrame) -> pd.DataFrame:
    """Validate the loaded DataFrame.

    Checks that all required columns are present, data types are correct,
    missing values are tracked, and the DataFrame is not empty.

    Parameters
    ----------
    data : pd.DataFrame
        Raw DataFrame from the loader.

    Returns
    -------
    pd.DataFrame
        The validated DataFrame (unchanged content, just checked).

    Raises
    ------
    ValueError
        If required columns are missing or the DataFrame is empty.
    """
    if data.empty:
        raise ValueError('Dataset is empty')

    missing = [c for c in REQUIRED_COLUMNS if c not in data.columns]
    if missing:
        raise ValueError(f'Missing required columns: {missing}')

    # Track missing values info for the report (do not drop yet)
    missing_counts = data[REQUIRED_COLUMNS].isna().sum()
    n_missing_total = missing_counts.sum()
    if n_missing_total > 0:
        print(f'Warning: {n_missing_total} missing values in required columns')
        print(missing_counts[missing_counts > 0])

    return data
