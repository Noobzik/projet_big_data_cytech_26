"""Read-only access to the PostgreSQL warehouse: every aggregation runs in SQL."""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, Engine

#Realistic trips, used for distance, duration and speed averages (a few absurd trips would
#dominate them). Every trip still counts everywhere else.
MIN_SECONDS = 60
MAX_SECONDS = 4 * 3600
MAX_MILES = 100
MAX_MPH = 80

DISTANCE_BIN_MILES = 0.5
DISTANCE_LAST_BIN = 60      #30 mi and more
DURATION_BIN_MINUTES = 2
DURATION_LAST_BIN = 45      #90 min and more
PASSENGERS_LAST_BIN = 6     #6 and more
PASSENGERS_NOT_RECORDED = -1


def database_url() -> URL:
    """Connection URL from the same variables as exo 2 (defaults match docker-compose)."""
    load_dotenv()
    return URL.create(
        "postgresql+psycopg",
        username=os.getenv("POSTGRES_USER", "postgres"),
        password=os.getenv("POSTGRES_PASSWORD", "postgres"),
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        database=os.getenv("POSTGRES_DB", "nyc_dwh"),
    )


def make_engine() -> Engine:
    return create_engine(database_url(), pool_pre_ping=True, pool_size=5)


@dataclass(frozen=True)
class Filters:
    """Selected period (both days included) and dimension filters; None means no filter."""

    start: date
    end: date
    pu_zones: tuple[int, ...] | None = None
    payment_types: tuple[int, ...] | None = None
    vendors: tuple[int, ...] | None = None

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    def previous(self) -> Filters:
        """Same filters on the period of the same length just before."""
        return replace(self,
                       start=self.start - timedelta(days=self.days),
                       end=self.start - timedelta(days=1))

    def where(self) -> tuple[str, dict]:
        """SQL condition on fact_trip f, with every user value as a bound parameter."""
        clauses = ["f.pickup_datetime >= :start", "f.pickup_datetime < :end"]
        params: dict = {
            "start": datetime.combine(self.start, time()),
            "end": datetime.combine(self.end + timedelta(days=1), time()),
        }
        for column, values in (("pu_zone_id", self.pu_zones),
                               ("payment_type_id", self.payment_types),
                               ("vendor_id", self.vendors)):
            if values is not None:
                clauses.append(f"f.{column} = ANY(:{column})")
                params[column] = list(values)
        return " AND ".join(clauses), params


#Dimensions

DIMENSIONS_SQL = {
    "zones": """
        SELECT z.zone_id, z.zone_name, b.borough_name AS borough,
               s.service_zone_name AS service_zone
        FROM dim_zone z
        JOIN dim_borough b USING (borough_id)
        JOIN dim_service_zone s USING (service_zone_id)
        ORDER BY z.zone_id""",
    "vendors": "SELECT vendor_id, vendor_name FROM dim_vendor ORDER BY vendor_id",
    "payment_types": """SELECT payment_type_id, payment_type_name
                        FROM dim_payment_type ORDER BY payment_type_id""",
    "rate_codes": """SELECT rate_code_id, rate_code_name
                     FROM dim_rate_code ORDER BY rate_code_id""",
}

BOUNDS_SQL = """
    SELECT MIN(pickup_datetime)::date AS first_day,
           MAX(pickup_datetime)::date AS last_day,
           COUNT(*) AS trips
    FROM fact_trip"""


def load_dimensions(engine: Engine) -> dict[str, pd.DataFrame]:
    with engine.connect() as connection:
        return {name: pd.read_sql(text(sql), connection)
                for name, sql in DIMENSIONS_SQL.items()}


def load_bounds(engine: Engine) -> tuple[date | None, date | None, int]:
    """First and last pickup day in fact_trip, and its number of trips."""
    with engine.connect() as connection:
        first_day, last_day, trips = connection.execute(text(BOUNDS_SQL)).one()
    return first_day, last_day, int(trips)


#Facts: four aggregations, one table scan each

_SECONDS = "EXTRACT(EPOCH FROM f.dropoff_datetime - f.pickup_datetime)"
REALISTIC = (f"{_SECONDS} BETWEEN {MIN_SECONDS} AND {MAX_SECONDS} "
             f"AND f.trip_distance <= {MAX_MILES} "
             f"AND f.trip_distance * 3600 <= {MAX_MPH} * {_SECONDS}")

#Day x hour: KPIs, daily trend, weekday x hour heatmap, hourly speed and tips.
BY_HOUR_SQL = f"""
    SELECT f.pickup_datetime::date                                     AS day,
           EXTRACT(HOUR FROM f.pickup_datetime)::int                   AS hour,
           COUNT(*)                                                    AS trips,
           SUM(f.total_amount)::float8                                 AS revenue,
           COUNT(*) FILTER (WHERE {REALISTIC})                         AS realistic_trips,
           COALESCE(SUM({_SECONDS}) FILTER (WHERE {REALISTIC}), 0)::float8
                                                                       AS realistic_seconds,
           COALESCE(SUM(f.trip_distance) FILTER (WHERE {REALISTIC}), 0)::float8
                                                                       AS realistic_distance,
           COUNT(*) FILTER (WHERE f.payment_type_id = 1)               AS card_trips,
           COALESCE(SUM(f.tip_amount)  FILTER (WHERE f.payment_type_id = 1), 0)::float8
                                                                       AS card_tips,
           COALESCE(SUM(f.fare_amount) FILTER (WHERE f.payment_type_id = 1), 0)::float8
                                                                       AS card_fares
    FROM fact_trip f
    WHERE {{where}}
    GROUP BY 1, 2"""

#Pickup zone x dropoff zone: boroughs, flows, top zones, airports, routes.
BY_ZONE_SQL = f"""
    SELECT f.pu_zone_id, f.do_zone_id,
           COUNT(*)                                                    AS trips,
           SUM(f.total_amount)::float8                                 AS revenue,
           SUM(f.fare_amount)::float8                                  AS fares,
           COUNT(*) FILTER (WHERE {REALISTIC})                         AS realistic_trips,
           COALESCE(SUM(f.trip_distance) FILTER (WHERE {REALISTIC}), 0)::float8
                                                                       AS realistic_distance
    FROM fact_trip f
    WHERE {{where}}
    GROUP BY 1, 2"""

#Payment type x rate code x vendor: payment mix, fare breakdown, rate codes, vendors.
BY_MIX_SQL = f"""
    SELECT f.payment_type_id,
           COALESCE(f.rate_code_id, 99)                          AS rate_code_id,
           f.vendor_id,
           COUNT(*)                                              AS trips,
           COUNT(*) FILTER (WHERE {REALISTIC})                   AS realistic_trips,
           COALESCE(SUM(f.trip_distance) FILTER (WHERE {REALISTIC}), 0)::float8
                                                                 AS realistic_distance,
           SUM(f.fare_amount)::float8                            AS fare,
           COALESCE(SUM(f.extra), 0)::float8                     AS extra,
           COALESCE(SUM(f.mta_tax), 0)::float8                   AS mta_tax,
           COALESCE(SUM(f.tip_amount), 0)::float8                AS tip,
           COALESCE(SUM(f.tolls_amount), 0)::float8              AS tolls,
           COALESCE(SUM(f.improvement_surcharge), 0)::float8     AS improvement,
           COALESCE(SUM(f.congestion_surcharge), 0)::float8      AS congestion,
           COALESCE(SUM(f.airport_fee), 0)::float8               AS airport,
           COALESCE(SUM(f.cbd_congestion_fee), 0)::float8        AS cbd,
           SUM(f.total_amount)::float8                           AS total
    FROM fact_trip f
    WHERE {{where}}
    GROUP BY 1, 2, 3"""

#Three histograms in one scan (GROUPING SETS).
DISTRIBUTIONS_SQL = f"""
    SELECT CASE WHEN GROUPING(b.distance_bin) = 0 THEN 'distance'
                WHEN GROUPING(b.duration_bin) = 0 THEN 'duration'
                ELSE 'passengers' END                            AS measure,
           COALESCE(b.distance_bin, b.duration_bin, b.passengers) AS bin,
           COUNT(*)                                              AS trips
    FROM fact_trip f
    CROSS JOIN LATERAL (
        SELECT LEAST(FLOOR(f.trip_distance / {DISTANCE_BIN_MILES}),
                     {DISTANCE_LAST_BIN})::int                   AS distance_bin,
               LEAST(FLOOR({_SECONDS} / ({DURATION_BIN_MINUTES} * 60)),
                     {DURATION_LAST_BIN})::int                   AS duration_bin,
               -- CASE, not COALESCE(LEAST(...)): LEAST ignores NULLs in PostgreSQL
               CASE WHEN f.passenger_count IS NULL THEN {PASSENGERS_NOT_RECORDED}
                    ELSE LEAST(f.passenger_count, {PASSENGERS_LAST_BIN})
               END                                               AS passengers
    ) b
    WHERE {{where}}
    GROUP BY GROUPING SETS ((b.distance_bin), (b.duration_bin), (b.passengers))"""


def _query(engine: Engine, sql: str, filters: Filters) -> pd.DataFrame:
    where, params = filters.where()
    with engine.connect() as connection:
        return pd.read_sql(text(sql.format(where=where)), connection, params=params)


def load_facts(engine: Engine, filters: Filters) -> dict[str, pd.DataFrame]:
    """Run the four aggregations in parallel (by_hour also covers the previous period)."""
    with_previous = replace(filters, start=filters.previous().start)
    jobs = {
        "by_hour": (BY_HOUR_SQL, with_previous),
        "by_zone": (BY_ZONE_SQL, filters),
        "by_mix": (BY_MIX_SQL, filters),
        "distributions": (DISTRIBUTIONS_SQL, filters),
    }
    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        futures = {name: pool.submit(_query, engine, sql, slice_)
                   for name, (sql, slice_) in jobs.items()}
        return {name: future.result() for name, future in futures.items()}
