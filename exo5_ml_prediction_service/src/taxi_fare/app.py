"""Interface Streamlit du service de prédiction (exercice 5).

Deux pages : le simulateur tarifaire et la performance du modèle. Les mêmes
pages sont intégrées à l'application unifiée de l'exercice 4.

Lancement ::

    uv run streamlit run src/taxi_fare/app.py
"""

import nyc_ui as ui
import streamlit as st

from taxi_fare.ui import performance, simulator


def main():
    """Point d'entrée multipage."""
    ui.setup("Simulateur tarifaire · NYC Taxi")
    nav = st.navigation(
        {
            "Machine Learning": [
                st.Page(
                    simulator.page,
                    title="Simulateur tarifaire",
                    icon=":material/route:",
                    url_path="simulateur",
                    default=True,
                ),
                st.Page(
                    performance.page,
                    title="Performance du modèle",
                    icon=":material/query_stats:",
                    url_path="performance",
                ),
            ]
        }
    )
    nav.run()


main()
