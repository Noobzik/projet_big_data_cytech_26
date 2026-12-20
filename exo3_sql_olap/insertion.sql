BEGIN;

INSERT INTO dim_vendor (vendor_key, vendor_id, vendor_name) VALUES
    (1, 1, 'Creative Mobile Technologies'),
    (2, 2, 'Curb Mobility'),
    (3, 6, 'Myle Technologies'),
    (4, 7, 'Helix')
ON CONFLICT DO NOTHING;

INSERT INTO dim_rate_code (rate_code_key, rate_code_id, rate_code_name) VALUES
    (1, 1, 'Standard rate'),
    (2, 2, 'JFK'),
    (3, 3, 'Newark'),
    (4, 4, 'Nassau or Westchester'),
    (5, 5, 'Negotiated fare'),
    (6, 6, 'Group ride'),
    (7, 99, 'Unknown')
ON CONFLICT DO NOTHING;

INSERT INTO dim_payment_type (payment_type_key, payment_type_id, payment_type_name) VALUES
    (1, 0, 'Flex Fare'),
    (2, 1, 'Credit card'),
    (3, 2, 'Cash'),
    (4, 3, 'No charge'),
    (5, 4, 'Dispute'),
    (6, 5, 'Unknown'),
    (7, 6, 'Voided trip')
ON CONFLICT DO NOTHING;

CREATE TEMP TABLE taxi_zone_lookup (
    location_id INTEGER NOT NULL,
    borough_name TEXT NOT NULL,
    zone_name TEXT NOT NULL,
    service_zone_name TEXT NOT NULL
);

COPY taxi_zone_lookup (location_id, borough_name, zone_name, service_zone_name)
FROM '/opt/tlc-references/taxi_zone_lookup.csv'
WITH (FORMAT csv, HEADER true, QUOTE '"');

INSERT INTO dim_borough (borough_name)
SELECT DISTINCT borough_name
FROM taxi_zone_lookup
ON CONFLICT (borough_name) DO NOTHING;

INSERT INTO dim_service_zone (service_zone_name)
SELECT DISTINCT service_zone_name
FROM taxi_zone_lookup
ON CONFLICT (service_zone_name) DO NOTHING;

INSERT INTO dim_time (time_key, hour_of_day, time_bucket)
SELECT hour_of_day,
       hour_of_day,
       CASE
           WHEN hour_of_day BETWEEN 0 AND 5 THEN 'Night'
           WHEN hour_of_day BETWEEN 6 AND 9 THEN 'Morning peak'
           WHEN hour_of_day BETWEEN 10 AND 15 THEN 'Daytime'
           WHEN hour_of_day BETWEEN 16 AND 19 THEN 'Evening peak'
           ELSE 'Evening'
       END
FROM generate_series(0, 23) AS hours(hour_of_day)
ON CONFLICT (time_key) DO NOTHING;

INSERT INTO dim_date (date_key, day_of_month, month_num, year_num, day_of_week, is_weekend)
SELECT day::DATE,
       EXTRACT(DAY FROM day)::SMALLINT,
       EXTRACT(MONTH FROM day)::SMALLINT,
       EXTRACT(YEAR FROM day)::SMALLINT,
       EXTRACT(ISODOW FROM day)::SMALLINT,
       EXTRACT(ISODOW FROM day) IN (6, 7)
FROM generate_series(DATE '2024-10-01', DATE '2025-03-31', INTERVAL '1 day') AS dates(day)
ON CONFLICT (date_key) DO NOTHING;

INSERT INTO dim_location (location_id, zone_name, borough_key, service_zone_key)
SELECT lookup.location_id,
       lookup.zone_name,
       borough.borough_key,
       service_zone.service_zone_key
FROM taxi_zone_lookup AS lookup
JOIN dim_borough AS borough ON borough.borough_name = lookup.borough_name
JOIN dim_service_zone AS service_zone ON service_zone.service_zone_name = lookup.service_zone_name
ON CONFLICT (location_id) DO NOTHING;

COMMIT;
