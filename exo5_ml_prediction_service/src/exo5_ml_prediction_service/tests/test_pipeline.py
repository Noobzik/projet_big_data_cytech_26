import pandas as pd
import pytest

from exo5_ml_prediction_service.pipeline import build_features, create_preprocessor
from exo5_ml_prediction_service.validation import check_training_data, check_prediction_data


@pytest.fixture
def tests_data():
    """ """
    data = {
        "tpep_pickup_datetime": [
                "2024-01-15 08:15:00",
                "2024-01-15 14:30:00",
                "2024-01-16 23:10:00",
            ],
            "tpep_dropoff_datetime": [
                "2024-01-15 08:30:00",
                "2024-01-15 14:42:00",
                "2024-01-16 23:35:00",
            ],
        "passenger_count": [1, 2, 1],
        "trip_distance": [2.4, 1.3, 3.5],
        "RatecodeID": [1, 2, 3],
        "PULocationID": [129, 69, 100],
        "DOLocationID": [150, 250, 118],
        "fare_amount": [15.0, 25.0, 35.0],
    }
    return pd.DataFrame(data)

#TESTS ENTRAINEMENT

def test_check_training_data_valid(tests_data):
    """

    Parameters
    ----------
    tests_data :
        

    Returns
    -------

    """
    cleaned_data = check_training_data(tests_data)
    assert len(cleaned_data) == len(tests_data)

def test_check_training_data_invalid(tests_data):
    """

    Parameters
    ----------
    tests_data :
        

    Returns
    -------

    """
    # Invalid data added (negative trip distance)
    tests_data.loc[0, "trip_distance"] = -1.0

    cleaned_data = check_training_data(tests_data)
    assert len(cleaned_data) == len(tests_data) - 1  

def test_check_training_validation_missing_column(tests_data):
    """

    Parameters
    ----------
    tests_data :
        

    Returns
    -------

    """
    df_no_fare = tests_data.drop(columns=["fare_amount"])
    with pytest.raises(ValueError, match="Missing required"):
        check_training_data(df_no_fare)

#TESTS PREDICTION

def test_check_prediction_data_no_fare_amount(tests_data):
    """

    Parameters
    ----------
    tests_data :
        

    Returns
    -------

    """
    tests_data_no_fare = tests_data.drop(columns=["fare_amount"])
    cleaned_data = check_prediction_data(tests_data_no_fare)
    assert len(cleaned_data) == len(tests_data_no_fare)

def test_check_prediction_data_no_dropoff_datetime(tests_data):
    """

    Parameters
    ----------
    tests_data :
        

    Returns
    -------

    """
    tests_data_no_dropoff = tests_data.drop(columns=["tpep_dropoff_datetime"])
    with pytest.raises(ValueError, match="The model requires either 'tpep_dropoff_datetime' or 'trip_duration_min' columns for prediction"):
        check_prediction_data(tests_data_no_dropoff)

def test_check_prediction_data_no_dropoff_trip_duration(tests_data):
    """

    Parameters
    ----------
    tests_data :
        

    Returns
    -------

    """
    tests_data_no_dropoff = tests_data.drop(columns=["tpep_dropoff_datetime"])
    tests_data_no_dropoff_trip_duration = tests_data_no_dropoff.copy()
    tests_data_no_dropoff_trip_duration["trip_duration_min"] = [15, 12, 25]

    validated_data = check_prediction_data(tests_data_no_dropoff_trip_duration)
    assert len(validated_data) == len(tests_data_no_dropoff_trip_duration)

def test_check_prediction_data_missing_column(tests_data):
    """

    Parameters
    ----------
    tests_data :
        

    Returns
    -------

    """
    df_no_passenger_count = tests_data.drop(columns=["passenger_count"])
    with pytest.raises(ValueError, match="Missing required"):
        check_prediction_data(df_no_passenger_count)

def test_check_prediction_data_0_distance(tests_data):
    """

    Parameters
    ----------
    tests_data :
        

    Returns
    -------

    """
    tests_data_invalid = tests_data.copy()
    tests_data_invalid.loc[0, "trip_distance"] = 0.0

    with pytest.raises(ValueError, match="Trip distance must be between 0 and 100 miles"):
        check_prediction_data(tests_data_invalid)  

def test_check_prediction_data_invalid_location_id(tests_data):
    """

    Parameters
    ----------
    tests_data :
        

    Returns
    -------

    """
    tests_data_invalid = tests_data.copy()
    tests_data_invalid.loc[0, "PULocationID"] = 300  # Invalid location ID

    with pytest.raises(ValueError, match="PULocationID and DOLocationID must be between 1 and 265"):
        check_prediction_data(tests_data_invalid)