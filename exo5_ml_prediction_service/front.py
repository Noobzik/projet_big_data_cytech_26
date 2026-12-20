"""Ex 5 (option), front-end Streamlit pour essayer le modèle entraîné.

À lancer depuis ``exo5_ml_prediction_service/``, après ``train.py``

    uv run streamlit run front.py
"""
from datetime import date, datetime, time

import streamlit as st

from taxi_fare.config import Config
from taxi_fare.model import FareModel
from taxi_fare.validation import InputDataError

# Libellés repris de exo3_sql_olap/insertion.sql. Pas de docstring ici, la «
# magie » de Streamlit afficherait la chaîne dans la page.
VENDORS = {1: "Creative Mobile Technologies", 2: "Curb Mobility",
           6: "Myle Technologies", 7: "Helix"}
RATE_CODES = {1: "Tarif standard", 2: "Aéroport JFK",
              3: "Aéroport de Newark", 4: "Nassau ou Westchester",
              5: "Prix négocié", 6: "Course groupée", 99: "Inconnu"}
PAYMENTS = {1: "Carte bancaire", 2: "Espèces", 0: "Flex Fare",
            3: "Gratuit", 4: "Litige", 5: "Inconnu", 6: "Course annulée"}
MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
          "août", "septembre", "octobre", "novembre", "décembre"]

FLEX_FARE = 0
DEFAULT_PICKUP = 161   # Midtown Center
DEFAULT_DROPOFF = 237  # Upper East Side South


@st.cache_resource
def load_model(path):
    """Charge le modèle une seule fois pour tout le serveur Streamlit.

    Parameters
    ----------
    path : pathlib.Path
        Le fichier joblib écrit par ``train.py``.

    Returns
    -------
    taxi_fare.model.FareModel
        Le modèle entraîné.
    """
    return FareModel.load(path)


def dollars(value):
    """Écrit un montant en dollars à la française.

    Parameters
    ----------
    value : float
        Le montant.

    Returns
    -------
    str
        Par exemple ``23,40 $``.
    """
    return f"{value:.2f} $".replace(".", ",")


def month_name(text):
    """Écrit un mois AAAA-MM en toutes lettres.

    Parameters
    ----------
    text : str
        Le mois, par exemple ``2026-10``.

    Returns
    -------
    str
        Par exemple ``octobre 2026``.
    """
    year, month = text.split("-")
    return f"{MONTHS[int(month) - 1]} {year}"


def zone_labels(zones):
    """Libellés « zone (arrondissement) » des 265 zones de la TLC.

    Parameters
    ----------
    zones : pandas.DataFrame
        La table des zones du modèle.

    Returns
    -------
    dict of int to str
        Le libellé de chaque zone, dans l'ordre alphabétique.
    """
    labels = dict(zip(zones["location_id"],
                      zones["zone"] + " (" + zones["borough"] + ")"))
    return dict(sorted(labels.items(), key=lambda item: item[1]))


def trip_form(labels):
    """Affiche le formulaire de la course et renvoie ses valeurs.

    Parameters
    ----------
    labels : dict of int to str
        Les libellés des zones.

    Returns
    -------
    dict
        La course, au format du contrat d'entrée du modèle.
    """
    zone_ids = list(labels)
    left, right = st.columns(2)
    pickup = left.selectbox("Départ", zone_ids, format_func=labels.get,
                            index=zone_ids.index(DEFAULT_PICKUP))
    dropoff = right.selectbox("Arrivée", zone_ids, format_func=labels.get,
                              index=zone_ids.index(DEFAULT_DROPOFF))
    day = left.date_input("Jour", value=date(2026, 10, 15),
                          format="DD/MM/YYYY")
    hour = right.time_input("Heure de départ", value=time(8, 30), step=900)
    distance = left.number_input("Distance (miles)", min_value=0.1,
                                 max_value=100.0, value=3.2, step=0.1)
    passengers = right.number_input("Passagers", min_value=0, max_value=9,
                                    value=1)
    payment = left.selectbox("Paiement", list(PAYMENTS),
                             format_func=PAYMENTS.get)
    rate_code = right.selectbox("Tarif", list(RATE_CODES),
                                format_func=RATE_CODES.get,
                                disabled=payment == FLEX_FARE)
    vendor = left.selectbox("Fournisseur", list(VENDORS), index=1,
                            format_func=VENDORS.get)
    flex = payment == FLEX_FARE
    if flex:
        st.caption("Flex Fare : les données de la TLC n'ont ni code "
                   "tarifaire ni nombre de passagers pour ces courses ; le "
                   "modèle les reçoit donc vides.")
    return {"tpep_pickup_datetime": datetime.combine(day, hour),
            "PULocationID": pickup, "DOLocationID": dropoff,
            "trip_distance": distance,
            "passenger_count": None if flex else passengers,
            "VendorID": vendor,
            "RatecodeID": None if flex else rate_code,
            "payment_type": payment}


def main():
    """Page du front-end, le formulaire puis le prix estimé."""
    st.set_page_config(page_title="Prix d'une course de taxi jaune",
                       layout="centered")
    st.title("Prix d'une course de taxi jaune")
    st.caption("Ex 5 : estimation du prix payé (total_amount) par le modèle "
               "de train.py, entraîné sur la zone propre du Data Lake.")
    config = Config.from_env()
    try:
        model = load_model(config.model_path)
    except (FileNotFoundError, RuntimeError) as error:
        st.error(str(error))
        st.code("uv run python train.py", language="bash")
        st.stop()

    trip = trip_form(zone_labels(model.zones))
    try:
        price = model.predict_one(trip)
    except InputDataError as error:
        st.error(str(error))
        st.stop()
    st.metric("Prix estimé", dollars(price))
    scores = model.metadata.get("model")
    if scores:
        test_month = month_name(model.metadata["test_month"])
        st.caption(f"Erreur typique (RMSE) sur {test_month}, un mois jamais "
                   f"vu à l'entraînement : {dollars(scores['rmse'])}. Le prix "
                   "comprend le pourboire enregistré, presque toujours "
                   "absent pour un paiement en espèces.")


if __name__ == "__main__":
    main()
