import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler

NUMERIC_FEATURES = ["trip_distance", "trip_duration_min", "passenger_count"]
CATEGORICAL_FEATURES = ["pickup_time_range",
                        "pickup_day",
                        "RatecodeID",
                        "PULocationID",
                        "DOLocationID"]

TARGET_COL = "fare_amount"

TIME_NUMBERS = [0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24]
TIME_LABELS = [f"{h:02d}h-{h+2:02d}h" for h in range(0, 24, 2)]


def build_features(df: pd.DataFrame):
    """

    Parameters
    ----------
    df: pd.DataFrame : DataFrame contenant les données de trajets de taxi

    Returns
    -------

    """
    data = df.copy()

    if "trip_duration_min" not in data.columns:
        pickup = pd.to_datetime(data["tpep_pickup_datetime"])
        dropoff = pd.to_datetime(data["tpep_dropoff_datetime"])
        data["trip_duration_min"] = (dropoff - pickup).dt.total_seconds() / 60.0
    else:
        pickup = pd.to_datetime(data["tpep_pickup_datetime"])

    data["pickup_time_range"] = pd.cut(
        pickup.dt.hour,
        bins=TIME_NUMBERS,
        labels=TIME_LABELS,
        right=False,
        include_lowest=True,
    ).astype(str)

    data["pickup_day"] = pickup.dt.dayofweek.astype(str)

    data["passenger_count"] = data["passenger_count"].fillna(1)
    data["RatecodeID"] = data["RatecodeID"].fillna(-1).astype(int).astype(str)
    data["PULocationID"] = data["PULocationID"].fillna(-1).astype(int).astype(str)
    data["DOLocationID"] = data["DOLocationID"].fillna(-1).astype(int).astype(str)

    return data[NUMERIC_FEATURES + CATEGORICAL_FEATURES]

def create_preprocessor() -> Pipeline:
    """ 
    """
    encoder = ColumnTransformer(
        transformers=[
            ("num", StandardScaler(), NUMERIC_FEATURES),
            (
                "cat",
                OneHotEncoder(drop="first", handle_unknown="ignore"),
                CATEGORICAL_FEATURES,
            ),
        ],
        remainder="drop",
    )

    return Pipeline(
        steps=[
            ("feature_engineering", 
            FunctionTransformer(build_features, validate=False)),
            ("encoder", encoder),
        ]
    )
