import pandas as pd

REQUIRED_COLUMNS = [
    "tpep_pickup_datetime",
    "passenger_count",
    "trip_distance",
    "RatecodeID",
    "PULocationID",
    "DOLocationID",]

TRAINING_COLUMNS = REQUIRED_COLUMNS + ["fare_amount", "tpep_dropoff_datetime"]

def check_required_columns(df: pd.DataFrame, required_columns: list[str] = REQUIRED_COLUMNS):
    """

    Parameters
    ----------
    df: pd.DataFrame :
        
    required_columns: list[str] :
         (Default value = REQUIRED_COLUMNS)

    Returns
    -------

    """
    missing_cols = set(required_columns) - set(df.columns)
    if missing_cols:
        raise ValueError(f"Missing required columns: {missing_cols}")

def check_training_data(df: pd.DataFrame):
    """

    Parameters
    ----------
    df: pd.DataFrame :
        

    Returns
    -------

    """
    check_required_columns(df)
    if df.empty:
        raise ValueError("Dataframe is empty")

    check_required_columns(df, TRAINING_COLUMNS)

    data = df.copy()

    pickup = pd.to_datetime(data["tpep_pickup_datetime"])
    dropoff = pd.to_datetime(data["tpep_dropoff_datetime"])

    if pickup.isna().any() or dropoff.isna().any():
        raise ValueError("Pickup or dropoff datetime contains null values")

    duration = (dropoff - pickup).dt.total_seconds() / 60.0

    valid_mask = ( (duration > 0) &
                  (duration < 240) &
                (data["trip_distance"] > 0) &
                (data["trip_distance"] < 100) &
                (data["fare_amount"] > 0) &
                (data["fare_amount"] < 500) &
                (data["passenger_count"] > 0) & 
                (data["PULocationID"].between(1,265)) &
                (data["DOLocationID"].between(1,265)) )

    cleaned_data = data.loc[valid_mask]

    if cleaned_data.empty:
        raise ValueError("No valid rows found after cleaning")

    return cleaned_data

def check_prediction_data(df: pd.DataFrame):
    """

    Parameters
    ----------
    df: pd.DataFrame :
        

    Returns
    -------

    """
    check_required_columns(df)
    if df.empty:
        raise ValueError("Dataframe is empty")
    if df.isnull().any().any():
        raise ValueError("Dataframe contains null values")

    if "tpep_dropoff_datetime" not in df.columns and "trip_duration_min" not in df.columns:
        raise ValueError(
            "The model requires either 'tpep_dropoff_datetime' or 'trip_duration_min' columns for prediction"
        )

    if (df["trip_distance"] <= 0).any() or (df["trip_distance"] >= 100).any():
        raise ValueError("Trip distance must be between 0 and 100 miles")

    if (df["PULocationID"].between(1, 265) == False).any() or (df["DOLocationID"].between(1, 265) == False).any():
        raise ValueError("PULocationID and DOLocationID must be between 1 and 265")

    if (df["RatecodeID"] < 1 ).any():
        raise ValueError("RatecodeID must be positive ")

    pickup = pd.to_datetime(df["tpep_pickup_datetime"])
    if pickup.isna().any():
        raise ValueError("Pickup datetime contains null values")

    return df.copy()

    