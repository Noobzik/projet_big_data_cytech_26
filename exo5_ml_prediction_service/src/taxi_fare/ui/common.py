"""Ressources partagées des pages ML : modèle, zones, libellés."""

import pandas as pd
import streamlit as st

from taxi_fare.config import PROJECT_DIR
from taxi_fare.predict import load_model

REFERENCES = PROJECT_DIR.parent / "references"
ZONES_CSV = REFERENCES / "taxi_zone_lookup.csv"
CENTROIDS_CSV = REFERENCES / "taxi_zone_centroids.csv"

MONTHS_SHORT = [
    "janv.",
    "févr.",
    "mars",
    "avr.",
    "mai",
    "juin",
    "juil.",
    "août",
    "sept.",
    "oct.",
    "nov.",
    "déc.",
]
FEATURE_LABELS = {
    "trip_distance": "Distance",
    "pu_location_id": "Zone de départ",
    "do_location_id": "Zone d'arrivée",
    "pickup_hour": "Heure de départ",
    "pickup_dow": "Jour de la semaine",
    "is_weekend": "Week-end",
    "rate_code_id": "Code tarifaire",
    "payment_type": "Moyen de paiement",
    "vendor_id": "Compagnie",
    "passenger_count": "Passagers",
    "pu_airport": "Départ aéroport",
    "do_airport": "Arrivée aéroport",
    "same_zone": "Même zone",
}


def month_short(month):
    """Libellé court d'un mois ``AAAA-MM``.

    Parameters
    ----------
    month : str
        Ex. ``2025-02``.

    Returns
    -------
    str
        Ex. ``févr. 2025``.
    """
    year, m = month.split("-")
    return f"{MONTHS_SHORT[int(m) - 1]} {year}"


@st.cache_resource(show_spinner=False)
def get_model():
    """Charge le modèle une seule fois par processus Streamlit.

    Returns
    -------
    dict
        Modèle, variables et métriques sauvegardés par l'entraînement.
    """
    return load_model()


def model_or_stop():
    """Modèle chargé, ou message d'erreur et arrêt de la page.

    Returns
    -------
    dict
        Modèle chargé.
    """
    try:
        return get_model()
    except FileNotFoundError:
        st.error("Modèle introuvable : lancer d'abord `uv run taxi-train`.")
        st.stop()


@st.cache_data(show_spinner=False)
def get_zones():
    """Zones de taxi avec leurs coordonnées.

    Returns
    -------
    pandas.DataFrame
        Indexé par ``LocationID`` : ``Borough``, ``Zone``, ``label``,
        ``lat`` et ``lon``. Les zones inconnues (264, 265) sont exclues.
    """
    zones = pd.read_csv(ZONES_CSV)
    zones = zones[zones["LocationID"] <= 263].copy()
    zones["label"] = zones["Zone"] + " · " + zones["Borough"]
    coords = pd.read_csv(CENTROIDS_CSV)
    zones = zones.merge(coords, on="LocationID", how="left")
    return zones.set_index("LocationID").sort_values("Zone")
