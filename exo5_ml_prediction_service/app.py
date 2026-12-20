"""Interface Streamlit pour estimer le prix payé avec la distance connue."""

from datetime import date, datetime, time
from pathlib import Path

import joblib
import pandas as pd
import streamlit as st

from prediction import predire


DOSSIER = Path(__file__).resolve().parent
MODELE = DOSSIER / "modele_distance.joblib"
ZONES = DOSSIER.parent / "exo3_sql_olap/references/taxi_zone_lookup.csv"


@st.cache_resource
def charger_modele(chemin, modification):
    """Charger le modèle et actualiser le cache après un réentraînement.

    Parameters
    ----------
    chemin : pathlib.Path
        Chemin de l’artefact joblib.
    modification : int
        Date de modification en nanosecondes utilisée comme clé de cache.

    Returns
    -------
    sklearn.pipeline.Pipeline
        Modèle entraîné avec la distance parcourue.
    """
    return joblib.load(chemin)


st.set_page_config(page_title="Prix d’une course · Taxi jaune", page_icon="🚕")
st.title("Estimer le prix d’une course")
st.write(
    "Renseignez le trajet d’un taxi jaune de New York et la distance "
    "réellement parcourue."
)

if not MODELE.is_file():
    st.error("Le modèle sauvegardé est introuvable. Entraînez-le d’abord.")
    st.code(
        "uv run python prediction.py entrainer --avec-distance "
        "--modele modele_distance.joblib",
        language="bash",
    )
    st.stop()

zones = pd.read_csv(ZONES).sort_values(["Borough", "Zone"])
libelles = {
    ligne.LocationID: f"{ligne.Borough} · {ligne.Zone} ({ligne.LocationID})"
    for ligne in zones.itertuples(index=False)
}
identifiants = list(libelles)

with st.form("course"):
    gauche, droite = st.columns(2)
    depart = gauche.selectbox(
        "Zone de départ", identifiants, index=identifiants.index(161),
        format_func=libelles.__getitem__,
    )
    arrivee = droite.selectbox(
        "Zone d’arrivée", identifiants, index=identifiants.index(132),
        format_func=libelles.__getitem__,
    )
    jour = gauche.date_input("Date de départ", date(2026, 9, 30))
    heure = droite.time_input("Heure de départ à New York", time(16))
    distance = st.number_input(
        "Distance parcourue (miles)", min_value=0.0, value=18.5, step=0.1,
    )
    calculer = st.form_submit_button("Estimer le prix", type="primary")

if calculer:
    try:
        modele = charger_modele(MODELE, MODELE.stat().st_mtime_ns)
        prix = predire(
            modele, depart, arrivee, datetime.combine(jour, heure).isoformat(),
            distance=distance,
        )
        st.metric("Prix total estimé", f"{prix:.2f} $".replace(".", ","))
    except (OSError, ValueError) as erreur:
        st.error(f"Estimation impossible. {erreur}")
