-- Exercise 3 - Snowflake schema (OLAP) for the NYC yellow taxi Data Warehouse.
-- Executed automatically by the postgres container on its FIRST start
-- (re-run manually after changes: see README "Reset the database").

CREATE TABLE dim_vendor (
    vendor_id   INT PRIMARY KEY,
    vendor_name VARCHAR(100) NOT NULL
);

CREATE TABLE dim_rate_code (
    rate_code_id   INT PRIMARY KEY,
    rate_code_name VARCHAR(50) NOT NULL
);

CREATE TABLE dim_payment_type (
    payment_type_id   INT PRIMARY KEY,
    payment_type_name VARCHAR(50) NOT NULL
);

CREATE TABLE dim_borough (
    borough_id   SERIAL PRIMARY KEY,
    borough_name VARCHAR(50) NOT NULL UNIQUE
);

CREATE TABLE dim_service_zone (
    service_zone_id   SERIAL PRIMARY KEY,
    service_zone_name VARCHAR(50) NOT NULL UNIQUE
);

CREATE TABLE dim_zone (
    zone_id         INT PRIMARY KEY,
    zone_name       VARCHAR(100) NOT NULL,
    borough_id      INT NOT NULL REFERENCES dim_borough(borough_id),
    service_zone_id INT NOT NULL REFERENCES dim_service_zone(service_zone_id)
);

CREATE TABLE fact_trip (
    trip_id               BIGSERIAL PRIMARY KEY,
    vendor_id             INT NOT NULL REFERENCES dim_vendor(vendor_id),
    rate_code_id          INT REFERENCES dim_rate_code(rate_code_id),
    payment_type_id       INT NOT NULL REFERENCES dim_payment_type(payment_type_id),
    pu_zone_id            INT NOT NULL REFERENCES dim_zone(zone_id),
    do_zone_id            INT NOT NULL REFERENCES dim_zone(zone_id),
    pickup_datetime       TIMESTAMP NOT NULL,
    dropoff_datetime      TIMESTAMP NOT NULL,
    passenger_count       INT,
    trip_distance         NUMERIC(10,2) NOT NULL,
    store_and_fwd_flag    CHAR(1),
    fare_amount           NUMERIC(10,2) NOT NULL,
    extra                 NUMERIC(10,2),
    mta_tax               NUMERIC(10,2),
    tip_amount            NUMERIC(10,2),
    tolls_amount          NUMERIC(10,2),
    improvement_surcharge NUMERIC(10,2),
    congestion_surcharge  NUMERIC(10,2),
    airport_fee           NUMERIC(10,2),
    cbd_congestion_fee    NUMERIC(10,2),
    total_amount          NUMERIC(10,2) NOT NULL,

    CHECK (dropoff_datetime >= pickup_datetime),
    CHECK (passenger_count >= 0),
    CHECK (trip_distance >= 0),
    CHECK (fare_amount >= 0),
    CHECK (total_amount >= 0),
    CHECK (store_and_fwd_flag IN ('Y', 'N'))
);