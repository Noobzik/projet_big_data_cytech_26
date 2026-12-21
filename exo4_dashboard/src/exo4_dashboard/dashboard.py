# dashboard.py
import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import create_engine, text
import plotly.io as pio

pio.templates.default = "plotly_dark"


# THEME GRAPHIQUES

COLORS = [
    "#80C8FF",
    "#0875CC",
    "#00BFA6",
    "#42A5F5",
    "#A5D6A7",
    "#9575CD",
    "#FFCA80",
    "#4DD0E1"
]

TEMPLATE = "plotly_dark"

st.set_page_config(page_title="NYC Taxi", layout="wide")

@st.cache_resource
def get_engine():
    return create_engine("postgresql+psycopg2://admin:admin@localhost:5432/nyc_taxi_dw")


@st.cache_data(ttl=3600)
def query(sql: str) -> pd.DataFrame:
    with get_engine().connect() as conn:
        return pd.read_sql(text(sql), conn)

st.title("NYC Yellow Taxi")

st.header("Analyse général")

# Indicateurs globaux
kpi = query("""
    SELECT count(*) AS trajets,
           round(sum(total_amount)) AS ca,
           round(avg(trip_distance), 2) AS distance_moyenne
    FROM dw.fact_trip
    WHERE trip_distance BETWEEN 0 AND 100 AND fare_amount >= 0
""").iloc[0]

c1, c2, c3 = st.columns(3)
c1.metric("Trajets", f"{int(kpi.trajets):,}".replace(",", " "))
c2.metric("Chiffre d'affaires ($)", f"{int(kpi.ca):,}".replace(",", " "))
c3.metric("Distance moyenne (mi)", kpi.distance_moyenne)

st.header("Analyse géographique")

# Nombres de trajets par quartier
par_quartier = query("""
    SELECT b.borough_name AS quartier,
           count(*)                      AS trajets,
           round(avg(f.total_amount), 2) AS montant_moyen
    FROM dw.fact_trip f
    JOIN dw.dim_location l ON l.location_key = f.pickup_location_key
    JOIN dw.dim_borough  b ON b.borough_key  = l.borough_key
    GROUP BY b.borough_name
    ORDER BY trajets DESC
""")

st.plotly_chart(
    px.pie(par_quartier, names="quartier", values="trajets",
           title="Nombre de trajets par quartiers", color_discrete_sequence=COLORS),
    use_container_width=True,
)

# Matrice du % de trajets qui vont d'un quartier a un autres
flux = query("""
    SELECT bp.borough_name AS depart, bd.borough_name AS arrivee, count(*) AS trajets
    FROM dw.fact_trip f
    JOIN dw.dim_location lp ON lp.location_key = f.pickup_location_key
    JOIN dw.dim_borough  bp ON bp.borough_key  = lp.borough_key
    JOIN dw.dim_location ld ON ld.location_key = f.dropoff_location_key
    JOIN dw.dim_borough  bd ON bd.borough_key  = ld.borough_key
    WHERE bp.borough_name NOT IN ('Unknown', 'N/A')
      AND bd.borough_name NOT IN ('Unknown', 'N/A')
    GROUP BY 1, 2
""")
matrice = flux.pivot(index="depart", columns="arrivee", values="trajets").fillna(0)
part = (matrice.div(matrice.sum(axis=1), axis=0) * 100).round(1)

st.plotly_chart(
    px.imshow(part, text_auto=True, color_continuous_scale="Viridis",
              labels={"x": "Quartier d'arrivée", "y": "Quartier de départ",
                      "color": "% des départs"},
              title="Où vont les trajets selon leur quartiers de départ (%)"),
    use_container_width=True,
    theme="streamlit",
)

# % de pourboire par quartier
pourboire = query("""
    SELECT l.zone_name AS zone, b.borough_name AS borough, count(*) AS trajets,
           round(100 * sum(f.tip_amount) / nullif(sum(f.fare_amount), 0), 1) AS taux_pourboire
    FROM dw.fact_trip f
    JOIN dw.dim_location     l ON l.location_key = f.pickup_location_key
    JOIN dw.dim_borough      b ON b.borough_key  = l.borough_key
    JOIN dw.dim_payment_type p ON p.payment_type_key = f.payment_type_key
    WHERE p.payment_code = 1 AND f.fare_amount > 0 AND f.tip_amount >= 0
    GROUP BY l.zone_name, b.borough_name
    HAVING count(*) >= 1000
    ORDER BY taux_pourboire DESC
    LIMIT 15
""")
st.plotly_chart(
    px.bar(pourboire, x="taux_pourboire", y="zone", color="borough", orientation="h",
           title="Zones au taux de pourboire le plus élevé (paiement par carte, %)"),
    use_container_width=True,
    theme="streamlit",
)

st.header("Analyse temporelle")

# Nombre de trajets par heure
par_heure = query("""
    SELECT t.hour_number AS heure, count(*) AS trajets
    FROM dw.fact_trip f
    JOIN dw.dim_time t ON t.time_key = f.pickup_time_key
    GROUP BY t.hour_number ORDER BY t.hour_number
""")
st.plotly_chart(px.bar(par_heure, x="heure", y="trajets",
                       title="Trajets par heure de prise en charge"),
                use_container_width=True,
                theme="streamlit")

st.subheader("Durée des trajets")

FILTRE = "trip_duration_min > 0 AND trip_duration_min < 1440"

stats = query(f"""
    SELECT count(*)                           AS trajets,
           round(avg(trip_duration_min), 2)   AS moyenne,
           percentile_cont(ARRAY[0.5, 0.9, 0.95, 0.99])
               WITHIN GROUP (ORDER BY trip_duration_min) AS q
    FROM dw.fact_trip
    WHERE {FILTRE}
""").iloc[0]


# analyse durée des trajets
mediane, p90, p95, p99 = stats.q

c1, c2, c3, c4 = st.columns(4)
c1.metric("Moyenne (min)", f"{float(stats.moyenne):.1f}")
c2.metric("Médiane (min)", f"{mediane:.1f}")
c3.metric("90e percentile (min)", f"{p90:.1f}")
c4.metric("99e percentile (min)", f"{p99:.1f}")

par_minute = query(f"""
    SELECT floor(trip_duration_min)::int AS minute,
           count(*)                      AS trajets
    FROM dw.fact_trip
    WHERE trip_duration_min > 0 AND trip_duration_min < 180
    GROUP BY 1
    ORDER BY 1
""")

col_a, col_b = st.columns(2)
largeur = 2
max_affiche = 60

d = par_minute[par_minute.minute < max_affiche].copy()
d["debut"] = (d.minute // largeur) * largeur
agg = d.groupby("debut", as_index=False)["trajets"].sum()

fig = px.line(agg, x="debut", y="trajets", markers=True,
              labels={"debut": "Durée du trajet (début d'intervalle, min)",
                      "trajets": "Nombre de trajets"},
              title=f"Trajets par durée (intervalles de {largeur} min)")
st.plotly_chart(fig, use_container_width=True,theme="streamlit")

# Transparence sur ce qui est exclu
affiches = int(d.trajets.sum())
st.caption(f"{affiches:,} trajets affichés sur {int(stats.trajets):,} "
           f"({affiches / int(stats.trajets):.1%}). Durées nulles et supérieures "
           "à 24 h exclues des statistiques.".replace(",", " "))

st.subheader("Nombre de trajets par jour")

# Nombre de trajets par jours
par_jour = query("""
    SELECT pickup_datetime::date AS date, count(*) AS trajets
    FROM dw.fact_trip
    WHERE pickup_datetime >= '2026-08-01' AND pickup_datetime < '2026-11-01'
    GROUP BY 1
    ORDER BY 1
""")

st.plotly_chart(
    px.line(par_jour, x="date", y="trajets", markers=True,
            labels={"date": "Date", "trajets": "Nombre de trajets"},
            title="Trajets par jour de prise en charge"),
    use_container_width=True,
    theme="streamlit",
)

st.caption(f"Du {par_jour.date.min()} au {par_jour.date.max()} : "
           f"{len(par_jour)} jours, {int(par_jour.trajets.sum()):,} trajets."
           .replace(",", " "))

st.header("Analyse économique")

# Par type de paiement
par_paiement = query("""
    SELECT p.payment_label AS paiement, count(*) AS trajets
    FROM dw.fact_trip f
    JOIN dw.dim_payment_type p ON p.payment_type_key = f.payment_type_key
    GROUP BY p.payment_label ORDER BY trajets DESC
""")
st.plotly_chart(px.pie(par_paiement, names="paiement", values="trajets",
                       title="Répartition par mode de paiement", color_discrete_sequence=COLORS),
                use_container_width=True,
                theme="streamlit",)



# Source des differents revenus

comp = query(f"""
    SELECT sum(f.fare_amount)::float8           AS "Tarif de base",
           sum(f.extra)::float8                 AS "Extras",
           sum(f.mta_tax)::float8               AS "Taxe MTA",
           sum(f.tip_amount)::float8            AS "Pourboires",
           sum(f.tolls_amount)::float8          AS "Péages",
           sum(f.improvement_surcharge)::float8 AS "Surcharge d'amélioration",
           sum(f.congestion_surcharge)::float8  AS "Surcharge de congestion",
           sum(f.airport_fee)::float8           AS "Frais d'aéroport",
           sum(f.cbd_congestion_fee)::float8    AS "Frais zone CBD"
    FROM dw.fact_trip f
    WHERE {FILTRE}
""").iloc[0].rename_axis("composante").reset_index(name="montant")
comp["part"] = (100 * comp.montant / comp.montant.sum()).round(2)

fig = px.bar(comp.sort_values("montant"), x="montant", y="composante", orientation="h",
             text="part", labels={"montant": "Montant total ($)", "composante": ""},
             title="Composition du chiffre d'affaires")
fig.update_traces(texttemplate="%{text} %", textposition="outside")
st.plotly_chart(fig, use_container_width=True,theme="streamlit",)


# Repartition des differents type de paiements
paiement = query(f"""
    SELECT p.payment_label AS paiement,
           count(*) AS trajets,
           sum(f.total_amount)::float8 AS ca,
           percentile_cont(0.5) WITHIN GROUP (ORDER BY f.total_amount)::float8 AS montant_median
    FROM dw.fact_trip f
    JOIN dw.dim_payment_type p ON p.payment_type_key = f.payment_type_key
    WHERE {FILTRE}
    GROUP BY p.payment_label
    ORDER BY trajets DESC
""")
paiement["part_trajets"] = (100 * paiement.trajets / paiement.trajets.sum()).round(1)

col_a, col_b = st.columns(2)
col_a.plotly_chart(px.pie(paiement, names="paiement", values="trajets",
                          title="Répartition des trajets par mode de paiement", color_discrete_sequence=COLORS),
                   use_container_width=True,theme="streamlit")
col_b.plotly_chart(px.bar(paiement, x="paiement", y="montant_median",
                          labels={"montant_median": "Montant médian ($)", "paiement": ""},
                          title="Montant médian par mode de paiement"),
                   use_container_width=True,theme="streamlit")

# Repartition du % de pourboire

# Trajets exploitables : montants positifs, sans valeurs aberrantes
FILTRE = "f.fare_amount > 0 AND f.total_amount > 0 AND f.total_amount < 1000"

ORDRE = ["0 %", "< 10 %", "10-15 %", "15-20 %", "20-25 %", "25-30 %", "≥ 30 %"]
tranches = query(f"""
    SELECT CASE
             WHEN f.tip_amount = 0                      THEN '0 %'
             WHEN f.tip_amount / f.fare_amount < 0.10   THEN '< 10 %'
             WHEN f.tip_amount / f.fare_amount < 0.15   THEN '10-15 %'
             WHEN f.tip_amount / f.fare_amount < 0.20   THEN '15-20 %'
             WHEN f.tip_amount / f.fare_amount < 0.25   THEN '20-25 %'
             WHEN f.tip_amount / f.fare_amount < 0.30   THEN '25-30 %'
             ELSE '≥ 30 %' END AS tranche,
           count(*) AS trajets
    FROM dw.fact_trip f
    JOIN dw.dim_payment_type p ON p.payment_type_key = f.payment_type_key
    WHERE {FILTRE} AND p.payment_code = 1 AND f.tip_amount >= 0
    GROUP BY 1
""")
tranches["tranche"] = pd.Categorical(tranches.tranche, categories=ORDRE, ordered=True)
tranches = tranches.sort_values("tranche")
tranches["part"] = (100 * tranches.trajets / tranches.trajets.sum()).round(1)

st.plotly_chart(
    px.bar(tranches, x="tranche", y="part", text="part",
           labels={"tranche": "Pourboire / tarif de base", "part": "% des trajets"},
           title="Répartition des pourboires (paiements par carte)"),
    use_container_width=True,
    theme="streamlit",
)