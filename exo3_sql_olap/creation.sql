DROP TABLE IF EXISTS fact_trip, dim_date, dim_zone, dim_service_zone, dim_borough,
                     dim_vendor, dim_rate_code, dim_payment_type CASCADE;

-- Hiérarchie géographique : la partie « flocon » (zone -> arrondissement, zone -> type de zone)
CREATE TABLE dim_borough (
    borough_id   SERIAL PRIMARY KEY,
    borough_name VARCHAR(30) NOT NULL UNIQUE
);

CREATE TABLE dim_service_zone (
    service_zone_id   SERIAL PRIMARY KEY,
    service_zone_name VARCHAR(30) NOT NULL UNIQUE
);

CREATE TABLE dim_zone (
    location_id     INTEGER PRIMARY KEY CHECK (location_id BETWEEN 1 AND 265),
    zone_name       VARCHAR(100) NOT NULL,
    borough_id      INTEGER NOT NULL REFERENCES dim_borough (borough_id),
    service_zone_id INTEGER NOT NULL REFERENCES dim_service_zone (service_zone_id)
);

CREATE TABLE dim_vendor (
    vendor_id   INTEGER PRIMARY KEY,
    vendor_name VARCHAR(60) NOT NULL
);

CREATE TABLE dim_rate_code (
    rate_code_id   INTEGER PRIMARY KEY,
    rate_code_name VARCHAR(60) NOT NULL
);

CREATE TABLE dim_payment_type (
    payment_type_id   INTEGER PRIMARY KEY,
    payment_type_name VARCHAR(60) NOT NULL
);

CREATE TABLE dim_date (
    date_id     INTEGER PRIMARY KEY,  -- AAAAMMJJ, ex. 20250115
    full_date   DATE NOT NULL UNIQUE,
    year        SMALLINT NOT NULL,
    month       SMALLINT NOT NULL CHECK (month BETWEEN 1 AND 12),
    day         SMALLINT NOT NULL CHECK (day BETWEEN 1 AND 31),
    day_of_week SMALLINT NOT NULL CHECK (day_of_week BETWEEN 1 AND 7),  -- 1 = lundi
    is_weekend  BOOLEAN NOT NULL
);

CREATE TABLE fact_trip (
    trip_id            BIGSERIAL PRIMARY KEY,

    pickup_date_id     INTEGER NOT NULL REFERENCES dim_date (date_id),
    vendor_id          INTEGER NOT NULL REFERENCES dim_vendor (vendor_id),
    rate_code_id       INTEGER NOT NULL REFERENCES dim_rate_code (rate_code_id),
    payment_type_id    INTEGER NOT NULL REFERENCES dim_payment_type (payment_type_id),
    pu_location_id     INTEGER NOT NULL REFERENCES dim_zone (location_id),
    do_location_id     INTEGER NOT NULL REFERENCES dim_zone (location_id),

    pickup_datetime    TIMESTAMP NOT NULL,
    dropoff_datetime   TIMESTAMP NOT NULL,
    store_and_fwd_flag CHAR(1)   NOT NULL CHECK (store_and_fwd_flag IN ('Y', 'N')),

    -- mesures (mêmes règles que cleanData de l'exercice 2)
    passenger_count       SMALLINT         NOT NULL CHECK (passenger_count > 0),
    trip_distance         DOUBLE PRECISION NOT NULL CHECK (trip_distance > 0 AND trip_distance < 100),
    fare_amount           NUMERIC(10, 2)   NOT NULL CHECK (fare_amount >= 0),
    extra                 NUMERIC(10, 2)   NOT NULL,
    mta_tax               NUMERIC(10, 2)   NOT NULL,
    tip_amount            NUMERIC(10, 2)   NOT NULL,
    tolls_amount          NUMERIC(10, 2)   NOT NULL,
    improvement_surcharge NUMERIC(10, 2)   NOT NULL,
    congestion_surcharge  NUMERIC(10, 2)   NOT NULL,
    airport_fee           NUMERIC(10, 2)   NOT NULL,
    cbd_congestion_fee    NUMERIC(10, 2)   NOT NULL,
    total_amount          NUMERIC(10, 2)   NOT NULL CHECK (total_amount > 0),

    CHECK (dropoff_datetime > pickup_datetime)
);
