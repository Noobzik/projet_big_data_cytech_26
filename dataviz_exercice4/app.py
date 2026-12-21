import os

import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import bindparam, create_engine, text

DB_URL = os.getenv("DWH_URL", "postgresql+psycopg2://bigdata:bigdata123@localhost:5432/nyc_dwh")
JOURS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]

FROM = """
FROM fact_trip f
JOIN dim_date d ON d.date_id = f.pickup_date_id
JOIN dim_zone z ON z.zone_id = f.pu_zone_id
JOIN dim_borough b ON b.borough_id = z.borough_id
"""
WHERE = "WHERE (d.year * 100 + d.month) IN :months AND b.borough_name IN :boroughs"


@st.cache_resource
def get_engine():
    return create_engine(DB_URL)


@st.cache_data(ttl=600)
def query(sql, months=(), boroughs=()):
    stmt, params = text(sql), {}
    if ":months" in sql:
        stmt = stmt.bindparams(bindparam("months", expanding=True), bindparam("boroughs", expanding=True))
        params = {"months": list(months), "boroughs": list(boroughs)}
    with get_engine().connect() as conn:
        result = conn.execute(stmt, params)
        return pd.DataFrame(result.fetchall(), columns=list(result.keys()))


def fmt(x, dec=0):
    return f"{x:,.{dec}f}".replace(",", " ")


st.set_page_config(page_title="NYC Taxi - Dashboard", layout="wide")
st.title("NYC Yellow Taxi : tableau de bord")
st.caption("Source : Data Warehouse PostgreSQL (modèle en flocon), données TLC nettoyées")

# 1- Filtres
mois_dispo = query("SELECT DISTINCT pickup_date_id / 100 AS ym FROM fact_trip ORDER BY 1")["ym"].tolist()
arr_dispo = query("SELECT borough_name FROM dim_borough ORDER BY 1")["borough_name"].tolist()
mois = st.sidebar.multiselect("Mois", mois_dispo, default=mois_dispo, format_func=lambda m: f"{m // 100}-{m % 100:02d}")
arrondissements = st.sidebar.multiselect("Arrondissement de départ", arr_dispo, default=arr_dispo)
if not mois or not arrondissements:
    st.warning("Sélectionnez au moins un mois et un arrondissement.")
    st.stop()
filtres = (tuple(mois), tuple(arrondissements))

# 2- Chiffres clés
kpi = query(f"""
    SELECT COUNT(*) AS courses,
           SUM(f.total_amount)::float8 AS ca,
           AVG(f.total_amount)::float8 AS prix,
           AVG(f.trip_distance)::float8 AS distance,
           (AVG(CASE WHEN f.payment_type_id = 1 AND f.fare_amount > 0
                     THEN f.tip_amount / f.fare_amount END) * 100)::float8 AS pourboire
    {FROM} {WHERE}""", *filtres).iloc[0]
c = st.columns(5)
c[0].metric("Courses", fmt(kpi["courses"]))
c[1].metric("Chiffre d'affaires", f"{fmt(kpi['ca'] / 1e6, 1)} M$")
c[2].metric("Prix moyen", f"{kpi['prix']:.2f} $")
c[3].metric("Distance moyenne", f"{kpi['distance']:.2f} mi")
c[4].metric("Pourboire moyen (CB)", f"{kpi['pourboire']:.1f} %")

# 3- Évolution par jour et heures de pointe
gauche, droite = st.columns(2)
jour = query(f"SELECT d.full_date AS jour, COUNT(*) AS courses {FROM} {WHERE} GROUP BY 1 ORDER BY 1", *filtres)
jour["jour"] = pd.to_datetime(jour["jour"])
# Les mois chargés ne se suivent pas toujours : on laisse un trou plutôt
# qu'une droite entre février 2025 et octobre 2026.
calendrier = pd.date_range(jour["jour"].min(), jour["jour"].max(), freq="D")
jour = jour.set_index("jour").reindex(calendrier).rename_axis("jour").reset_index()
fig_jour = px.line(jour, x="jour", y="courses", title="Courses par jour")
fig_jour.update_traces(connectgaps=False)
gauche.plotly_chart(fig_jour, width="stretch")

hm = query(f"SELECT d.day_of_week AS dow, f.pickup_hour AS heure, COUNT(*) AS courses {FROM} {WHERE} GROUP BY 1, 2",
           *filtres)
pivot = hm.pivot(index="dow", columns="heure", values="courses").sort_index()
pivot.index = [JOURS[i - 1] for i in pivot.index]
droite.plotly_chart(px.imshow(pivot, aspect="auto", color_continuous_scale="Blues", title="Heures de pointe",
                              labels={"x": "Heure de départ", "y": "", "color": "Courses"}), width="stretch")

# 4- Paiements et zones de départ
gauche, droite = st.columns(2)
pay = query(f"""SELECT p.payment_type_name AS paiement, COUNT(*) AS courses
    {FROM} JOIN dim_payment_type p ON p.payment_type_id = f.payment_type_id {WHERE} GROUP BY 1""", *filtres)
gauche.plotly_chart(px.pie(pay, names="paiement", values="courses", hole=0.4, title="Modes de paiement"),
                    width="stretch")

top = query(f"""SELECT z.zone_name || ' (' || b.borough_name || ')' AS zone, COUNT(*) AS courses
    {FROM} {WHERE} GROUP BY 1 ORDER BY 2 DESC LIMIT 10""", *filtres)
droite.plotly_chart(px.bar(top.sort_values("courses"), x="courses", y="zone", orientation="h",
                           title="Top 10 des zones de départ"), width="stretch")

# 5- Par arrondissement
arr = query(f"""SELECT b.borough_name, COUNT(*),
           ROUND(AVG(f.total_amount), 2)::float8,
           ROUND(AVG(f.trip_distance), 2)::float8,
           ROUND(AVG(f.trip_duration_min), 1)::float8
    {FROM} {WHERE} GROUP BY 1 ORDER BY 2 DESC""", *filtres)
arr.columns = ["Arrondissement", "Courses", "Prix moyen ($)", "Distance moyenne (mi)", "Durée moyenne (min)"]
st.subheader("Par arrondissement de départ")
st.dataframe(arr, hide_index=True, width="stretch")
