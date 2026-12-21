-- Exercise 3 - Reference data (from the TLC data dictionary: vendors, rate codes,
-- payment types, taxi zones, ...). Runs after creation.sql.


INSERT INTO dim_vendor (vendor_id, vendor_name) VALUES
    (1, 'Creative Mobile Technologies, LLC'),
    (2, 'Curb Mobility, LLC'),
    (6, 'Myle Technologies Inc'),
    (7, 'Helix');

INSERT INTO dim_rate_code (rate_code_id, rate_code_name) VALUES
    (1, 'Standard rate'),
    (2, 'JFK'),
    (3, 'Newark'),
    (4, 'Nassau or Westchester'),
    (5, 'Negotiated fare'),
    (6, 'Group ride'),
    (99, 'Null/unknown');

INSERT INTO dim_payment_type (payment_type_id, payment_type_name) VALUES
    (0, 'Flex Fare trip'),
    (1, 'Credit card'),
    (2, 'Cash'),
    (3, 'No charge'),
    (4, 'Dispute'),
    (5, 'Unknown'),
    (6, 'Voided trip');

-- Load the CSV into a temporary staging table
CREATE TEMP TABLE staging_zone (
    location_id  INT,
    borough      VARCHAR(50),
    zone         VARCHAR(100),
    service_zone VARCHAR(50)
);

COPY staging_zone FROM '/references/taxi_zone_lookup.csv'
    WITH (FORMAT csv, HEADER true);

-- Snowflake sub-dimensions: one row per distinct value
INSERT INTO dim_borough (borough_name)
SELECT DISTINCT borough FROM staging_zone;

INSERT INTO dim_service_zone (service_zone_name)
SELECT DISTINCT service_zone FROM staging_zone;

-- Zones, linked to their borough and service zone
INSERT INTO dim_zone (zone_id, zone_name, borough_id, service_zone_id)
SELECT z.location_id, z.zone, b.borough_id, s.service_zone_id
FROM staging_zone z
JOIN dim_borough b      ON b.borough_name = z.borough
JOIN dim_service_zone s ON s.service_zone_name = z.service_zone;

DROP TABLE staging_zone;
