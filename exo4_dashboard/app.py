"""Dashboard des courses de taxis jaunes de New York (exercice 4).

Le dashboard interroge directement le Data Warehouse PostgreSQL : la table
de faits fact_trip (alimentee par la branche 2 du job Spark) et les
dimensions du modele en flocon de l'exercice 3.

Lancement : ``uv run streamlit run app.py``
"""
import os

import altair as alt
import pandas as pd
import streamlit as st
from sqlalchemy import create_engine, text

COULEUR = "#257de0"  # une seule serie par graphique, donc un seul bleu
JOURS = {1: "lun.", 2: "mar.", 3: "mer.", 4: "jeu.", 5: "ven.", 6: "sam.",
         7: "dim."}

# Jointure commune a toutes les requetes : zone de depart -> arrondissement
# (c'est la partie "flocon" du modele)
JOINTURE = """
FROM fact_trip f
JOIN dim_zone z ON z.location_id = f.pu_location_id
JOIN dim_borough b ON b.borough_id = z.borough_id
"""

st.set_page_config(page_title="Taxis NYC", layout="wide")


@st.cache_resource
def get_engine():
    """Connexion a PostgreSQL, avec les memes variables que le job Spark."""
    host = os.getenv("PG_HOST", "localhost")
    port = os.getenv("PG_PORT", "5432")
    db = os.getenv("PG_DB", "nyc_dwh")
    user = os.getenv("PG_USER", "dwh")
    password = os.getenv("PG_PASSWORD", "dwh")
    return create_engine(
        f"postgresql+psycopg2://{user}:{password}@{host}:{port}/{db}"
    )


@st.cache_data(ttl=600)
def lire(sql, params=None):
    """Execute une requete SQL et renvoie le resultat dans un DataFrame."""
    with get_engine().connect() as conn:
        return pd.read_sql(text(sql), conn, params=params)


def nombre(valeur, decimales=0):
    """Formate un nombre a la francaise (espace pour les milliers)."""
    texte = f"{float(valeur):,.{decimales}f}"
    return texte.replace(",", " ").replace(".", ",")


def barres_horizontales(df, categorie, valeur, titre, tooltip):
    """Barres horizontales triees de la plus grande a la plus petite."""
    return (
        alt.Chart(df)
        .mark_bar(color=COULEUR, cornerRadiusEnd=4, size=22)
        .encode(
            x=alt.X(f"{valeur}:Q", title=titre, axis=alt.Axis(format="~s")),
            y=alt.Y(f"{categorie}:N", sort="-x", title=None,
                    axis=alt.Axis(labelLimit=260)),
            tooltip=tooltip,
        )
        .properties(height=320)
    )


# ---------------------------------------------------------------- En-tete
st.title("Courses des taxis jaunes de New York")

periode = lire(
    "SELECT MIN(pickup_ts) AS debut, MAX(pickup_ts) AS fin FROM fact_trip"
)
if periode["debut"].isna().iloc[0]:
    st.error("La table fact_trip est vide : lancez d'abord le job de "
             "l'exercice 2.")
    st.stop()
debut = pd.to_datetime(periode["debut"].iloc[0])
fin = pd.to_datetime(periode["fin"].iloc[0])
st.caption(f"Source : Data Warehouse PostgreSQL (fact_trip + dimensions), "
           f"courses du {debut:%d/%m/%Y} au {fin:%d/%m/%Y}.")

# Filtre unique : l'arrondissement de depart
liste = lire("SELECT borough_name FROM dim_borough ORDER BY borough_name")
colonne_filtre, _ = st.columns([1, 3])
choix = colonne_filtre.selectbox(
    "Arrondissement de départ", ["Tous"] + liste["borough_name"].tolist()
)
if choix == "Tous":
    filtre, params = "", None
else:
    filtre = "WHERE b.borough_name = :arrondissement"
    params = {"arrondissement": choix}

# ------------------------------------------------------------------- KPI
kpi = lire(f"""
SELECT COUNT(*) AS nb_courses, SUM(f.total_amount) AS ca,
       AVG(f.total_amount) AS prix_moyen, AVG(f.trip_distance) AS distance,
       AVG(f.tip_amount) AS pourboire
{JOINTURE}{filtre}""", params).iloc[0]

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Courses", nombre(kpi["nb_courses"]), border=True)
c2.metric("Chiffre d'affaires", f"{nombre(float(kpi['ca']) / 1e6, 1)} M$",
          border=True)
c3.metric("Prix moyen", f"{nombre(kpi['prix_moyen'], 2)} $", border=True)
c4.metric("Distance moyenne", f"{nombre(kpi['distance'], 2)} miles",
          border=True)
c5.metric("Pourboire moyen", f"{nombre(kpi['pourboire'], 2)} $",
          border=True)

activite, zones, paiements = st.tabs(
    ["Activité", "Zones", "Paiements et tarifs"]
)

# --------------------------------------------------------------- Activite
with activite:
    jours = lire(f"""
SELECT d.full_date AS jour, d.weekday AS jour_semaine,
       COUNT(*) AS nb_courses
{JOINTURE}JOIN dim_date d ON d.date_key = f.pickup_date_key
{filtre}
GROUP BY d.full_date, d.weekday
ORDER BY d.full_date""", params)
    jours["jour"] = pd.to_datetime(jours["jour"])
    jours["libelle"] = (jours["jour_semaine"].map(JOURS) + " "
                        + jours["jour"].dt.strftime("%d/%m"))

    heures = lire(f"""
SELECT CAST(EXTRACT(HOUR FROM f.pickup_ts) AS INTEGER) AS heure,
       COUNT(*) AS nb_courses
{JOINTURE}{filtre}
GROUP BY 1
ORDER BY 1""", params)

    gauche, droite = st.columns(2)
    gauche.subheader("Courses par jour")
    gauche.altair_chart(
        alt.Chart(jours)
        .mark_line(color=COULEUR, strokeWidth=2,
                   point=alt.OverlayMarkDef(color=COULEUR, size=64))
        .encode(
            x=alt.X("jour:T", title=None, axis=alt.Axis(format="%d/%m")),
            y=alt.Y("nb_courses:Q", title="Nombre de courses"),
            tooltip=[
                alt.Tooltip("libelle:N", title="Jour"),
                alt.Tooltip("nb_courses:Q", title="Courses", format=","),
            ],
        )
        .properties(height=320),
        width="stretch",
    )

    droite.subheader("Courses par heure de prise en charge")
    droite.altair_chart(
        alt.Chart(heures)
        .mark_bar(color=COULEUR, cornerRadiusEnd=4)
        .encode(
            x=alt.X("heure:O", title="Heure",
                    axis=alt.Axis(labelAngle=0)),
            y=alt.Y("nb_courses:Q", title="Nombre de courses"),
            tooltip=[
                alt.Tooltip("heure:O", title="Heure"),
                alt.Tooltip("nb_courses:Q", title="Courses", format=","),
            ],
        )
        .properties(height=320),
        width="stretch",
    )

    with st.expander("Voir les données"):
        t1, t2 = st.columns(2)
        t1.dataframe(jours[["libelle", "nb_courses"]], hide_index=True)
        t2.dataframe(heures, hide_index=True)

# ------------------------------------------------------------------ Zones
with zones:
    arrondissements = lire(f"""
SELECT b.borough_name AS arrondissement, COUNT(*) AS nb_courses,
       SUM(f.total_amount) AS ca
{JOINTURE}{filtre}
GROUP BY b.borough_name""", params)

    top_zones = lire(f"""
SELECT z.zone_name AS zone, b.borough_name AS arrondissement,
       COUNT(*) AS nb_courses
{JOINTURE}{filtre}
GROUP BY z.location_id, z.zone_name, b.borough_name
ORDER BY nb_courses DESC
LIMIT 10""", params)

    gauche, droite = st.columns(2)
    gauche.subheader("Chiffre d'affaires par arrondissement de départ")
    gauche.altair_chart(
        barres_horizontales(
            arrondissements, "arrondissement", "ca", "Chiffre d'affaires ($)",
            [
                alt.Tooltip("arrondissement:N", title="Arrondissement"),
                alt.Tooltip("ca:Q", title="CA ($)", format=",.0f"),
                alt.Tooltip("nb_courses:Q", title="Courses", format=","),
            ],
        ),
        width="stretch",
    )

    droite.subheader("Top 10 des zones de départ")
    droite.altair_chart(
        barres_horizontales(
            top_zones, "zone", "nb_courses", "Nombre de courses",
            [
                alt.Tooltip("zone:N", title="Zone"),
                alt.Tooltip("arrondissement:N", title="Arrondissement"),
                alt.Tooltip("nb_courses:Q", title="Courses", format=","),
            ],
        ),
        width="stretch",
    )

    with st.expander("Voir les données"):
        t1, t2 = st.columns(2)
        t1.dataframe(arrondissements, hide_index=True)
        t2.dataframe(top_zones, hide_index=True)

# ---------------------------------------------------- Paiements et tarifs
with paiements:
    types_paiement = lire(f"""
SELECT p.label AS paiement, COUNT(*) AS nb_courses,
       AVG(f.tip_amount) AS pourboire_moyen
{JOINTURE}JOIN dim_payment_type p ON p.payment_type_id = f.payment_type_id
{filtre}
GROUP BY p.label""", params)
    types_paiement["part"] = (types_paiement["nb_courses"]
                              / types_paiement["nb_courses"].sum())

    tarifs = lire(f"""
SELECT r.label AS tarif, COUNT(*) AS nb_courses,
       AVG(f.total_amount) AS prix_moyen
{JOINTURE}JOIN dim_rate_code r ON r.rate_code_id = f.rate_code_id
{filtre}
GROUP BY r.label""", params)

    gauche, droite = st.columns(2)
    gauche.subheader("Courses par moyen de paiement")
    gauche.altair_chart(
        barres_horizontales(
            types_paiement, "paiement", "nb_courses", "Nombre de courses",
            [
                alt.Tooltip("paiement:N", title="Paiement"),
                alt.Tooltip("nb_courses:Q", title="Courses", format=","),
                alt.Tooltip("part:Q", title="Part", format=".1%"),
                alt.Tooltip("pourboire_moyen:Q", title="Pourboire moyen ($)",
                            format=".2f"),
            ],
        ),
        width="stretch",
    )

    droite.subheader("Prix moyen par type de tarif")
    droite.altair_chart(
        barres_horizontales(
            tarifs, "tarif", "prix_moyen", "Prix moyen ($)",
            [
                alt.Tooltip("tarif:N", title="Tarif"),
                alt.Tooltip("prix_moyen:Q", title="Prix moyen ($)",
                            format=".2f"),
                alt.Tooltip("nb_courses:Q", title="Courses", format=","),
            ],
        ),
        width="stretch",
    )

    with st.expander("Voir les données"):
        t1, t2 = st.columns(2)
        t1.dataframe(types_paiement, hide_index=True)
        t2.dataframe(tarifs, hide_index=True)
