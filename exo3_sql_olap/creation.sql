DROP TABLE IF EXISTS fact_trip, dim_zone, dim_borough, dim_vendor,
    dim_rate_code, dim_payment_type, dim_date CASCADE;

CREATE TABLE dim_borough (
    borough_id   SERIAL PRIMARY KEY,
    borough_name VARCHAR(50) NOT NULL UNIQUE
);

CREATE TABLE dim_zone (
    location_id  INT PRIMARY KEY,
    zone_name    VARCHAR(100),
    service_zone VARCHAR(50),
    borough_id   INT NOT NULL REFERENCES dim_borough (borough_id)
);

CREATE TABLE dim_vendor (
    vendor_id INT PRIMARY KEY,
    label     VARCHAR(100) NOT NULL
);

CREATE TABLE dim_rate_code (
    rate_code_id INT PRIMARY KEY,
    label        VARCHAR(100) NOT NULL
);

CREATE TABLE dim_payment_type (
    payment_type_id INT PRIMARY KEY,
    label           VARCHAR(100) NOT NULL
);

CREATE TABLE dim_date (
    date_key  INT PRIMARY KEY,
    full_date DATE NOT NULL UNIQUE,
    year      INT NOT NULL,
    month     INT NOT NULL,
    day       INT NOT NULL,
    weekday   INT NOT NULL
);

CREATE TABLE fact_trip (
    trip_id               BIGSERIAL PRIMARY KEY,
    vendor_id             INT REFERENCES dim_vendor (vendor_id),
    pickup_date_key       INT NOT NULL REFERENCES dim_date (date_key),
    pickup_ts             TIMESTAMP NOT NULL,
    dropoff_ts            TIMESTAMP NOT NULL,
    pu_location_id        INT NOT NULL REFERENCES dim_zone (location_id),
    do_location_id        INT NOT NULL REFERENCES dim_zone (location_id),
    rate_code_id          INT REFERENCES dim_rate_code (rate_code_id),
    payment_type_id       INT REFERENCES dim_payment_type (payment_type_id),
    store_and_fwd_flag    CHAR(1),
    passenger_count       INT CHECK (passenger_count >= 0),
    trip_distance         NUMERIC(10, 2) CHECK (trip_distance >= 0),
    fare_amount           NUMERIC(10, 2),
    extra                 NUMERIC(10, 2),
    mta_tax               NUMERIC(10, 2),
    tip_amount            NUMERIC(10, 2),
    tolls_amount          NUMERIC(10, 2),
    improvement_surcharge NUMERIC(10, 2),
    congestion_surcharge  NUMERIC(10, 2),
    airport_fee           NUMERIC(10, 2),
    cbd_congestion_fee    NUMERIC(10, 2),
    total_amount          NUMERIC(10, 2),
    CHECK (dropoff_ts >= pickup_ts)
);

CREATE INDEX idx_fact_pickup_date ON fact_trip (pickup_date_key);
CREATE INDEX idx_fact_pu_location ON fact_trip (pu_location_id);
