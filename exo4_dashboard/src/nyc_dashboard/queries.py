"""SQL queries of the dashboard.

Most views read ``agg_trip_daily`` (one row per day x pickup zone x payment type x rate code x
vendor, built by exercise 3): it only holds additive measures, so every view sums them and
computes its averages afterwards (``metrics.py``). The hour of the trip and the dropoff zone
are not in that table: the hourly and route views read ``fact_trip``, for one month at a time,
which the BRIN index on ``pickup_date_id`` keeps to a few seconds.

Every query takes the same filters (``Filters``) and only reads the warehouse.
"""

import datetime as dt
from dataclasses import dataclass

# Card payments: the only ones whose tip is recorded (cash tips are always 0 in the data)
CARD_PAYMENT_ID = 1


@dataclass(frozen=True)
class Filters:
    """Slice of the data chosen in the filter row of the dashboard.

    An empty tuple means "no filter" on that dimension. The class is frozen, hence hashable,
    so that Streamlit can use it as a cache key.

    Attributes
    ----------
    start : datetime.date
        First pickup day (included).
    end : datetime.date
        Last pickup day (included).
    borough_ids : tuple of int
        Boroughs of the pickup zone.
    payment_type_ids : tuple of int
        Payment types.
    vendor_ids : tuple of int
        Vendors (TPEP providers).
    """

    start: dt.date
    end: dt.date
    borough_ids: tuple = ()
    payment_type_ids: tuple = ()
    vendor_ids: tuple = ()

    def __post_init__(self):
        """Refuse an empty period."""
        if self.start > self.end:
            raise ValueError(f"start ({self.start}) is after end ({self.end})")


def date_id(day):
    """Convert a date to the key of ``dim_date``.

    Parameters
    ----------
    day : datetime.date
        Day to convert.

    Returns
    -------
    int
        Key of the form YYYYMMDD.
    """
    return day.year * 10000 + day.month * 100 + day.day


def month_bounds(year, month):
    """First and last day of a month.

    Parameters
    ----------
    year : int
        Year.
    month : int
        Month, 1 to 12.

    Returns
    -------
    tuple of datetime.date
        First day and last day of the month.
    """
    if not 1 <= month <= 12:
        raise ValueError(f"invalid month: {month}")
    first = dt.date(year, month, 1)
    following = dt.date(year + month // 12, month % 12 + 1, 1)
    return first, following - dt.timedelta(days=1)


def where_clause(filters, fact_alias, location_alias="l", start=None, end=None):
    """Build the WHERE clause of a filtered query and its parameters.

    Parameters
    ----------
    filters : Filters
        Filters chosen in the dashboard.
    fact_alias : str
        Alias of the fact table (``agg_trip_daily`` or ``fact_trip``) in the query.
    location_alias : str, optional
        Alias of ``dim_location`` joined on the pickup zone, for the borough filter.
    start, end : datetime.date, optional
        Period to use instead of the one of ``filters`` (the month of the detailed views).

    Returns
    -------
    tuple of (str, dict)
        Clause starting with ``WHERE`` and the values of its placeholders.
    """
    start = start or filters.start
    end = end or filters.end
    clauses = [f"{fact_alias}.pickup_date_id BETWEEN :start_id AND :end_id"]
    params = {"start_id": date_id(start), "end_id": date_id(end)}
    if filters.borough_ids:
        clauses.append(f"{location_alias}.borough_id = ANY(:borough_ids)")
        params["borough_ids"] = list(filters.borough_ids)
    if filters.payment_type_ids:
        clauses.append(f"{fact_alias}.payment_type_id = ANY(:payment_type_ids)")
        params["payment_type_ids"] = list(filters.payment_type_ids)
    if filters.vendor_ids:
        clauses.append(f"{fact_alias}.vendor_id = ANY(:vendor_ids)")
        params["vendor_ids"] = list(filters.vendor_ids)
    return "WHERE " + "\n  AND ".join(clauses), params


# ---------------------------------------------------------------------------
# Reference data (no filter)
# ---------------------------------------------------------------------------

PERIOD = """
SELECT MIN(d.full_date) AS first_day, MAX(d.full_date) AS last_day
FROM agg_trip_daily a
JOIN dim_date d ON d.date_id = a.pickup_date_id
"""

BOROUGHS = "SELECT borough_id, borough_name FROM dim_borough ORDER BY borough_name"
PAYMENT_TYPES = ("SELECT payment_type_id, description FROM dim_payment_type "
                 "ORDER BY payment_type_id")
VENDORS = "SELECT vendor_id, vendor_name FROM dim_vendor ORDER BY vendor_id"

# Months whose last load succeeded: the ones the detailed (fact_trip) views can show
LOADED_MONTHS = """
SELECT year, month
FROM (
    SELECT DISTINCT ON (year, month) year, month, status
    FROM etl_load
    ORDER BY year, month, load_id DESC
) AS last_load
WHERE status = 'success'
ORDER BY year, month
"""

LOADS = """
SELECT load_id, year, month, status, rows_read, rows_loaded, rows_rejected,
       started_at, finished_at,
       EXTRACT(EPOCH FROM finished_at - started_at) AS duration_seconds
FROM etl_load
ORDER BY load_id
"""

# ---------------------------------------------------------------------------
# Views on agg_trip_daily
# ---------------------------------------------------------------------------

_AGG_FROM = """
FROM agg_trip_daily a
JOIN dim_location l ON l.location_id = a.pickup_location_id
"""

_AGG_MEASURES = """
       SUM(a.trip_count)            AS trip_count,
       SUM(a.reversal_count)        AS reversal_count,
       SUM(a.trip_distance_sum)     AS trip_distance_sum,
       SUM(a.duration_minutes_sum)  AS duration_minutes_sum,
       SUM(a.fare_amount_sum)       AS fare_amount_sum,
       SUM(a.tip_amount_sum)        AS tip_amount_sum,
       SUM(a.tolls_amount_sum)      AS tolls_amount_sum,
       SUM(a.total_amount_sum)      AS total_amount_sum"""


def daily_query(filters):
    """Measures per pickup day.

    Parameters
    ----------
    filters : Filters
        Filters chosen in the dashboard.

    Returns
    -------
    tuple of (str, dict)
        Query and parameters.
    """
    where, params = where_clause(filters, "a")
    sql = f"""
SELECT d.full_date, d.day_of_week, d.day_name, d.is_weekend,{_AGG_MEASURES}
{_AGG_FROM}JOIN dim_date d ON d.date_id = a.pickup_date_id
{where}
GROUP BY d.full_date, d.day_of_week, d.day_name, d.is_weekend
ORDER BY d.full_date
"""
    return sql, params


def zone_query(filters):
    """Measures per pickup zone, with the zone's borough and service zone.

    Parameters
    ----------
    filters : Filters
        Filters chosen in the dashboard.

    Returns
    -------
    tuple of (str, dict)
        Query and parameters.
    """
    where, params = where_clause(filters, "a")
    sql = f"""
SELECT l.location_id, l.zone_name, l.service_zone, b.borough_name,{_AGG_MEASURES}
{_AGG_FROM}JOIN dim_borough b ON b.borough_id = l.borough_id
{where}
GROUP BY l.location_id, l.zone_name, l.service_zone, b.borough_name
"""
    return sql, params


def breakdown_query(filters):
    """Measures per borough x payment type x rate code x vendor.

    A few hundred rows at most: the payment, tip, rate code and vendor views are all
    re-aggregated from it.

    Parameters
    ----------
    filters : Filters
        Filters chosen in the dashboard.

    Returns
    -------
    tuple of (str, dict)
        Query and parameters.
    """
    where, params = where_clause(filters, "a")
    sql = f"""
SELECT b.borough_name,
       a.payment_type_id, p.description AS payment_type,
       a.rate_code_id, r.description AS rate_code,
       a.vendor_id, v.vendor_name,{_AGG_MEASURES}
{_AGG_FROM}JOIN dim_borough b ON b.borough_id = l.borough_id
JOIN dim_payment_type p ON p.payment_type_id = a.payment_type_id
JOIN dim_rate_code r ON r.rate_code_id = a.rate_code_id
JOIN dim_vendor v ON v.vendor_id = a.vendor_id
{where}
GROUP BY b.borough_name, a.payment_type_id, p.description, a.rate_code_id, r.description,
         a.vendor_id, v.vendor_name
"""
    return sql, params


# ---------------------------------------------------------------------------
# Detailed views on fact_trip, one month at a time
# ---------------------------------------------------------------------------

# Trips usable for a speed: not a reversal, a distance, and between 1 minute and 3 hours
_SPEED_TRIP = """f.total_amount >= 0 AND f.trip_distance > 0
              AND f.dropoff_datetime - f.pickup_datetime
                  BETWEEN INTERVAL '1 minute' AND INTERVAL '3 hours'"""


def hourly_query(filters, year, month):
    """Measures per day of the week x hour of pickup, for one month.

    Parameters
    ----------
    filters : Filters
        Filters chosen in the dashboard (its period is replaced by the month).
    year : int
        Year of the month.
    month : int
        Month, 1 to 12.

    Returns
    -------
    tuple of (str, dict)
        Query and parameters.
    """
    first, last = month_bounds(year, month)
    where, params = where_clause(filters, "f", start=first, end=last)
    params["card"] = CARD_PAYMENT_ID
    sql = f"""
SELECT EXTRACT(ISODOW FROM f.pickup_datetime)::int AS day_of_week,
       EXTRACT(HOUR FROM f.pickup_datetime)::int   AS hour,
       COUNT(*) FILTER (WHERE f.total_amount >= 0) AS trip_count,
       COALESCE(SUM(f.trip_distance) FILTER (WHERE {_SPEED_TRIP}), 0) AS speed_distance_sum,
       COALESCE(SUM(EXTRACT(EPOCH FROM f.dropoff_datetime - f.pickup_datetime) / 3600)
                FILTER (WHERE {_SPEED_TRIP}), 0) AS speed_hours_sum,
       COALESCE(SUM(f.tip_amount)
                FILTER (WHERE f.payment_type_id = :card AND f.total_amount >= 0), 0)
           AS card_tip_sum,
       COALESCE(SUM(f.fare_amount)
                FILTER (WHERE f.payment_type_id = :card AND f.total_amount >= 0), 0)
           AS card_fare_sum
FROM fact_trip f
JOIN dim_location l ON l.location_id = f.pickup_location_id
{where}
GROUP BY 1, 2
ORDER BY 1, 2
"""
    return sql, params


def route_query(filters, year, month, limit=15):
    """Most frequent pickup -> dropoff zone pairs of one month.

    Reversal rows are left out, so that a refunded trip is counted once.

    Parameters
    ----------
    filters : Filters
        Filters chosen in the dashboard (its period is replaced by the month).
    year : int
        Year of the month.
    month : int
        Month, 1 to 12.
    limit : int, optional
        Number of pairs returned.

    Returns
    -------
    tuple of (str, dict)
        Query and parameters.
    """
    first, last = month_bounds(year, month)
    where, params = where_clause(filters, "f", start=first, end=last)
    params["limit"] = int(limit)
    sql = f"""
SELECT l.zone_name  AS pickup_zone,  pb.borough_name AS pickup_borough,
       dz.zone_name AS dropoff_zone, db.borough_name AS dropoff_borough,
       COUNT(*)                       AS trip_count,
       AVG(f.total_amount)            AS avg_total_amount,
       AVG(f.trip_distance)           AS avg_distance,
       AVG(EXTRACT(EPOCH FROM f.dropoff_datetime - f.pickup_datetime) / 60) AS avg_minutes
FROM fact_trip f
JOIN dim_location l  ON l.location_id = f.pickup_location_id
JOIN dim_borough pb  ON pb.borough_id = l.borough_id
JOIN dim_location dz ON dz.location_id = f.dropoff_location_id
JOIN dim_borough db  ON db.borough_id = dz.borough_id
{where}
  AND f.total_amount >= 0
GROUP BY l.zone_name, pb.borough_name, dz.zone_name, db.borough_name
ORDER BY trip_count DESC
LIMIT :limit
"""
    return sql, params
