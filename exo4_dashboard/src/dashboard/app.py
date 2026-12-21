"""NYC Taxi Analytics : application Streamlit multipage (exercice 4).

Regroupe trois espaces :

- Business Intelligence : tableau de bord connecté au Data Warehouse
  PostgreSQL (modèle en flocon de l'exercice 3) ;
- Machine Learning : simulateur et performance du modèle de l'exercice 5
  (paquet ``taxi_fare``) ;
- Data Engineering : architecture du pipeline et qualité des données.

Lancement ::

    uv run streamlit run src/dashboard/app.py
"""

import nyc_ui as ui
import streamlit as st

import bi
import engineering
import filters
from taxi_fare.ui import performance, simulator


def build_pages():
    """Déclare les pages et leurs sections de navigation.

    Returns
    -------
    tuple
        ``(sections, pages_bi)`` : dictionnaire des sections et liste des
        pages qui utilisent les filtres globaux.
    """
    bi_pages = [
        st.Page(bi.overview, title="Vue d'ensemble",
                icon=":material/space_dashboard:", url_path="vue-ensemble",
                default=True),
        st.Page(bi.activity, title="Activité",
                icon=":material/show_chart:", url_path="activite"),
        st.Page(bi.geography, title="Géographie",
                icon=":material/map:", url_path="geographie"),
        st.Page(bi.prices, title="Prix et paiements",
                icon=":material/payments:", url_path="prix"),
        st.Page(bi.traffic, title="Trafic",
                icon=":material/traffic:", url_path="trafic"),
    ]
    sections = {
        "Business Intelligence": bi_pages,
        "Machine Learning": [
            st.Page(simulator.page, title="Simulateur tarifaire",
                    icon=":material/route:", url_path="simulateur"),
            st.Page(performance.page, title="Performance du modèle",
                    icon=":material/query_stats:", url_path="performance"),
        ],
        "Data Engineering": [
            st.Page(engineering.architecture, title="Architecture",
                    icon=":material/account_tree:", url_path="architecture"),
            st.Page(engineering.data_quality, title="Qualité des données",
                    icon=":material/verified:", url_path="qualite"),
        ],
    }
    return sections, bi_pages


def main():
    """Point d'entrée multipage."""
    ui.setup("NYC Taxi Analytics")
    sections, bi_pages = build_pages()
    nav = st.navigation(sections, expanded=True)

    try:
        has_data = not filters.months().empty
    except Exception as exc:  # base arrêtée, mauvaise URL...
        st.error(f"Connexion au Data Warehouse impossible : {exc}")
        st.stop()
    if not has_data:
        st.warning("La table fact_trip est vide : lancer l'exercice 2.")
        st.stop()

    if nav.title in {p.title for p in bi_pages}:
        st.session_state["filters"] = filters.sidebar_filters()
    nav.run()


main()
