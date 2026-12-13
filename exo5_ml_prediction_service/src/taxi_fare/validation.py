"""Checks of the input data, at training time and at inference time."""

import pandas as pd

from taxi_fare import config


class DataValidationError(ValueError):
    """Raised when input data does not respect the expected contract."""


def _sample(values, limit=10):
    """Return up to ``limit`` distinct wrong values, as plain Python numbers, for messages."""
    return [v.item() if hasattr(v, "item") else v for v in sorted(values.unique())[:limit]]


def _require_columns(frame, columns):
    """Raise ``DataValidationError`` if one of ``columns`` is missing from ``frame``."""
    missing = [c for c in columns if c not in frame.columns]
    if missing:
        raise DataValidationError(f"missing columns: {missing}")


def _check_codes(frame, column, allowed, allow_null=False):
    """Raise ``DataValidationError`` if ``column`` has a code outside ``allowed``."""
    values = frame[column]
    if not allow_null and values.isna().any():
        raise DataValidationError(f"{column} has missing values")
    bad = values.dropna()
    bad = bad[~bad.isin(allowed)]
    if not bad.empty:
        raise DataValidationError(
            f"{column} has codes outside {sorted(allowed)}: {_sample(bad)}"
        )


def _check_zones(frame):
    """Raise ``DataValidationError`` if a pickup or dropoff zone is not a taxi zone."""
    for column in ("pickup_location_id", "dropoff_location_id"):
        values = frame[column]
        if values.isna().any():
            raise DataValidationError(f"{column} has missing values")
        out = values[(values < config.MIN_LOCATION_ID) | (values > config.MAX_LOCATION_ID)]
        if not out.empty:
            raise DataValidationError(
                f"{column} must be a taxi zone between {config.MIN_LOCATION_ID} and "
                f"{config.MAX_LOCATION_ID}, got {_sample(out)}"
            )


def _check_passengers(frame):
    """Raise ``DataValidationError`` if a known passenger count is not between 1 and 6."""
    values = frame["passenger_count"].dropna()
    out = values[(values < 1) | (values > config.MAX_PASSENGERS)]
    if not out.empty:
        raise DataValidationError(
            f"passenger_count must be between 1 and {config.MAX_PASSENGERS} "
            f"(or empty if unknown), got {_sample(out)}"
        )


def validate_training_frame(trips):
    """Check the trips used to train or evaluate a model.

    Parameters
    ----------
    trips : pandas.DataFrame
        Trips after ``data.add_target`` (and usually ``data.apply_filters``).

    Raises
    ------
    DataValidationError
        If a column is missing, a code is unknown, a datetime is not a datetime,
        or the target / duration is missing or not finite.
    """
    _require_columns(trips, config.SOURCE_COLUMNS + [config.TARGET, config.DURATION])
    if trips.empty:
        raise DataValidationError("no trips to train on")
    for column in ("pickup_datetime", "dropoff_datetime"):
        if not pd.api.types.is_datetime64_any_dtype(trips[column]):
            raise DataValidationError(f"{column} must be a datetime column")
    for column in (config.TARGET, config.DURATION, "trip_distance"):
        values = pd.to_numeric(trips[column], errors="coerce")
        if values.isna().any() or not values.abs().lt(float("inf")).all():
            raise DataValidationError(f"{column} has missing or infinite values")
    _check_zones(trips)
    _check_codes(trips, "vendor_id", config.VENDOR_IDS)
    _check_codes(trips, "rate_code_id", config.RATE_CODE_IDS)
    _check_codes(trips, "payment_type_id", config.PAYMENT_TYPE_IDS)
    _check_passengers(trips)


def validate_request_frame(requests):
    """Check and normalise the trips given for a prediction.

    Only the information known when getting in the cab is used
    (``config.REQUEST_COLUMNS``). ``passenger_count`` may be empty (unknown).

    Parameters
    ----------
    requests : pandas.DataFrame
        One row per trip to price.

    Returns
    -------
    pandas.DataFrame
        Copy with only the request columns, with proper types.

    Raises
    ------
    DataValidationError
        If a column is missing, a value cannot be converted, or a code is unknown.
    """
    _require_columns(requests, config.REQUEST_COLUMNS)
    if requests.empty:
        raise DataValidationError("no trips to price")
    clean = requests[config.REQUEST_COLUMNS].copy()
    try:
        clean["pickup_datetime"] = pd.to_datetime(clean["pickup_datetime"], format="ISO8601")
    except (ValueError, TypeError) as error:
        raise DataValidationError(
            "pickup_datetime must be a date like \"2024-04-10 08:30\""
        ) from error
    for column in ("pickup_location_id", "dropoff_location_id", "rate_code_id", "vendor_id",
                   "passenger_count"):
        converted = pd.to_numeric(clean[column], errors="coerce")
        if (converted.isna() & clean[column].notna()).any():
            raise DataValidationError(f"{column} must be a number")
        clean[column] = converted
    _check_zones(clean)
    _check_codes(clean, "vendor_id", config.VENDOR_IDS)
    _check_codes(clean, "rate_code_id", config.RATE_CODE_IDS)
    _check_passengers(clean)
    return clean
