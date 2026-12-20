"""Ex 4, tableau de bord Streamlit des taxis jaunes de New York.

Il lit le Data Warehouse PostgreSQL de l'Ex 3, rempli par le job Spark de
l'Ex 2. Pour le lancer depuis ``exo4_dashboard/``

    uv run streamlit run app.py
"""
import pandas as pd
import streamlit as st
from sqlalchemy.exc import SQLAlchemyError

from dashboard import charts, queries
from dashboard.db import database_url
from dashboard.formatting import (day_label, format_compact, format_number,
                                  month_label)

# Durée de vie du cache des requêtes, en secondes. Les agrégats ne changent
# qu'après un chargement de l'Ex 2. C'est un commentaire et pas une chaîne, car
# Streamlit afficherait une chaîne isolée dans la page.
CACHE_SECONDS = 600


def fetch(conn, sql, period=None):
    """Exécute une requête du module ``queries``, avec un cache.

    Parameters
    ----------
    conn : streamlit.connections.SQLConnection
        Connexion au Data Warehouse.
    sql : str
        La requête.
    period : dashboard.queries.Period, optional
        La période choisie, si la requête en dépend.

    Returns
    -------
    pandas.DataFrame
        Le résultat de la requête.
    """
    params = period.params if period is not None else None
    return conn.query(sql, params=params, ttl=CACHE_SECONDS,
                      show_spinner=False)


def show_chart(chart, table, caption=None):
    """Affiche un graphique, puis sa table de données dans un volet.

    Parameters
    ----------
    chart : altair.TopLevelMixin
        Le graphique, sans le style commun.
    table : pandas.DataFrame
        Les données du graphique, avec des noms de colonnes lisibles.
    caption : str, optional
        Une phrase de lecture sous le graphique.
    """
    st.altair_chart(charts.finish(chart), width="stretch", theme=None)
    if caption:
        st.caption(caption)
    with st.expander("Voir les données"):
        st.dataframe(table, hide_index=True)


def choose_period(months):
    """Affiche le choix de la période et renvoie la période choisie.

    Parameters
    ----------
    months : list of int
        Les mois présents dans le Data Warehouse (AAAAMM), dans l'ordre.

    Returns
    -------
    dashboard.queries.Period
        La période choisie (toute la période disponible par défaut).
    """
    if len(months) == 1:
        st.caption(f"Période : {month_label(months[0])}")
        return queries.Period(months[0], months[0])
    first, last = st.select_slider(
        "Période", options=months, value=(months[0], months[-1]),
        format_func=month_label)
    return queries.Period(first, last)


def show_kpis(conn, period):
    """Affiche les indicateurs clés de la période.

    Parameters
    ----------
    conn : streamlit.connections.SQLConnection
        Connexion au Data Warehouse.
    period : dashboard.queries.Period
        La période choisie.
    """
    kpis = fetch(conn, queries.KPIS, period).iloc[0]
    trips = kpis["trips"]
    tiles = [
        ("Courses", format_compact(trips), None),
        ("Chiffre d'affaires", format_compact(kpis["total_amount"]) + " $",
         "Somme de total_amount : tarif, suppléments, taxes, péages et "
         "pourboires payés par carte."),
        ("Prix moyen d'une course",
         format_number(kpis["total_amount"] / trips, 2) + " $", None),
        ("Distance moyenne",
         format_number(kpis["trip_distance"] / trips, 2) + " miles", None),
        ("Durée moyenne",
         format_number(kpis["trip_duration_s"] / trips / 60, 1) + " min",
         None),
        ("Pourboire, carte",
         format_number(kpis["card_tip_rate"] * 100, 1) + " %",
         "Pourboires divisés par le tarif (fare_amount), pour les courses "
         "payées par carte : les pourboires en espèces ne sont pas "
         "enregistrés."),
    ]
    columns = st.columns(len(tiles))
    for column, (label, value, help_text) in zip(columns, tiles):
        column.metric(label, value, help=help_text)


def show_trend(conn, period):
    """Onglet « Évolution », courses par jour et par mois, prix moyen.

    Parameters
    ----------
    conn : streamlit.connections.SQLConnection
        Connexion au Data Warehouse.
    period : dashboard.queries.Period
        La période choisie.
    """
    daily = fetch(conn, queries.DAILY, period)
    st.subheader("Courses par jour")
    show_chart(
        charts.daily_trips(daily),
        daily.rename(columns={"full_date": "Jour", "trips": "Courses",
                              "total_amount": "Chiffre d'affaires ($)"}),
        "Le rythme est hebdomadaire. Survoler la courbe donne la date et "
        "le nombre de courses de chaque jour.")
    monthly = fetch(conn, queries.MONTHLY, period)
    table = monthly.assign(Mois=monthly["month_id"].map(month_label))
    table = table.rename(columns={
        "trips": "Courses", "average_total": "Prix moyen ($)",
        "average_distance": "Distance moyenne (miles)"})
    left, right = st.columns(2)
    with left:
        st.subheader("Courses par mois")
        show_chart(charts.monthly_columns(monthly, "trips", "Courses",
                                          ",d"),
                   table[["Mois", "Courses"]])
    with right:
        st.subheader("Prix moyen d'une course")
        show_chart(charts.monthly_line(monthly, "average_total",
                                       "Prix moyen ($)", "$,.2f"),
                   table[["Mois", "Prix moyen ($)",
                          "Distance moyenne (miles)"]])


def show_time_profile(conn, period):
    """Onglet « Heures et jours », affluence et vitesse selon l'heure.

    Parameters
    ----------
    conn : streamlit.connections.SQLConnection
        Connexion au Data Warehouse.
    period : dashboard.queries.Period
        La période choisie.
    """
    hourly = fetch(conn, queries.HOURLY, period)
    days = fetch(conn, queries.DAYS_PER_WEEKDAY, period)
    hourly = hourly.merge(days, on="day_of_week")
    hourly["day"] = hourly["day_of_week"].map(day_label)
    hourly["trips_per_hour"] = hourly["trips"] / hourly["days"]
    st.subheader("Affluence selon le jour et l'heure")
    show_chart(
        charts.week_hour_heatmap(hourly),
        hourly.sort_values(["day_of_week", "hour"])[
            ["day", "hour", "trips_per_hour"]].rename(columns={
                "day": "Jour", "hour": "Heure",
                "trips_per_hour": "Courses sur une heure (moyenne)"}),
        "Nombre moyen de courses commencées pendant une heure donnée, "
        "pour chaque jour de la semaine.")

    hourly["day_type"] = hourly["day_of_week"].map(
        lambda day: "Week-end" if day >= 6 else "Semaine")
    speed = (hourly.groupby(["day_type", "hour"], as_index=False)
             [["trip_distance", "trip_duration_s"]].sum())
    speed["speed_mph"] = (speed["trip_distance"]
                          / speed["trip_duration_s"] * 3600)
    st.subheader("Vitesse moyenne des taxis selon l'heure")
    show_chart(
        charts.speed_by_hour(speed),
        speed.pivot(index="hour", columns="day_type", values="speed_mph")
        .reset_index().rename(columns={"hour": "Heure"}),
        "Distance totale divisée par la durée totale des courses "
        "commencées à cette heure-là (1 mph = 1,6 km/h).")


def show_zones(conn, period):
    """Onglet « Zones », départs, arrondissements et flux.

    Parameters
    ----------
    conn : streamlit.connections.SQLConnection
        Connexion au Data Warehouse.
    period : dashboard.queries.Period
        La période choisie.
    """
    zones = fetch(conn, queries.TOP_PICKUP_ZONES, period)
    zones["zone"] = zones["zone_name"] + " (" + zones["borough_name"] + ")"
    duplicated = zones["zone"].duplicated(keep=False)
    zones.loc[duplicated, "zone"] += (
        " n° " + zones.loc[duplicated, "location_id"].astype(str))
    flows = fetch(conn, queries.BOROUGH_FLOWS, period)
    pickups = (flows.groupby("pickup_borough", as_index=False)["trips"]
               .sum().sort_values("trips", ascending=False))
    dropoffs = (flows.groupby("dropoff_borough", as_index=False)["trips"]
                .sum().sort_values("trips", ascending=False))

    left, right = st.columns([3, 2])
    with left:
        st.subheader("Les 15 zones de départ les plus fréquentes")
        show_chart(
            charts.ranked_bars(zones, "zone", "trips", "Courses", ",d"),
            zones[["zone", "trips", "total_amount"]].rename(columns={
                "zone": "Zone", "trips": "Courses",
                "total_amount": "Chiffre d'affaires ($)"}))
    with right:
        st.subheader("Départs par arrondissement")
        show_chart(
            charts.ranked_bars(pickups, "pickup_borough", "trips",
                               "Courses", ",d"),
            pickups.rename(columns={"pickup_borough": "Arrondissement",
                                    "trips": "Courses"}))
        st.subheader("Arrivées par arrondissement")
        show_chart(
            charts.ranked_bars(dropoffs, "dropoff_borough", "trips",
                               "Courses", ",d"),
            dropoffs.rename(columns={"dropoff_borough": "Arrondissement",
                                     "trips": "Courses"}))
    with st.expander("Flux entre arrondissements (départ en ligne, "
                     "arrivée en colonne)"):
        st.dataframe(
            flows.pivot_table(index="pickup_borough",
                              columns="dropoff_borough", values="trips",
                              fill_value=0, aggfunc="sum"))


def show_payments(conn, period):
    """Onglet « Paiements », modes de paiement et fournisseurs.

    Parameters
    ----------
    conn : streamlit.connections.SQLConnection
        Connexion au Data Warehouse.
    period : dashboard.queries.Period
        La période choisie.
    """
    payments = fetch(conn, queries.PAYMENTS, period)
    payments["share"] = payments["trips"] / payments["trips"].sum()
    vendors = fetch(conn, queries.VENDORS, period)
    left, right = st.columns(2)
    with left:
        st.subheader("Courses par mode de paiement")
        show_chart(
            charts.ranked_bars(payments, "payment_type", "trips",
                               "Courses", ",d"),
            payments.rename(columns={
                "payment_type": "Mode de paiement", "trips": "Courses",
                "share": "Part des courses",
                "average_total": "Prix moyen ($)",
                "tip_rate": "Pourboire (part du tarif)"}),
            "Flex Fare : course à prix fixé à la réservation (dictionnaire "
            "de la TLC). Les pourboires en espèces ne sont pas enregistrés.")
    with right:
        st.subheader("Courses par fournisseur")
        show_chart(
            charts.ranked_bars(vendors, "vendor", "trips", "Courses",
                               ",d"),
            vendors.rename(columns={"vendor": "Fournisseur",
                                    "trips": "Courses",
                                    "average_total": "Prix moyen ($)"}),
            "Le fournisseur est la société qui équipe le taxi de son "
            "taximètre et transmet les données.")


def show_quality(conn, period):
    """Onglet « Qualité des données », bilan des chargements de l'Ex 2.

    Parameters
    ----------
    conn : streamlit.connections.SQLConnection
        Connexion au Data Warehouse.
    period : dashboard.queries.Period
        La période choisie.
    """
    loads = fetch(conn, queries.LOADS, period)
    if loads.empty:
        st.info("Aucun chargement enregistré sur cette période.")
        return
    read, valid = loads["rows_read"].sum(), loads["rows_valid"].sum()
    last_load = pd.Timestamp(loads["finished_at"].max())
    last_load = (last_load.tz_convert("UTC") if last_load.tzinfo
                 else last_load.tz_localize("UTC"))
    tiles = [
        ("Lignes lues", format_compact(read)),
        ("Lignes valides", format_number(valid / read * 100, 2) + " %"),
        ("Lignes rejetées", format_compact(loads["rows_rejected"].sum())),
        ("Dernier chargement (UTC)", last_load.strftime("%d/%m/%Y %H:%M")),
    ]
    for column, (label, value) in zip(st.columns(len(tiles)), tiles):
        column.metric(label, value)

    loads["rejected_share"] = loads["rows_rejected"] / loads["rows_read"]
    st.subheader("Part des lignes rejetées par mois")
    show_chart(
        charts.monthly_columns(loads, "rejected_share", "Lignes rejetées",
                               ".2%").encode(
            y=charts.alt.Y("rejected_share:Q", title="Lignes rejetées",
                           axis=charts.alt.Axis(format=".0%"))),
        loads.assign(Mois=loads["month_id"].map(month_label))[
            ["Mois", "rows_read", "rows_valid", "rows_rejected",
             "rows_loaded", "finished_at"]].rename(columns={
                 "rows_read": "Lues", "rows_valid": "Valides",
                 "rows_rejected": "Rejetées",
                 "rows_loaded": "Chargées dans fact_trip",
                 "finished_at": "Chargé le"}),
        "Chargées = valides pour chaque mois : le contrôle de l'Ex 2 "
        "l'exige avant d'enregistrer le chargement.")

    rejections = fetch(conn, queries.REJECTIONS, period)
    rejections["rule"] = rejections["rule_code"].map(
        lambda code: queries.RULE_LABELS.get(code, code))
    st.subheader("Rejets par règle de validation")
    show_chart(
        charts.rejection_heatmap(rejections),
        rejections.pivot_table(index="rule", columns="month_id",
                               values="rows_rejected", fill_value=0,
                               aggfunc="sum")
        .rename(columns=month_label).reset_index()
        .rename(columns={"rule": "Règle"}),
        "Une ligne peut enfreindre plusieurs règles : elle est alors "
        "comptée dans chacune.")


def main():
    """Construit la page."""
    st.set_page_config(page_title="Taxis jaunes de New York",
                       layout="wide")
    st.title("Taxis jaunes de New York")
    st.caption("Courses validées par le job Spark de l'Ex 2, lues dans le "
               "Data Warehouse PostgreSQL de l'Ex 3. Source : NYC Taxi & "
               "Limousine Commission, Trip Record Data.")
    conn = st.connection(
        "nyc_dw", type="sql",
        url=database_url().render_as_string(hide_password=False))
    try:
        months = fetch(conn, queries.AVAILABLE_MONTHS)["month_id"].tolist()
    except SQLAlchemyError as error:
        st.error("Data Warehouse injoignable : lancer `docker compose up "
                 "-d` à la racine du dépôt, puis l'Ex 2.")
        st.caption(str(getattr(error, "orig", error)))
        st.stop()
    if not months:
        st.warning("Le Data Warehouse ne contient encore aucune course : "
                   "lancer l'Ex 2 (`sbt run` dans exo2_data_ingestion).")
        st.stop()

    period = choose_period(months)
    show_kpis(conn, period)
    tabs = st.tabs(["Évolution", "Heures et jours", "Zones", "Paiements",
                    "Qualité des données"])
    sections = [show_trend, show_time_profile, show_zones, show_payments,
                show_quality]
    for tab, section in zip(tabs, sections):
        with tab:
            section(conn, period)


if __name__ == "__main__":
    main()
