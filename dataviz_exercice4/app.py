"""
Application web interactive dont le but est d'afficher le tableau de bord de visualisation des courses de taxis jaunes de New York.
Le but est de permettre une exploration dynamique des données nettoyées grâce à des filtres latéraux,
des indicateurs clés (KPI) et plusieurs graphiques interactifs générés avec Plotly.
"""

import streamlit as st
import plotly.express as px
from database import load_trips_data
import json
from pathlib import Path
import pandas as pd
import numpy as np
import geopandas as gpd

st.set_page_config(page_title="NYC Taxi - Dataviz", layout="wide")

st.title("Analyse des courses de taxis jaunes - New York")


@st.cache_data(show_spinner="Chargement des données depuis le datamart...")
def get_data():
    """
    Récupère les données préparées via le module database et les conserve en cache dans la mémoire de Streamlit.
    Le but est d'éviter de réinterroger la base de données ou de relire le fichier Parquet à chaque fois
    que l'utilisateur modifie un filtre dans l'interface.

    :return: Tuple contenant le dataframe préparé et le libellé de la source connectée
    """
    return load_trips_data()


df, source_name = get_data()
st.caption(f"Source de données connectée : {source_name}")

# --- Filtres latéraux : permet de restreindre le périmètre d'analyse dynamiquement ---
st.sidebar.header("Filtres d'analyse")

payment_options = sorted(df["payment_label"].unique().tolist())
selected_payments = st.sidebar.multiselect(
    "Mode de paiement",
    options=payment_options,
    default=payment_options,
)

max_dist = float(min(df["trip_distance"].max(), 50.0))
dist_range = st.sidebar.slider(
    "Distance du trajet (miles)",
    min_value=0.0,
    max_value=max_dist,
    value=(0.0, 25.0),
)

hour_range = st.sidebar.slider(
    "Tranche horaire de prise en charge",
    min_value=0,
    max_value=23,
    value=(0, 23),
)

# Application des filtres sélectionnés sur le dataframe principal
filtered_df = df[
    (df["payment_label"].isin(selected_payments))
    & (df["trip_distance"].between(dist_range[0], dist_range[1]))
    & (df["pickup_hour"].between(hour_range[0], hour_range[1]))
]

# --- Indicateurs clés (KPI) : synthèse chiffrée calculée sur le périmètre filtré ---
col1, col2, col3, col4 = st.columns(4)
col1.metric("Nombre de courses", f"{len(filtered_df):,}".replace(",", " "))
col2.metric("Tarif moyen", f"{filtered_df['fare_amount'].mean():.2f} $")
col3.metric("Distance moyenne", f"{filtered_df['trip_distance'].mean():.2f} mi")
col4.metric("Durée moyenne", f"{filtered_df['duration_min'].mean():.1f} min")

st.divider()

# analyse horaire et relation distance/tarif
left_col, right_col = st.columns(2)

with left_col:
    hourly_stats = (
        filtered_df.groupby("pickup_hour", as_index=False)
        .agg(courses=("fare_amount", "count"), prix_moyen=("fare_amount", "mean"))
    )
    fig_hourly = px.bar(
        hourly_stats,
        x="pickup_hour",
        y="courses",
        color="prix_moyen",
        color_continuous_scale="Blues",
        title="Affluence et tarif moyen par heure",
        labels={"pickup_hour": "Heure", "courses": "Nombre de courses", "prix_moyen": "Tarif moyen ($)"},
    )
    st.plotly_chart(fig_hourly, use_container_width=True)

with right_col:
    x_min = float(filtered_df["trip_distance"].min())
    x_max = float(filtered_df["trip_distance"].max())
    if x_min == x_max:
        x_max = x_min + 1.0

    counts, x_edges, y_edges = np.histogram2d(
        filtered_df["trip_distance"],
        filtered_df["fare_amount"],
        bins=[60, 60],
        range=[[x_min, x_max], [0, 150]],
    )
    x_centers = np.round((x_edges[:-1] + x_edges[1:]) / 2, 2)
    y_centers = np.round((y_edges[:-1] + y_edges[1:]) / 2, 2)

    z_counts = counts.T
    z_log = np.where(z_counts > 0, np.log10(z_counts), np.nan)

    fig_scatter = px.imshow(
        z_log,
        x=x_centers,
        y=y_centers,
        origin="lower",
        aspect="auto",
        color_continuous_scale="Blues",
        title=f"Densité Distance vs Tarif ({len(filtered_df):,} courses)".replace(",", " "),
        labels={"x": "Distance (miles)", "y": "Tarif ($)", "color": "Densité (log10)"},
    )
    fig_scatter.update_traces(
        customdata=z_counts,
        hovertemplate="Distance : %{x} mi<br>Tarif : %{y} $<br>Courses : %{customdata:,.0f}<extra></extra>",
    )
    st.plotly_chart(fig_scatter, use_container_width=True)

# répartition des paiements et top des zones de départ
col_bottom_left, col_bottom_right = st.columns(2)

with col_bottom_left:
    pay_counts = filtered_df["payment_label"].value_counts().reset_index()
    pay_counts.columns = ["payment_label", "count"]
    fig_pie = px.pie(
        pay_counts,
        names="payment_label",
        values="count",
        hole=0.4,
        title="Répartition des méthodes de paiement",
    )
    st.plotly_chart(fig_pie, use_container_width=True)

with col_bottom_right:
    top_zones = (
        filtered_df.groupby(["PULocationID", "pickup_zone"], as_index=False)
        .size()
        .rename(columns={"size": "Courses"})
        .sort_values("Courses", ascending=False)
        .head(10)
    )
    fig_zones = px.bar(
        top_zones,
        x="Courses",
        y="pickup_zone",
        orientation="h",
        hover_data=["PULocationID"],
        title="Top 10 des zones de départ",
        labels={"Courses": "Nombre de départs", "pickup_zone": "Quartier / Zone TLC", "PULocationID": "ID Zone"},
    )
    fig_zones.update_layout(yaxis={"categoryorder": "total ascending"})
    st.plotly_chart(fig_zones, use_container_width=True)

@st.cache_data
def load_nyc_geojson(geojson_path: Path) -> dict:
    """Charge le GeoJSON des zones TLC, convertit les coordonnées en lat/lon et normalise l'ID."""
    gdf = gpd.read_file(geojson_path)

    # Convertit en degrés (WGS84) uniquement si les coordonnées sont encore en pieds (EPSG:2263)
    minx, miny, maxx, maxy = gdf.total_bounds
    if abs(maxx) > 180 or abs(maxy) > 90:
        gdf = gdf.set_crs("EPSG:2263", allow_override=True).to_crs("EPSG:4326")

    geojson = json.loads(gdf.to_json())

    for feature in geojson["features"]:
        props = feature.get("properties", {})
        # Recherche insensible à la casse (LocationID, locationid, location_id...)
        props_lower = {k.lower(): v for k, v in props.items()}
        loc_id = props_lower.get("locationid") or props_lower.get("location_id")
        if loc_id is not None:
            clean_id = int(float(loc_id))
            props["LocationID"] = clean_id
            feature["id"] = clean_id
    return geojson


def build_zone_heatmap(df_counts: pd.DataFrame, geojson: dict, title: str):
    """Génère une heatmap par zone de New York avec un dégradé de rouge."""
    choropleth_fn = getattr(px, "choropleth_map", None) or px.choropleth_mapbox
    style_key = "map_style" if hasattr(px, "choropleth_map") else "mapbox_style"

    # Force le même type entier (int) que dans le GeoJSON
    df_plot = df_counts.dropna(subset=["location_id"]).copy()
    df_plot["location_id"] = df_plot["location_id"].astype(int)

    fig = choropleth_fn(
        df_plot,
        geojson=geojson,
        locations="location_id",
        featureidkey="properties.LocationID",
        color="nb_courses",
        hover_name="zone",
        hover_data={"location_id": False, "nb_courses": ":,"},
        color_continuous_scale="Reds",
        center={"lat": 40.75, "lon": -73.95},
        zoom=9.3,
        opacity=0.8,
        title=title,
        labels={"nb_courses": "Courses"},
        **{style_key: "carto-positron"},
    )
    fig.update_layout(margin={"r": 0, "t": 40, "l": 0, "b": 0}, height=500)
    return fig


st.subheader("Cartographie des départs et des arrivées")
geojson_file = Path(__file__).resolve().parent / "taxi_zones.json"

if geojson_file.exists():
    nyc_geojson = load_nyc_geojson(geojson_file)

    pu_counts = (
        filtered_df.assign(zone=filtered_df["pickup_zone"].fillna("Zone " + filtered_df["PULocationID"].astype(str)))
        .groupby(["PULocationID", "zone"], as_index=False)
        .size()
        .rename(columns={"PULocationID": "location_id", "size": "nb_courses"})
    )

    do_counts = (
        filtered_df.assign(zone=filtered_df["dropoff_zone"].fillna("Zone " + filtered_df["DOLocationID"].astype(str)))
        .groupby(["DOLocationID", "zone"], as_index=False)
        .size()
        .rename(columns={"DOLocationID": "location_id", "size": "nb_courses"})
    )

    col_pu, col_do = st.columns(2)
    with col_pu:
        st.plotly_chart(
            build_zone_heatmap(pu_counts, nyc_geojson, "Prises en charge (Départs)"),
            use_container_width=True,
        )
    with col_do:
        st.plotly_chart(
            build_zone_heatmap(do_counts, nyc_geojson, "Déposes (Arrivées)"),
            use_container_width=True,
        )
else:
    st.info("Placez le fichier `taxi_zones.json` dans `dataviz_exercice4/` pour afficher les cartes.")

# --- Tableau d'inspection : aperçu brut des 50 premières lignes filtrées ---
with st.expander("Voir un extrait des données brutes"):
    st.dataframe(filtered_df.head(50), use_container_width=True)