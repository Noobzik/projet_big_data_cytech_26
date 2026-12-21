INSERT INTO dim_vendor (vendor_id, label) VALUES
    (1, 'Creative Mobile Technologies'),
    (2, 'VeriFone / Curb Mobility'),
    (6, 'Myle Technologies'),
    (7, 'Helix');

INSERT INTO dim_rate_code (rate_code_id, label) VALUES
    (1, 'Standard rate'),
    (2, 'JFK'),
    (3, 'Newark'),
    (4, 'Nassau or Westchester'),
    (5, 'Negotiated fare'),
    (6, 'Group ride'),
    (99, 'Unknown');

INSERT INTO dim_payment_type (payment_type_id, label) VALUES
    (0, 'Flex fare trip'),
    (1, 'Credit card'),
    (2, 'Cash'),
    (3, 'No charge'),
    (4, 'Dispute'),
    (5, 'Unknown'),
    (6, 'Voided trip');

INSERT INTO dim_date (date_key, full_date, year, month, day, weekday)
SELECT TO_CHAR(d, 'YYYYMMDD')::INT,
       d::DATE,
       EXTRACT(YEAR FROM d)::INT,
       EXTRACT(MONTH FROM d)::INT,
       EXTRACT(DAY FROM d)::INT,
       EXTRACT(ISODOW FROM d)::INT
FROM generate_series('2025-01-01'::DATE, '2025-12-31'::DATE, '1 day') AS d;

CREATE TEMP TABLE zone_stage (
    location_id  INT,
    borough      TEXT,
    zone         TEXT,
    service_zone TEXT
);

\copy zone_stage FROM '/tmp/taxi_zone_lookup.csv' WITH (FORMAT csv, HEADER true)

INSERT INTO dim_borough (borough_name)
SELECT DISTINCT borough FROM zone_stage WHERE borough IS NOT NULL;

INSERT INTO dim_zone (location_id, zone_name, service_zone, borough_id)
SELECT s.location_id, s.zone, s.service_zone, b.borough_id
FROM zone_stage s
JOIN dim_borough b ON b.borough_name = s.borough;
