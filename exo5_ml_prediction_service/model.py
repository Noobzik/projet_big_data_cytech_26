"""Features et modèles de régression tarifaire."""

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler

NUMERIC = ["trip_distance", "passenger_count", "hour_sin", "hour_cos"]
CATEGORICAL = ["PULocationID", "DOLocationID", "weekday"]
FEATURES = NUMERIC + CATEGORICAL
CANDIDATES = ("ridge", "hist_gradient_boosting")


def make_features(frame):
    """Transforme les caractéristiques connues avant le départ.

    Parameters
    ----------
    frame : pandas.DataFrame
        Entrées validées, avec horodatage de prise en charge.

    Returns
    -------
    pandas.DataFrame
        Caractéristiques numériques et catégorielles, sans cible.
    """
    pickup = frame["tpep_pickup_datetime"].dt
    hour = pickup.hour + pickup.minute / 60.0
    return pd.DataFrame({
        "trip_distance": frame["trip_distance"].astype("float32"),
        "passenger_count": frame["passenger_count"].astype("float32"),
        "hour_sin": np.sin(2 * np.pi * hour / 24).astype("float32"),
        "hour_cos": np.cos(2 * np.pi * hour / 24).astype("float32"),
        "PULocationID": frame["PULocationID"].astype("int32"),
        "DOLocationID": frame["DOLocationID"].astype("int32"),
        "weekday": pickup.day_of_week.astype("int32"),
    }, index=frame.index)[FEATURES]


def build_model(name):
    """Construit un estimateur avec son prétraitement appris sur le train.

    Parameters
    ----------
    name : str
        Nom du candidat (ridge ou hist_gradient_boosting).

    Returns
    -------
    sklearn.pipeline.Pipeline
        Encodeur et régresseur, non entraînés.
    """
    if name == "ridge":
        transformer = ColumnTransformer([
            ("num", StandardScaler(), NUMERIC),
            ("cat", OneHotEncoder(handle_unknown="ignore",
                                  dtype=np.float32), CATEGORICAL),
        ], sparse_threshold=1.0)
        regressor = Ridge(alpha=1.0, solver="lsqr")
    elif name == "hist_gradient_boosting":
        # HGB accepte au maximum 255 catégories par feature. Les catégories
        # rares sont regroupées sur le train ; les inconnues deviennent NaN.
        transformer = ColumnTransformer([
            ("num", "passthrough", NUMERIC),
            ("cat", OrdinalEncoder(handle_unknown="use_encoded_value",
                                   unknown_value=np.nan,
                                   max_categories=255), CATEGORICAL),
        ])
        regressor = HistGradientBoostingRegressor(
            categorical_features=[False] * len(NUMERIC)
            + [True] * len(CATEGORICAL),
            max_bins=255, max_iter=150, learning_rate=0.1,
            max_leaf_nodes=31, min_samples_leaf=20,
            l2_regularization=1.0, early_stopping=False, random_state=42,
        )
    else:
        raise ValueError(f"Modèle inconnu : {name}")
    return Pipeline([("preprocessing", transformer), ("model", regressor)])


def predict_prices(model, frame):
    """Prédit des montants non négatifs sur des entrées déjà validées.

    Parameters
    ----------
    model : sklearn.pipeline.Pipeline
        Modèle entraîné.
    frame : pandas.DataFrame
        Entrées brutes validées.

    Returns
    -------
    numpy.ndarray
        Prédictions en USD, bornées inférieurement à zéro.
    """
    return np.maximum(model.predict(make_features(frame)), 0.0)
