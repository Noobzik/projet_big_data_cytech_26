"""Requêtes SQL sur le modèle en flocon du Data Warehouse (PostgreSQL)."""

import os

import pandas as pd
from sqlalchemy import create_engine, text

DEFAULT_URL = "postgresql+psycopg://dwh:dwh@localhost:5433/nyc_dwh"


def get_engine(url=None):
    """Crée la connexion au Data Warehouse.

    Parameters
    ----------
    url : str, optional
        URL SQLAlchemy ; par défaut la variable ``DWH_URL`` ou ``DEFAULT_URL``.

    Returns
    -------
    sqlalchemy.engine.Engine
        Moteur de connexion.
    """
    return create_engine(url or os.getenv("DWH_URL", DEFAULT_URL))


def _filters(borough, day_type=None):
    """Construit la clause WHERE commune à toutes les requêtes.

    Parameters
    ----------
    borough : str or None
        Arrondissement de départ, ou None pour tous.
    day_type : str, optional
        ``"semaine"``, ``"week-end"`` ou None pour tous les jours.

    Returns
    -------
    str
        Fragment SQL (paramètres ``:d_from``, ``:d_to``, ``:borough`` et
        ``:weekend``).
    """
    clause = "f.pickup_date_id BETWEEN :d_from AND :d_to"
    if borough:
        clause += " AND b.borough_name = :borough"
    if day_type in ("semaine", "week-end"):
        clause += (
            " AND f.pickup_date_id IN "
            "(SELECT date_id FROM dim_date WHERE is_weekend = :weekend)"
        )
    return clause


BASE_FROM = """
FROM fact_trip f
JOIN dim_location l ON l.location_id = f.pu_location_id
JOIN dim_borough b ON b.borough_id = l.borough_id
"""


def months(engine):
    """Liste les mois présents dans la table de faits.

    Parameters
    ----------
    engine : sqlalchemy.engine.Engine
        Connexion au Data Warehouse.

    Returns
    -------
    pandas.DataFrame
        Colonnes ``year``, ``month``, ``d_from`` et ``d_to`` (clés AAAAMMJJ).
    """
    sql = """
        SELECT d.year, d.month,
               MIN(d.date_id) AS d_from, MAX(d.date_id) AS d_to
        FROM dim_date d
        WHERE d.date_id IN (SELECT DISTINCT pickup_date_id FROM fact_trip)
        GROUP BY d.year, d.month ORDER BY d.year, d.month
    """
    return pd.read_sql(text(sql), engine)


def boroughs(engine):
    """Liste les arrondissements de la dimension géographique.

    Parameters
    ----------
    engine : sqlalchemy.engine.Engine
        Connexion au Data Warehouse.

    Returns
    -------
    list of str
        Noms des arrondissements (hors valeurs inconnues).
    """
    sql = """SELECT borough_name FROM dim_borough
             WHERE borough_name NOT IN ('Unknown', 'N/A')
             ORDER BY borough_name"""
    return pd.read_sql(text(sql), engine)["borough_name"].tolist()


QUERIES = {
    "kpis": """
        SELECT COUNT(*) AS trips,
               SUM(f.total_amount) AS revenue,
               AVG(f.total_amount) AS avg_amount,
               AVG(f.trip_distance) AS avg_distance,
               AVG(f.trip_duration_min) AS avg_duration,
               SUM(f.tip_amount) FILTER (WHERE f.payment_type_id = 1)
                 / NULLIF(SUM(f.fare_amount)
                          FILTER (WHERE f.payment_type_id = 1), 0)
                 AS tip_rate
        {from_} WHERE {where}""",
    "daily": """
        SELECT d.full_date AS day, COUNT(*) AS trips,
               AVG(f.total_amount) AS avg_amount
        {from_} JOIN dim_date d ON d.date_id = f.pickup_date_id
        WHERE {where} GROUP BY d.full_date ORDER BY d.full_date""",
    "hour_dow": """
        SELECT d.day_of_week AS dow, f.pickup_hour_id AS hour,
               COUNT(*) AS trips
        {from_} JOIN dim_date d ON d.date_id = f.pickup_date_id
        WHERE {where} GROUP BY 1, 2""",
    "top_zones": """
        SELECT l.zone_name AS zone, b.borough_name AS borough,
               COUNT(*) AS trips, AVG(f.total_amount) AS avg_amount
        {from_} WHERE {where}
        GROUP BY l.zone_name, b.borough_name
        ORDER BY trips DESC LIMIT 10""",
    "by_borough": """
        SELECT b.borough_name AS borough, COUNT(*) AS trips,
               AVG(f.total_amount) AS avg_amount,
               AVG(f.trip_distance) AS avg_distance
        {from_} WHERE {where} AND b.borough_name NOT IN ('Unknown', 'N/A')
        GROUP BY b.borough_name ORDER BY avg_amount DESC""",
    "payment": """
        SELECT p.payment_type_name AS payment, COUNT(*) AS trips
        {from_} JOIN dim_payment_type p
             ON p.payment_type_id = f.payment_type_id
        WHERE {where} GROUP BY p.payment_type_name ORDER BY trips DESC""",
    "zones_map": """
        SELECT l.location_id, l.zone_name AS zone, b.borough_name AS borough,
               COUNT(*) AS trips, AVG(f.total_amount) AS avg_amount
        {from_} WHERE {where}
        GROUP BY l.location_id, l.zone_name, b.borough_name""",
    "top_routes": """
        SELECT l.zone_name AS pickup, l2.zone_name AS dropoff,
               COUNT(*) AS trips, AVG(f.total_amount) AS avg_amount,
               AVG(f.trip_distance) AS avg_distance
        {from_} JOIN dim_location l2 ON l2.location_id = f.do_location_id
        WHERE {where} AND f.pu_location_id <> f.do_location_id
        GROUP BY l.zone_name, l2.zone_name
        ORDER BY trips DESC LIMIT 10""",
    "by_hour": """
        SELECT f.pickup_hour_id AS hour, COUNT(*) AS trips,
               AVG(f.total_amount) AS avg_amount,
               AVG(f.trip_distance / NULLIF(f.trip_duration_min, 0) * 60)
                 FILTER (WHERE f.trip_duration_min >= 1) AS avg_speed_mph
        {from_} WHERE {where} GROUP BY 1 ORDER BY 1""",
    "fare_stats": """
        SELECT PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY f.total_amount)
                 AS median_amount,
               PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY f.total_amount)
                 AS p90_amount,
               AVG(f.total_amount / NULLIF(f.trip_distance, 0))
                 FILTER (WHERE f.trip_distance >= 0.5) AS per_mile,
               AVG(f.trip_distance / NULLIF(f.trip_duration_min, 0) * 60)
                 FILTER (WHERE f.trip_duration_min >= 1) AS avg_speed_mph
        {from_} WHERE {where}""",
    "fare_hist": """
        SELECT LEAST(FLOOR(f.total_amount / 5) * 5, 150) AS bucket,
               COUNT(*) AS trips
        {from_} WHERE {where} GROUP BY 1 ORDER BY 1""",
    "speed_heat": """
        SELECT d.day_of_week AS dow, f.pickup_hour_id AS hour,
               AVG(f.trip_distance / NULLIF(f.trip_duration_min, 0) * 60)
                 FILTER (WHERE f.trip_duration_min >= 1) AS avg_speed_mph
        {from_} JOIN dim_date d ON d.date_id = f.pickup_date_id
        WHERE {where} GROUP BY 1, 2""",
    "by_period": """
        SELECT t.day_period AS period, MIN(t.hour_id) AS first_hour,
               COUNT(*) AS trips, AVG(f.total_amount) AS avg_amount,
               AVG(f.trip_distance / NULLIF(f.trip_duration_min, 0) * 60)
                 FILTER (WHERE f.trip_duration_min >= 1) AS avg_speed_mph
        {from_} JOIN dim_time t ON t.hour_id = f.pickup_hour_id
        WHERE {where} GROUP BY t.day_period ORDER BY first_hour""",
}


def run(engine, name, d_from, d_to, borough=None, day_type=None):
    """Exécute une requête analytique avec les filtres du tableau de bord.

    Parameters
    ----------
    engine : sqlalchemy.engine.Engine
        Connexion au Data Warehouse.
    name : str
        Clé de ``QUERIES``.
    d_from, d_to : int
        Bornes de la période (clés AAAAMMJJ incluses).
    borough : str, optional
        Arrondissement de départ.
    day_type : str, optional
        ``"semaine"``, ``"week-end"`` ou None.

    Returns
    -------
    pandas.DataFrame
        Résultat de la requête.
    """
    sql = QUERIES[name].format(
        from_=BASE_FROM, where=_filters(borough, day_type)
    )
    params = {
        "d_from": d_from,
        "d_to": d_to,
        "borough": borough,
        "weekend": day_type == "week-end",
    }
    return pd.read_sql(text(sql), engine, params=params)


QUALITY_SQL = {
    "by_file": """
        SELECT source_file, COUNT(*) AS dwh_rows,
               COUNT(*) FILTER (WHERE rate_code_id = 99) AS rate_unknown,
               COUNT(*) FILTER (WHERE passenger_count IS NULL)
                 AS passengers_null,
               MIN(pickup_datetime) AS first_trip,
               MAX(pickup_datetime) AS last_trip
        FROM fact_trip GROUP BY source_file ORDER BY source_file""",
    "tables": """
        SELECT 'dim_vendor' AS table_name, COUNT(*) AS n_rows
          FROM dim_vendor
        UNION ALL SELECT 'dim_rate_code', COUNT(*) FROM dim_rate_code
        UNION ALL SELECT 'dim_payment_type', COUNT(*) FROM dim_payment_type
        UNION ALL SELECT 'dim_date', COUNT(*) FROM dim_date
        UNION ALL SELECT 'dim_time', COUNT(*) FROM dim_time
        UNION ALL SELECT 'dim_location', COUNT(*) FROM dim_location
        UNION ALL SELECT 'dim_borough', COUNT(*) FROM dim_borough
        UNION ALL SELECT 'dim_service_zone', COUNT(*) FROM dim_service_zone
        UNION ALL SELECT 'fact_trip', COUNT(*) FROM fact_trip""",
    "constraints": """
        SELECT c.conname AS name,
               CASE c.contype WHEN 'p' THEN 'Clé primaire'
                              WHEN 'f' THEN 'Clé étrangère'
                              WHEN 'c' THEN 'Contrôle (CHECK)'
                              WHEN 'u' THEN 'Unicité' END AS kind,
               pg_get_constraintdef(c.oid) AS definition
        FROM pg_constraint c
        WHERE c.conrelid = 'fact_trip'::regclass
        ORDER BY c.contype, c.conname""",
    "size": """
        SELECT pg_total_relation_size('fact_trip') AS fact_bytes,
               pg_database_size(current_database()) AS db_bytes""",
}


def quality(engine, name):
    """Exécute une requête de contrôle sur le Data Warehouse.

    Parameters
    ----------
    engine : sqlalchemy.engine.Engine
        Connexion au Data Warehouse.
    name : str
        Clé de ``QUALITY_SQL``.

    Returns
    -------
    pandas.DataFrame
        Résultat de la requête.
    """
    return pd.read_sql(text(QUALITY_SQL[name]), engine)
