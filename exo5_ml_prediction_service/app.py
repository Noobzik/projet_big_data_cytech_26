"""Démonstration Streamlit du modèle tarifaire déjà entraîné."""

import json
from datetime import date, datetime, time

import streamlit as st

from predict import DEFAULT_MODEL, load_model, predict_trip
from zones import load_zones

st.set_page_config(
    page_title="NYC Taxi — Prédiction du prix",
    page_icon="🚕",
    layout="wide",
)


@st.cache_resource
def get_pipeline(path, modified_ns):
    """Recharge le modèle lorsque son fichier est remplacé.

    Parameters
    ----------
    path : pathlib.Path
        Artefact Joblib local de confiance.
    modified_ns : int
        Date de modification, utilisée comme clé de cache.

    Returns
    -------
    sklearn.pipeline.Pipeline
        Pipeline entraîné.
    """
    return load_model(path)


def show_metrics():
    """Affiche les métriques du dernier entraînement, si disponibles."""
    path = DEFAULT_MODEL.with_name("metrics.json")
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
        rmse = float(report["test"]["rmse"])
        mae = float(report["test"]["mae"])
        baseline = float(report["baseline_test"]["rmse"])
        name = report["selected_model"]
    except (OSError, ValueError, TypeError, KeyError):
        st.sidebar.info("Métriques locales indisponibles.")
        return
    st.sidebar.subheader("Dernier entraînement local")
    st.sidebar.write(f"Modèle : {name}")
    st.sidebar.metric("RMSE test", f"{rmse:.2f} $",
                      delta=f"{rmse - baseline:+.2f} $ vs baseline",
                      delta_color="inverse")
    st.sidebar.metric("MAE test", f"{mae:.2f} $")
    st.sidebar.caption(f"Source : {report.get('dataset', 'non précisée')}")
    st.sidebar.caption("Erreurs historiques, pas un intervalle individuel.")


def main():
    """Affiche le formulaire et appelle l'inférence commune à la CLI."""
    st.title("🚕 NYC Taxi — Prédiction du prix")
    st.caption("Estimation du montant total enregistré en dollars (USD).")
    st.info("La distance doit être estimée avant le départ. Le modèle a été "
            "évalué avec les distances historiques réellement parcourues.")
    try:
        pipeline = get_pipeline(DEFAULT_MODEL,
                                DEFAULT_MODEL.stat().st_mtime_ns)
    except Exception as exc:
        st.error(f"Modèle indisponible ou incompatible : {exc}")
        st.code("uv run python train.py --month 2024-01 --threads 4")
        st.caption("Utiliser le modèle local et son environnement UV "
                   "d'origine.")
        return
    show_metrics()
    st.sidebar.success("Modèle chargé — aucun réentraînement")
    try:
        zones = load_zones()
    except (OSError, ValueError) as exc:
        st.error(f"Référentiel TLC indisponible : {exc}")
        return
    codes = sorted(zones, key=lambda code: zones[code])
    with st.form("trip"):
        left, right = st.columns(2)
        day = left.date_input("Date de départ (New York)",
                              value=date(2024, 1, 27))
        clock = right.time_input("Heure locale de départ",
                                 value=time(18, 30))
        pu = left.selectbox("Zone de départ", codes,
                            index=codes.index(161), format_func=zones.get)
        do = right.selectbox("Zone d'arrivée", codes,
                             index=codes.index(236), format_func=zones.get)
        distance = left.number_input("Distance estimée (miles)",
                                     min_value=0.01, max_value=100.0,
                                     value=5.2, step=0.1, format="%.2f")
        passengers = right.number_input("Nombre de passagers", min_value=1,
                                        max_value=8, value=2, step=1)
        submitted = st.form_submit_button("Estimer le prix", type="primary")
    if submitted:
        try:
            price = predict_trip(pipeline, datetime.combine(day, clock),
                                 distance, passengers, pu, do)
        except (ValueError, TypeError) as exc:
            st.error(f"Prédiction impossible : {exc}")
        else:
            st.metric("Montant total estimé", f"{price:.2f} $ (USD)")
            st.caption("Estimation statistique, non un tarif garanti. "
                       "Les résultats ne sont pas validés sur d'autres mois.")


if __name__ == "__main__":
    main()
