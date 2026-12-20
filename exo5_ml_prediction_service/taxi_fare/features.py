"""Variables du modèle, calculées à partir d'une course.

Toutes sont connues au départ (zones, heure, tarif, mode de paiement
annoncé), sauf la distance. La distance mesurée remplace ici celle d'un
calcul d'itinéraire, absente des données. On n'utilise ni la durée ni
aucune composante du prix (tarif, suppléments, pourboire, péages), sinon
le modèle recopierait la réponse.
"""
import pandas as pd

from taxi_fare.validation import PAYMENT_TYPES, RATE_CODES, VENDOR_IDS

ZONE_COLUMNS = ["PULocationID", "DOLocationID", "route"]
"""Zones et trajet, remplacés par leur prix moyen (encodage par la cible)."""

BOROUGHS = ["Manhattan", "Brooklyn", "Queens", "Bronx", "Staten Island",
            "EWR", "Unknown", "N/A"]
SERVICE_ZONES = ["Yellow Zone", "Boro Zone", "Airports", "EWR", "N/A"]

CATEGORIES = {
    "VendorID": list(VENDOR_IDS),
    "RatecodeID": list(RATE_CODES),
    "payment_type": list(PAYMENT_TYPES),
    "pickup_borough": BOROUGHS,
    "dropoff_borough": BOROUGHS,
    "pickup_service_zone": SERVICE_ZONES,
    "dropoff_service_zone": SERVICE_ZONES,
}
"""Variables catégorielles et leurs valeurs possibles, fixes pour que
l'entraînement et l'inférence codent les catégories de la même façon."""

FEATURE_COLUMNS = (
    ["trip_distance", "pickup_hour", "pickup_weekday", "pickup_month_index",
     "passenger_count"] + ZONE_COLUMNS + list(CATEGORIES))


def load_zone_lookup(path):
    """Lit la table des 265 zones de la TLC (arrondissement, type).

    Parameters
    ----------
    path : str or pathlib.Path
        Le fichier ``taxi_zone_lookup.csv`` de la TLC.

    Returns
    -------
    pandas.DataFrame
        Colonnes ``location_id``, ``zone``, ``borough``, ``service_zone`` ;
        le texte « N/A » de la TLC est gardé tel quel.
    """
    # keep_default_na=False, sinon pandas lit le texte « N/A » comme une valeur
    # manquante
    zones = pd.read_csv(path, keep_default_na=False)
    zones = zones.rename(columns={"LocationID": "location_id",
                                  "Borough": "borough",
                                  "service_zone": "service_zone",
                                  "Zone": "zone"})
    for column in ("zone", "borough", "service_zone"):
        zones[column] = zones[column].replace("", "N/A")
    return zones[["location_id", "zone", "borough", "service_zone"]]


def build_features(trips, zones):
    """Construit les variables du modèle pour des courses.

    Parameters
    ----------
    trips : pandas.DataFrame
        Les courses, avec les colonnes ``INPUT_COLUMNS`` du contrat.
    zones : pandas.DataFrame
        La table des zones lue par ``load_zone_lookup``.

    Returns
    -------
    pandas.DataFrame
        Une ligne par course et les colonnes ``FEATURE_COLUMNS`` ; celles de
        ``CATEGORIES`` sont de type ``category``.
    """
    pickup = pd.to_datetime(trips["tpep_pickup_datetime"])
    pickup_zone = trips["PULocationID"].astype("int64")
    dropoff_zone = trips["DOLocationID"].astype("int64")
    by_id = zones.set_index("location_id")
    features = pd.DataFrame({
        "trip_distance": trips["trip_distance"].astype("float64"),
        "pickup_hour": pickup.dt.hour,
        "pickup_weekday": pickup.dt.day_of_week,
        "pickup_month_index": pickup.dt.year * 12 + pickup.dt.month - 1,
        "passenger_count": pd.to_numeric(trips["passenger_count"],
                                         errors="coerce").astype("float64"),
        "PULocationID": pickup_zone,
        "DOLocationID": dropoff_zone,
        "route": pickup_zone * 1000 + dropoff_zone,
        "VendorID": trips["VendorID"],
        "RatecodeID": pd.to_numeric(trips["RatecodeID"],
                                    errors="coerce").astype("Int64"),
        "payment_type": trips["payment_type"],
        "pickup_borough": pickup_zone.map(by_id["borough"]),
        "dropoff_borough": dropoff_zone.map(by_id["borough"]),
        "pickup_service_zone": pickup_zone.map(by_id["service_zone"]),
        "dropoff_service_zone": dropoff_zone.map(by_id["service_zone"]),
    }, index=trips.index)
    for column, values in CATEGORIES.items():
        features[column] = pd.Categorical(features[column],
                                          categories=values)
    return features[FEATURE_COLUMNS]
