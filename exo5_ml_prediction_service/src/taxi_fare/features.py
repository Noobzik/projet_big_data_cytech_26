"""Variables explicatives, connues au moment de la commande de la course."""

import pandas as pd

# Zones aéroports : JFK (132), LaGuardia (138), Newark (1)
AIRPORT_ZONES = {1, 132, 138}

FEATURES = [
    "trip_distance",
    "pu_location_id",
    "do_location_id",
    "pickup_hour",
    "pickup_dow",
    "is_weekend",
    "rate_code_id",
    "payment_type",
    "vendor_id",
    "passenger_count",
    "pu_airport",
    "do_airport",
    "same_zone",
]

# Variables traitées comme catégorielles par le modèle
CATEGORICAL_FEATURES = ["rate_code_id", "payment_type", "vendor_id"]


def build_features(df):
    """Transforme des courses en matrice de variables explicatives.

    La durée de la course n'est volontairement pas utilisée : elle n'est connue
    qu'à l'arrivée, alors que l'on veut estimer le prix au départ.

    Parameters
    ----------
    df : pandas.DataFrame
        Courses validées (voir ``taxi_fare.data``).

    Returns
    -------
    pandas.DataFrame
        Une colonne par variable de ``FEATURES``.
    """
    pickup = pd.to_datetime(df["pickup_datetime"])
    out = pd.DataFrame(index=df.index)
    out["trip_distance"] = df["trip_distance"].astype("float64")
    out["pu_location_id"] = df["pu_location_id"].astype("int64")
    out["do_location_id"] = df["do_location_id"].astype("int64")
    out["pickup_hour"] = pickup.dt.hour
    out["pickup_dow"] = pickup.dt.day_of_week
    out["is_weekend"] = (out["pickup_dow"] >= 5).astype("int64")
    out["rate_code_id"] = df["rate_code_id"].astype("int64")
    out["payment_type"] = df["payment_type"].astype("int64")
    out["vendor_id"] = df["vendor_id"].astype("int64")
    out["passenger_count"] = df["passenger_count"].astype("float64")
    out["pu_airport"] = (
        out["pu_location_id"].isin(AIRPORT_ZONES).astype("int64")
    )
    out["do_airport"] = (
        out["do_location_id"].isin(AIRPORT_ZONES).astype("int64")
    )
    out["same_zone"] = (out["pu_location_id"] == out["do_location_id"]).astype(
        "int64"
    )
    return out[FEATURES]
