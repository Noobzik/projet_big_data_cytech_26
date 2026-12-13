"""Input data checks at training time and at inference time."""

import numpy as np
import pytest

from taxi_fare import config
from taxi_fare.validation import (DataValidationError, validate_request_frame,
                                  validate_training_frame)


# ---------------------------------------------------------------- training data

def test_valid_training_frame_passes(trips):
    validate_training_frame(trips)


def test_training_frame_missing_column(trips):
    with pytest.raises(DataValidationError, match="missing columns"):
        validate_training_frame(trips.drop(columns="tip_amount"))


def test_training_frame_empty(trips):
    with pytest.raises(DataValidationError, match="no trips"):
        validate_training_frame(trips.iloc[0:0])


@pytest.mark.parametrize("zone", [0, 266])
def test_training_frame_bad_zone(trips, zone):
    trips.loc[0, "pickup_location_id"] = zone
    with pytest.raises(DataValidationError, match="taxi zone"):
        validate_training_frame(trips)


def test_training_frame_unknown_rate_code(trips):
    trips.loc[0, "rate_code_id"] = 7
    with pytest.raises(DataValidationError, match="rate_code_id"):
        validate_training_frame(trips)


def test_training_frame_missing_target(trips):
    trips.loc[0, config.TARGET] = np.nan
    with pytest.raises(DataValidationError, match="price"):
        validate_training_frame(trips)


def test_training_frame_datetime_as_text(trips):
    trips["pickup_datetime"] = trips["pickup_datetime"].astype(str)
    with pytest.raises(DataValidationError, match="datetime"):
        validate_training_frame(trips)


def test_training_frame_too_many_passengers(trips):
    trips.loc[0, "passenger_count"] = 9
    with pytest.raises(DataValidationError, match="passenger_count"):
        validate_training_frame(trips)


# ---------------------------------------------------------------- inference requests

def test_valid_request_is_normalised(request_rows):
    clean = validate_request_frame(request_rows)
    assert list(clean.columns) == config.REQUEST_COLUMNS
    assert clean["pickup_datetime"].dt.hour.tolist() == [8, 23]
    assert np.isnan(clean.loc[1, "passenger_count"])


def test_request_ignores_extra_columns(request_rows):
    request_rows["tip_amount"] = 10.0
    assert "tip_amount" not in validate_request_frame(request_rows).columns


def test_request_missing_column(request_rows):
    with pytest.raises(DataValidationError, match="missing columns"):
        validate_request_frame(request_rows.drop(columns="dropoff_location_id"))


def test_request_bad_zone(request_rows):
    request_rows.loc[0, "dropoff_location_id"] = 999
    with pytest.raises(DataValidationError, match="taxi zone"):
        validate_request_frame(request_rows)


def test_request_bad_date(request_rows):
    request_rows["pickup_datetime"] = ["not a date", "2024-04-13 23:15"]
    with pytest.raises(DataValidationError, match="pickup_datetime"):
        validate_request_frame(request_rows)


def test_request_zone_not_a_number(request_rows):
    request_rows["pickup_location_id"] = ["JFK", 236]
    with pytest.raises(DataValidationError, match="must be a number"):
        validate_request_frame(request_rows)


def test_request_unknown_vendor(request_rows):
    request_rows.loc[0, "vendor_id"] = 3
    with pytest.raises(DataValidationError, match="vendor_id"):
        validate_request_frame(request_rows)


def test_request_zero_passengers(request_rows):
    request_rows.loc[0, "passenger_count"] = 0
    with pytest.raises(DataValidationError, match="passenger_count"):
        validate_request_frame(request_rows)
