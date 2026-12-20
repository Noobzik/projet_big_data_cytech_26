"""Dashboard décisionnel des taxis jaunes NYC."""

import pandas as pd
import plotly.express as px
import streamlit as st

from database import execute_query
from queries import QUERIES, filter_params

YELLOW = "#F5C518"
CACHE_TTL = 300
THEME = "plotly_dark"

st.set_page_config(
    page_title="NYC Yellow Taxi Analytics",
    page_icon="🚕",
    layout="wide",
)


def format_number(value, decimals=0):
    """Formate un nombre pour un affichage en français."""
    return f"{value:,.{decimals}f}".replace(",", " ").replace(".", ",")


@st.cache_data(ttl=CACHE_TTL)
def load_filter_options():
    """Charge les bornes temporelles des faits et les arrondissements."""
    return execute_query(QUERIES["bounds"])[0], execute_query(QUERIES["boroughs"])


@st.cache_data(ttl=CACHE_TTL)
def load_dashboard(start, end, borough_id):
    """Exécute les agrégations SQL pour la même sélection."""
    params = filter_params(start, end, borough_id)
    return {
        name: execute_query(QUERIES[name], params)
        for name in ("kpis", "hourly", "geography", "daily", "payments")
    }


def show_charts(data):
    """Construit les quatre visualisations à partir des agrégats SQL."""
    hourly = pd.DataFrame(data["hourly"], columns=["heure", "nombre_courses"])
    hourly = (hourly.set_index("heure").reindex(range(24), fill_value=0)
              .rename_axis("heure").reset_index())
    geography = pd.DataFrame(
        data["geography"], columns=["arrondissement", "nombre_courses"]
    )
    daily = pd.DataFrame(
        data["daily"], columns=["jour", "montant_total", "nombre_courses"]
    )
    daily["jour"] = pd.to_datetime(daily["jour"])
    daily["montant_total"] = daily["montant_total"].astype(float)
    payments = pd.DataFrame(
        data["payments"],
        columns=["moyen_paiement", "nombre_courses", "pourcentage"],
    )
    payments["pourcentage"] = payments["pourcentage"].astype(float)

    fig_hourly = px.bar(
        hourly, x="heure", y="nombre_courses",
        title="Nombre de courses par heure",
        labels={"heure": "Heure de prise en charge",
                "nombre_courses": "Nombre de courses"},
        color_discrete_sequence=[YELLOW], template=THEME,
    )
    fig_hourly.update_layout(xaxis=dict(dtick=2), height=400, showlegend=False)
    fig_borough = px.bar(
        geography, x="nombre_courses", y="arrondissement", orientation="h",
        title="Nombre de courses par arrondissement",
        labels={"arrondissement": "Arrondissement de départ",
                "nombre_courses": "Nombre de courses"},
        color_discrete_sequence=[YELLOW], template=THEME,
    )
    fig_borough.update_layout(
        height=400, showlegend=False, yaxis=dict(categoryorder="total ascending"),
    )
    fig_daily = px.line(
        daily, x="jour", y="montant_total",
        title="Évolution quotidienne des montants facturés",
        labels={"jour": "Date de prise en charge",
                "montant_total": "Montant facturé ($)",
                "nombre_courses": "Nombre de courses"},
        hover_data={"nombre_courses": True}, markers=True,
        color_discrete_sequence=[YELLOW], template=THEME,
    )
    fig_daily.update_layout(
        height=400, showlegend=False,
        yaxis=dict(tickformat=",.0f", ticksuffix=" $"),
        xaxis=dict(tickformat="%d/%m/%Y"),
    )
    fig_payment = px.pie(
        payments, names="moyen_paiement", values="nombre_courses", hole=0.55,
        title="Répartition des moyens de paiement",
        labels={"moyen_paiement": "Moyen de paiement",
                "nombre_courses": "Nombre de courses"},
        color="moyen_paiement",
        color_discrete_map={
            "Credit card": YELLOW, "Cash": "#4CA6C6",
            "No charge": "#9AA4B2", "Dispute": "#D87575",
            "Unknown": "#A18BC8", "Voided trip": "#76838F",
            "Flex Fare trip": "#75B798",
        },
        template=THEME,
    )
    fig_payment.update_traces(
        textinfo="percent", textposition="auto",
        hovertemplate="%{label}<br>Courses : %{value:,}<br>Part : %{percent:.2%}<extra></extra>",
    )
    fig_payment.update_layout(height=400, legend_title_text="Paiement")

    left, right = st.columns(2)
    left.plotly_chart(fig_hourly, use_container_width=True, key="hourly")
    right.plotly_chart(fig_borough, use_container_width=True, key="geography")
    left, right = st.columns(2)
    left.plotly_chart(fig_daily, use_container_width=True, key="daily")
    right.plotly_chart(fig_payment, use_container_width=True, key="payments")

    with st.expander("Détail des moyens de paiement"):
        st.dataframe(payments, hide_index=True, use_container_width=True)
        st.caption("Les pourcentages SQL sont arrondis à deux décimales.")


def main():
    st.title("🚕 NYC Yellow Taxi Analytics")
    st.caption("Analyse décisionnelle des taxis jaunes de New York")
    st.sidebar.header("Filtres")
    if st.sidebar.button("Actualiser les données", key="refresh"):
        load_filter_options.clear()
        load_dashboard.clear()
    bounds, boroughs = load_filter_options()
    st.success("Connexion au Data Warehouse réussie")
    if bounds["debut"] is None:
        st.info("Aucune course disponible. Exécuter d'abord l'exercice 2.")
        return

    start, end = bounds["debut"], bounds["fin"]
    dates = st.sidebar.date_input(
        "Période de prise en charge", value=(start, end),
        min_value=start, max_value=end, format="DD/MM/YYYY",
    )
    if not isinstance(dates, (tuple, list)) or len(dates) != 2:
        st.info("Sélectionner les deux dates de la période.")
        return
    names = {0: "Tous les arrondissements"}
    names.update({row["arrondissement_id"]: row["nom"] for row in boroughs})
    borough_id = st.sidebar.selectbox(
        "Arrondissement de départ", options=list(names), format_func=names.get,
    )
    st.sidebar.caption("Tous les indicateurs suivent les mêmes filtres.")
    st.caption(
        f"Du {dates[0]:%d/%m/%Y} au {dates[1]:%d/%m/%Y} · {names[borough_id]}"
    )
    data = load_dashboard(dates[0], dates[1], borough_id)
    kpis = data["kpis"][0]
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Nombre de courses", format_number(kpis["nombre_courses"]))
    col2.metric("Montant total facturé", f'{format_number(kpis["montant_total"], 2)} $')
    col3.metric("Prix moyen", f'{format_number(kpis["prix_moyen"], 2)} $')
    col4.metric("Distance moyenne", f'{format_number(kpis["distance_moyenne"], 2)} mi')
    st.divider()
    if kpis["nombre_courses"] == 0:
        st.info("Aucune course ne correspond aux filtres sélectionnés.")
        return
    st.subheader("Analyse de l'activité")
    show_charts(data)
    st.caption("Source : Data Warehouse NYC TLC · courses conformes au contrat de données.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        st.error(f"Erreur de chargement du dashboard : {error}")
