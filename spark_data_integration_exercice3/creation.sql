-- =====================================================================
-- Exercice 3 : Data Warehouse NYC Yellow Taxi - modele en flocon
-- SGBD : PostgreSQL 16
-- =====================================================================

DROP TABLE IF EXISTS fact_trip;
DROP TABLE IF EXISTS dim_zone;
DROP TABLE IF EXISTS dim_borough;
DROP TABLE IF EXISTS dim_vendor;
DROP TABLE IF EXISTS dim_rate_code;
DROP TABLE IF EXISTS dim_payment_type;
DROP TABLE IF EXISTS dim_date;

-- ---------------------------------------------------------------------
-- Dimensions
-- ---------------------------------------------------------------------

-- Arrondissements (branche du flocon : dim_zone -> dim_borough)
CREATE TABLE dim_borough (
    borough_id    SMALLINT     PRIMARY KEY,
    borough_name  VARCHAR(50)  NOT NULL UNIQUE
);

-- Zones de taxi TLC (1 a 265)
CREATE TABLE dim_zone (
    zone_id       SMALLINT     PRIMARY KEY CHECK (zone_id BETWEEN 1 AND 265),
    zone_name     VARCHAR(100) NOT NULL,
    service_zone  VARCHAR(50),
    borough_id    SMALLINT     NOT NULL REFERENCES dim_borough (borough_id)
);

-- Fournisseurs de taximetres (VendorID)
CREATE TABLE dim_vendor (
    vendor_id     SMALLINT     PRIMARY KEY,
    vendor_name   VARCHAR(100) NOT NULL
);

-- Codes tarifaires (RatecodeID)
CREATE TABLE dim_rate_code (
    rate_code_id   SMALLINT    PRIMARY KEY,
    rate_code_name VARCHAR(50) NOT NULL
);

-- Modes de paiement (payment_type)
CREATE TABLE dim_payment_type (
    payment_type_id   SMALLINT    PRIMARY KEY CHECK (payment_type_id BETWEEN 0 AND 6),
    payment_type_name VARCHAR(50) NOT NULL
);

-- Calendrier (une ligne par jour), cle au format AAAAMMJJ
CREATE TABLE dim_date (
    date_id      INTEGER     PRIMARY KEY,
    full_date    DATE        NOT NULL UNIQUE,
    year         SMALLINT    NOT NULL,
    quarter      SMALLINT    NOT NULL CHECK (quarter BETWEEN 1 AND 4),
    month        SMALLINT    NOT NULL CHECK (month BETWEEN 1 AND 12),
    month_name   VARCHAR(10) NOT NULL,
    day          SMALLINT    NOT NULL CHECK (day BETWEEN 1 AND 31),
    day_of_week  SMALLINT    NOT NULL CHECK (day_of_week BETWEEN 1 AND 7),  -- 1 = lundi
    day_name     VARCHAR(10) NOT NULL,
    is_weekend   BOOLEAN     NOT NULL
);

-- ---------------------------------------------------------------------
-- Table de faits : une ligne par course
-- ---------------------------------------------------------------------
CREATE TABLE fact_trip (
    trip_id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    -- Cles vers les dimensions
    vendor_id             SMALLINT NOT NULL REFERENCES dim_vendor (vendor_id),
    pickup_date_id        INTEGER  NOT NULL REFERENCES dim_date (date_id),
    rate_code_id          SMALLINT NOT NULL REFERENCES dim_rate_code (rate_code_id),
    payment_type_id       SMALLINT NOT NULL REFERENCES dim_payment_type (payment_type_id),
    pu_zone_id            SMALLINT NOT NULL REFERENCES dim_zone (zone_id),
    do_zone_id            SMALLINT NOT NULL REFERENCES dim_zone (zone_id),

    -- Attributs de la course
    pickup_datetime       TIMESTAMP NOT NULL,
    dropoff_datetime      TIMESTAMP NOT NULL,
    pickup_hour           SMALLINT  NOT NULL CHECK (pickup_hour BETWEEN 0 AND 23),
    store_and_fwd_flag    CHAR(1)   CHECK (store_and_fwd_flag IN ('Y', 'N')),

    -- Mesures
    passenger_count       SMALLINT      CHECK (passenger_count > 0),
    trip_distance         NUMERIC(8,2)  NOT NULL CHECK (trip_distance > 0),
    trip_duration_min     NUMERIC(8,2)  NOT NULL CHECK (trip_duration_min > 0),
    fare_amount           NUMERIC(10,2) NOT NULL CHECK (fare_amount >= 0),
    extra                 NUMERIC(10,2),
    mta_tax               NUMERIC(10,2),
    tip_amount            NUMERIC(10,2),
    tolls_amount          NUMERIC(10,2),
    improvement_surcharge NUMERIC(10,2),
    congestion_surcharge  NUMERIC(10,2),
    airport_fee           NUMERIC(10,2),
    cbd_congestion_fee    NUMERIC(10,2),
    total_amount          NUMERIC(10,2) NOT NULL CHECK (total_amount > 0),

    CHECK (dropoff_datetime > pickup_datetime)
);

-- Index sur les cles etrangeres les plus utilisees par le dashboard
CREATE INDEX idx_fact_trip_date    ON fact_trip (pickup_date_id);
CREATE INDEX idx_fact_trip_pu_zone ON fact_trip (pu_zone_id);
CREATE INDEX idx_fact_trip_do_zone ON fact_trip (do_zone_id);
CREATE INDEX idx_fact_trip_payment ON fact_trip (payment_type_id);
