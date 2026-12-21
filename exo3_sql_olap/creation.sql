-- Exercice 3 : Data Warehouse NYC Yellow Taxi - modèle en FLOCON
-- PostgreSQL. Flocon sur la géographie : zone -> arrondissement / zone de service.

DROP TABLE IF EXISTS fact_trip CASCADE;
DROP TABLE IF EXISTS dim_location CASCADE;
DROP TABLE IF EXISTS dim_borough CASCADE;
DROP TABLE IF EXISTS dim_service_zone CASCADE;
DROP TABLE IF EXISTS dim_vendor CASCADE;
DROP TABLE IF EXISTS dim_rate_code CASCADE;
DROP TABLE IF EXISTS dim_payment_type CASCADE;
DROP TABLE IF EXISTS dim_date CASCADE;
DROP TABLE IF EXISTS dim_time CASCADE;

-- Dimensions de référence (codes du dictionnaire de données NYC TLC)
CREATE TABLE dim_vendor (
    vendor_id    SMALLINT PRIMARY KEY,
    vendor_name  VARCHAR(100) NOT NULL UNIQUE
);

CREATE TABLE dim_rate_code (
    rate_code_id   SMALLINT PRIMARY KEY,
    rate_code_name VARCHAR(50) NOT NULL UNIQUE
);

CREATE TABLE dim_payment_type (
    payment_type_id   SMALLINT PRIMARY KEY,
    payment_type_name VARCHAR(50) NOT NULL UNIQUE
);

-- Hiérarchie géographique (partie "flocon")
CREATE TABLE dim_borough (
    borough_id   SMALLINT PRIMARY KEY,
    borough_name VARCHAR(50) NOT NULL UNIQUE
);

CREATE TABLE dim_service_zone (
    service_zone_id   SMALLINT PRIMARY KEY,
    service_zone_name VARCHAR(50) NOT NULL UNIQUE
);

CREATE TABLE dim_location (
    location_id     SMALLINT PRIMARY KEY,
    zone_name       VARCHAR(100) NOT NULL,
    borough_id      SMALLINT NOT NULL REFERENCES dim_borough (borough_id),
    service_zone_id SMALLINT NOT NULL REFERENCES dim_service_zone (service_zone_id),
    CONSTRAINT chk_location_id CHECK (location_id BETWEEN 1 AND 265)
);

-- Dimensions temporelles
CREATE TABLE dim_date (
    date_id      INTEGER PRIMARY KEY,          -- format AAAAMMJJ
    full_date    DATE NOT NULL UNIQUE,
    year         SMALLINT NOT NULL,
    quarter      SMALLINT NOT NULL CHECK (quarter BETWEEN 1 AND 4),
    month        SMALLINT NOT NULL CHECK (month BETWEEN 1 AND 12),
    month_name   VARCHAR(10) NOT NULL,
    day          SMALLINT NOT NULL CHECK (day BETWEEN 1 AND 31),
    day_of_week  SMALLINT NOT NULL CHECK (day_of_week BETWEEN 1 AND 7), -- 1 = lundi (ISO)
    day_name     VARCHAR(10) NOT NULL,
    is_weekend   BOOLEAN NOT NULL
);

CREATE TABLE dim_time (
    hour_id     SMALLINT PRIMARY KEY CHECK (hour_id BETWEEN 0 AND 23),
    day_period  VARCHAR(20) NOT NULL,          -- nuit, matin, midi, après-midi, soirée
    is_rush_hour BOOLEAN NOT NULL
);

-- Table de faits : une ligne = une course
CREATE TABLE fact_trip (
    trip_id                BIGSERIAL PRIMARY KEY,
    vendor_id              SMALLINT NOT NULL REFERENCES dim_vendor (vendor_id),
    pickup_date_id         INTEGER  NOT NULL REFERENCES dim_date (date_id),
    pickup_hour_id         SMALLINT NOT NULL REFERENCES dim_time (hour_id),
    dropoff_date_id        INTEGER  NOT NULL REFERENCES dim_date (date_id),
    dropoff_hour_id        SMALLINT NOT NULL REFERENCES dim_time (hour_id),
    pu_location_id         SMALLINT NOT NULL REFERENCES dim_location (location_id),
    do_location_id         SMALLINT NOT NULL REFERENCES dim_location (location_id),
    rate_code_id           SMALLINT NOT NULL REFERENCES dim_rate_code (rate_code_id),
    payment_type_id        SMALLINT NOT NULL REFERENCES dim_payment_type (payment_type_id),
    pickup_datetime        TIMESTAMP NOT NULL,
    dropoff_datetime       TIMESTAMP NOT NULL,
    store_and_fwd_flag     CHAR(1) CHECK (store_and_fwd_flag IN ('Y', 'N')),
    passenger_count        SMALLINT CHECK (passenger_count BETWEEN 0 AND 9),
    -- mesures
    trip_distance          NUMERIC(8, 2)  NOT NULL CHECK (trip_distance >= 0),
    trip_duration_min      NUMERIC(8, 2)  NOT NULL CHECK (trip_duration_min > 0),
    fare_amount            NUMERIC(10, 2) NOT NULL CHECK (fare_amount >= 0),
    extra                  NUMERIC(10, 2) NOT NULL DEFAULT 0,
    mta_tax                NUMERIC(10, 2) NOT NULL DEFAULT 0,
    tip_amount             NUMERIC(10, 2) NOT NULL DEFAULT 0 CHECK (tip_amount >= 0),
    tolls_amount           NUMERIC(10, 2) NOT NULL DEFAULT 0 CHECK (tolls_amount >= 0),
    improvement_surcharge  NUMERIC(10, 2) NOT NULL DEFAULT 0,
    congestion_surcharge   NUMERIC(10, 2) NOT NULL DEFAULT 0,
    airport_fee            NUMERIC(10, 2) NOT NULL DEFAULT 0,
    cbd_congestion_fee     NUMERIC(10, 2) NOT NULL DEFAULT 0,
    total_amount           NUMERIC(10, 2) NOT NULL CHECK (total_amount >= 0),
    source_file            VARCHAR(100) NOT NULL,
    CONSTRAINT chk_dropoff_after_pickup CHECK (dropoff_datetime > pickup_datetime)
);

-- Index sur les clés étrangères les plus utilisées en analyse
CREATE INDEX idx_fact_pickup_date   ON fact_trip (pickup_date_id);
CREATE INDEX idx_fact_pickup_hour   ON fact_trip (pickup_hour_id);
CREATE INDEX idx_fact_pu_location   ON fact_trip (pu_location_id);
CREATE INDEX idx_fact_do_location   ON fact_trip (do_location_id);
CREATE INDEX idx_fact_payment_type  ON fact_trip (payment_type_id);
CREATE INDEX idx_fact_source_file   ON fact_trip (source_file);
