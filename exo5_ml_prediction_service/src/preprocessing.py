"""Preprocessing and feature engineering for the ML pipeline."""

from __future__ import annotations

from typing import Dict, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer

from src.data_loader import REQUIRED_COLUMNS


# The actual input features used by the models (after preprocessing)
FEATURE_COLUMNS = [
    'VendorID',
    'tpep_pickup_datetime_hour',
    'tpep_pickup_datetime_weekday',
    'tpep_pickup_datetime_month',
    'passenger_count',
    'PULocationID',
    'DOLocationID',
    'Airport_fee',
]

# Extended feature columns when trip_distance is included as a feature
FEATURE_COLUMNS_WITH_DISTANCE = FEATURE_COLUMNS + ['trip_distance']

TARGET_COLUMN = 'total_amount'
DISTANCE_COLUMN = 'trip_distance'

# Categorical and numeric features
CATEGORICAL_FEATURES = ['VendorID', 'PULocationID', 'DOLocationID']
NUMERIC_FEATURES = ['passenger_count', 'Airport_fee']

# Imputation constants
MISSING_AIRPORT_FEE = 0.0


def extract_datetime_features(df: pd.DataFrame) -> pd.DataFrame:
    """Extract hour, weekday, and month from tpep_pickup_datetime.

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame with a 'tpep_pickup_datetime' column.

    Returns
    -------
    pd.DataFrame
        Original DataFrame with three new feature columns.
    """
    result = df.copy()
    dt = pd.to_datetime(result['tpep_pickup_datetime'], utc=True)

    result['tpep_pickup_datetime_hour'] = dt.dt.hour
    result['tpep_pickup_datetime_weekday'] = dt.dt.day_of_week  # 0=Mon, 6=Sun
    result['tpep_pickup_datetime_month'] = dt.dt.month

    return result


def _create_imputer(strategy: str = 'median', fill_value=None) -> SimpleImputer:
    """Create a SimpleImputer."""
    if fill_value is not None:
        return SimpleImputer(strategy='constant', fill_value=fill_value)
    return SimpleImputer(strategy=strategy)


def prepare_features(
    df: pd.DataFrame,
    fit: bool = False,
    fitted_imputers: Optional[Dict] = None,
    include_trip_distance: bool = False,
) -> Tuple[pd.DataFrame, dict, dict]:
    """Prepare input features and targets for model training.

    Applies datetime feature extraction and imputes missing values.

    Parameters
    ----------
    df : pd.DataFrame
        Validated DataFrame from data_loader.
    fit : bool
        If True, create and fit imputers on this data. If False, use
        the imputers provided in fitted_imputers.
    fitted_imputers : dict, optional
        Dictionary with keys 'passenger' and 'airport' containing already
        fitted SimpleImputer instances.  Required when fit=False.
    include_trip_distance : bool
        If True, include 'trip_distance' as an input feature.

    Returns
    -------
    features : pd.DataFrame
        DataFrame with the selected FEATURE_COLUMNS.
    targets : dict
        Dictionary mapping 'total_amount' and optionally 'trip_distance'.
    imputers : dict
        Fitted imputer instances.
    """
    df = extract_datetime_features(df)

    if fit:
        imputer_passenger = _create_imputer('median')
        imputer_airport = _create_imputer('constant', fill_value=MISSING_AIRPORT_FEE)

        df['passenger_count'] = imputer_passenger.fit_transform(
            df[['passenger_count']]
        ).ravel()
        df['Airport_fee'] = imputer_airport.fit_transform(
            df[['Airport_fee']]
        ).ravel()

        imputers = {
            'passenger': imputer_passenger,
            'airport': imputer_airport,
        }
    else:
        if fitted_imputers is None:
            raise ValueError('fitted_imputers is required when fit=False')
        df['passenger_count'] = fitted_imputers['passenger'].transform(
            df[['passenger_count']]
        ).ravel()
        df['Airport_fee'] = fitted_imputers['airport'].transform(
            df[['Airport_fee']]
        ).ravel()
        imputers = fitted_imputers

    # Select feature columns
    if include_trip_distance:
        features = df[FEATURE_COLUMNS_WITH_DISTANCE].copy()
    else:
        features = df[FEATURE_COLUMNS].copy()

    # Targets
    targets = {'total_amount': df[TARGET_COLUMN]}
    if DISTANCE_COLUMN in df.columns:
        targets['trip_distance'] = df[DISTANCE_COLUMN]

    return features, targets, imputers


def create_chronological_split(
    df: pd.DataFrame,
    train_end: Optional[str] = None,
    val_end: Optional[str] = None,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Split data chronologically into train / validation / test sets.

    When specific dates are not provided, splits into 60/20/20 based on
    the data range.

    Parameters
    ----------
    df : pd.DataFrame
        Validated DataFrame.
    train_end : str, optional
        End date for training set (exclusive).
    val_end : str, optional
        End date for validation set (exclusive).

    Returns
    -------
    train : pd.DataFrame
    val : pd.DataFrame
    test : pd.DataFrame
    """
    dt_col = pd.to_datetime(df['tpep_pickup_datetime'], utc=True)

    if train_end is None or val_end is None:
        # Auto-split: 60/20/20 based on data range
        min_date = dt_col.min()
        max_date = dt_col.max()
        total_secs = (max_date - min_date).total_seconds()
        train_end = min_date + pd.Timedelta(seconds=total_secs * 0.6)
        val_end = min_date + pd.Timedelta(seconds=total_secs * 0.8)
        train_end = pd.Timestamp(train_end).tz_localize(None)
        val_end = pd.Timestamp(val_end).tz_localize(None)

    if isinstance(train_end, pd.Timestamp):
        train_ts = train_end.tz_localize(None)
    else:
        train_ts = pd.Timestamp(train_end).tz_localize(None)

    if isinstance(val_end, pd.Timestamp):
        val_ts = val_end.tz_localize(None)
    else:
        val_ts = pd.Timestamp(val_end).tz_localize(None)

    # Work with timezone-naive timestamps for comparison
    dt_naive = dt_col.dt.tz_localize(None)

    mask_train = dt_naive < train_ts
    mask_val = (dt_naive >= train_ts) & (dt_naive < val_ts)
    mask_test = dt_naive >= val_ts

    train = df[mask_train]
    val = df[mask_val]
    test = df[mask_test]

    print(f'  Train: {len(train)} rows | Val: {len(val)} rows | Test: {len(test)} rows')
    return train, val, test
