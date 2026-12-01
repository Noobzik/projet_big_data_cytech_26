-- Reproducible OLAP benchmark for task 3.7.
--
-- Run this script only after the warehouse contains trip facts. It creates
-- temporary benchmark tables in the current PostgreSQL session, so it does
-- not modify the production schema or persist benchmark data.
--
-- Example:
--   psql "$DATABASE_URL" -f exo3_sql_olap/benchmarks.sql

\timing on

SET search_path = public, ops;
SET statement_timeout = '10min';

-- The three benchmark shapes use the same business result:
-- monthly trip count and revenue by borough.
DROP TABLE IF EXISTS pg_temp.benchmark_dim_location_flat;
DROP TABLE IF EXISTS pg_temp.benchmark_fact_flat;

CREATE TEMP TABLE benchmark_dim_location_flat AS
SELECT
    l.location_key,
    l.zone_name,
    b.borough_name,
    s.service_zone_name
FROM dim_location AS l
JOIN dim_borough AS b ON b.borough_key = l.borough_key
JOIN dim_service_zone AS s ON s.service_zone_key = l.service_zone_key;

CREATE INDEX benchmark_dim_location_flat_key_idx
    ON benchmark_dim_location_flat (location_key);

CREATE TEMP TABLE benchmark_fact_flat AS
SELECT
    f.trip_key,
    f.pickup_date,
    d.year_num,
    d.month_num,
    pickup.borough_name AS pickup_borough,
    pickup.zone_name AS pickup_zone_name,
    dropoff.borough_name AS dropoff_borough,
    f.total_amount,
    f.trip_distance
FROM fact_trip AS f
JOIN dim_date AS d ON d.date_key = f.pickup_date
JOIN benchmark_dim_location_flat AS pickup
    ON pickup.location_key = f.pickup_location_key
JOIN benchmark_dim_location_flat AS dropoff
    ON dropoff.location_key = f.dropoff_location_key;

CREATE INDEX benchmark_fact_flat_date_idx
    ON benchmark_fact_flat (pickup_date);

ANALYZE benchmark_dim_location_flat;
ANALYZE benchmark_fact_flat;

-- 1. Snowflake model: both location paths traverse borough and service-zone
-- dimensions. This is the production model represented by creation.sql.
EXPLAIN (ANALYZE, BUFFERS, SUMMARY)
SELECT
    d.year_num,
    d.month_num,
    pickup_borough.borough_name AS pickup_borough,
    COUNT(*) AS trip_count,
    SUM(f.total_amount) AS revenue
FROM fact_trip AS f
JOIN dim_date AS d ON d.date_key = f.pickup_date
JOIN dim_location AS pickup_location
    ON pickup_location.location_key = f.pickup_location_key
JOIN dim_borough AS pickup_borough
    ON pickup_borough.borough_key = pickup_location.borough_key
GROUP BY d.year_num, d.month_num, pickup_borough.borough_name
ORDER BY d.year_num, d.month_num, pickup_borough.borough_name;

-- 2. Star-style model: location attributes are flattened into one dimension,
-- while the fact table remains normalized. The temporary dimension has the
-- same rows as the production location/borough/service-zone join.
EXPLAIN (ANALYZE, BUFFERS, SUMMARY)
SELECT
    d.year_num,
    d.month_num,
    pickup.borough_name AS pickup_borough,
    COUNT(*) AS trip_count,
    SUM(f.total_amount) AS revenue
FROM fact_trip AS f
JOIN dim_date AS d ON d.date_key = f.pickup_date
JOIN benchmark_dim_location_flat AS pickup
    ON pickup.location_key = f.pickup_location_key
GROUP BY d.year_num, d.month_num, pickup.borough_name
ORDER BY d.year_num, d.month_num, pickup.borough_name;

-- 3. Flat model: all dimensions needed by this query have been denormalized
-- into the temporary fact table. This measures the lowest-join baseline.
EXPLAIN (ANALYZE, BUFFERS, SUMMARY)
SELECT
    year_num,
    month_num,
    pickup_borough,
    COUNT(*) AS trip_count,
    SUM(total_amount) AS revenue
FROM benchmark_fact_flat
GROUP BY year_num, month_num, pickup_borough
ORDER BY year_num, month_num, pickup_borough;

-- 4. Indexed versus no-index access path for a selective monthly filter.
-- The index is dropped only inside this transaction and is restored by the
-- ROLLBACK at the end of the script.
BEGIN;

EXPLAIN (ANALYZE, BUFFERS, SUMMARY)
SELECT COUNT(*), SUM(total_amount)
FROM fact_trip
WHERE pickup_date >= DATE '2025-01-01'
  AND pickup_date < DATE '2025-02-01';

DROP INDEX fact_trip_pickup_date_idx;

EXPLAIN (ANALYZE, BUFFERS, SUMMARY)
SELECT COUNT(*), SUM(total_amount)
FROM fact_trip
WHERE pickup_date >= DATE '2025-01-01'
  AND pickup_date < DATE '2025-02-01';

ROLLBACK;

-- 5. Materialized aggregate baseline. This is temporary and therefore does
-- not leave a new production object behind.
CREATE TEMP TABLE benchmark_monthly_kpis AS
SELECT
    date_trunc('month', pickup_date)::date AS month_start,
    COUNT(*) AS trip_count,
    SUM(total_amount) AS revenue,
    AVG(trip_distance) AS average_distance
FROM fact_trip
GROUP BY date_trunc('month', pickup_date)::date;

CREATE INDEX benchmark_monthly_kpis_month_idx
    ON benchmark_monthly_kpis (month_start);

ANALYZE benchmark_monthly_kpis;

EXPLAIN (ANALYZE, BUFFERS, SUMMARY)
SELECT month_start, trip_count, revenue, average_distance
FROM benchmark_monthly_kpis
ORDER BY month_start;

-- Compare execution time, planning time, rows, and shared buffer activity in
-- the EXPLAIN output. Empty fact_trip is a valid infrastructure run but does
-- not produce a meaningful performance comparison.
