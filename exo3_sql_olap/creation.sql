-- =============================================================================
-- Exercice 3 : Création du Data Warehouse NYC Yellow Taxi (Modèle en flocon)
-- SGBD cible : PostgreSQL 16 (base nyc_dw)
-- =============================================================================

-- Nettoyage préalable pour pouvoir rejouer le script en développement
-- (À commenter en production pour éviter toute suppression de données)
DROP TABLE IF EXISTS public.fact_trip CASCADE;
DROP TABLE IF EXISTS public.dim_time CASCADE;
DROP TABLE IF EXISTS public.dim_day_period CASCADE;
DROP TABLE IF EXISTS public.dim_date CASCADE;
DROP TABLE IF EXISTS public.dim_month CASCADE;
DROP TABLE IF EXISTS public.dim_quarter CASCADE;
DROP TABLE IF EXISTS public.dim_year CASCADE;
DROP TABLE IF EXISTS public.dim_zone CASCADE;
DROP TABLE IF EXISTS public.dim_service_zone CASCADE;
DROP TABLE IF EXISTS public.dim_borough CASCADE;
DROP TABLE IF EXISTS public.dim_store_flag CASCADE;
DROP TABLE IF EXISTS public.dim_payment_type CASCADE;
DROP TABLE IF EXISTS public.dim_ratecode CASCADE;
DROP TABLE IF EXISTS public.dim_vendor CASCADE;

-- -----------------------------------------------------------------------------
-- 1. Dimensions simples (référentiels métier NYC TLC)
-- -----------------------------------------------------------------------------

CREATE TABLE public.dim_vendor (
                                   vendor_id         INTEGER PRIMARY KEY,
                                   vendor_name       VARCHAR(100) NOT NULL,
                                   vendor_short_name VARCHAR(20)  NOT NULL
);

CREATE TABLE public.dim_ratecode (
                                     ratecode_id   INTEGER PRIMARY KEY,
                                     ratecode_name VARCHAR(60)  NOT NULL,
                                     description   VARCHAR(255)
);

CREATE TABLE public.dim_payment_type (
                                         payment_type_id   INTEGER PRIMARY KEY,
                                         payment_type_name VARCHAR(50)  NOT NULL,
                                         description       VARCHAR(255)
);

CREATE TABLE public.dim_store_flag (
                                       flag_code  CHAR(1) PRIMARY KEY CHECK (flag_code IN ('Y', 'N')),
                                       flag_label VARCHAR(100) NOT NULL
);

-- -----------------------------------------------------------------------------
-- 2. Flocon géographique : dim_zone -> dim_borough & dim_service_zone
-- -----------------------------------------------------------------------------

CREATE TABLE public.dim_borough (
                                    borough_id   SERIAL PRIMARY KEY,
                                    borough_name VARCHAR(50) NOT NULL UNIQUE
);

CREATE TABLE public.dim_service_zone (
                                         service_zone_id   SERIAL PRIMARY KEY,
                                         service_zone_name VARCHAR(50) NOT NULL UNIQUE
);

CREATE TABLE public.dim_zone (
                                 location_id     INTEGER PRIMARY KEY CHECK (location_id BETWEEN 1 AND 265),
                                 zone_name       VARCHAR(120) NOT NULL,
                                 borough_id      INTEGER NOT NULL REFERENCES public.dim_borough(borough_id),
                                 service_zone_id INTEGER NOT NULL REFERENCES public.dim_service_zone(service_zone_id)
);

-- -----------------------------------------------------------------------------
-- 3. Flocon calendrier : dim_date -> dim_month -> dim_quarter -> dim_year
-- -----------------------------------------------------------------------------

CREATE TABLE public.dim_year (
                                 year_id      INTEGER PRIMARY KEY CHECK (year_id BETWEEN 2009 AND 2100),
                                 is_leap_year BOOLEAN NOT NULL
);

CREATE TABLE public.dim_quarter (
                                    quarter_key    INTEGER PRIMARY KEY, -- format YYYYQ (ex. 20241)
                                    year_id        INTEGER NOT NULL REFERENCES public.dim_year(year_id),
                                    quarter_number INTEGER NOT NULL CHECK (quarter_number BETWEEN 1 AND 4),
                                    quarter_label  VARCHAR(10) NOT NULL,
                                    CONSTRAINT uq_quarter_year_num UNIQUE (year_id, quarter_number)
);

CREATE TABLE public.dim_month (
                                  month_key    INTEGER PRIMARY KEY, -- format YYYYMM (ex. 202401)
                                  quarter_key  INTEGER NOT NULL REFERENCES public.dim_quarter(quarter_key),
                                  month_number INTEGER NOT NULL CHECK (month_number BETWEEN 1 AND 12),
                                  month_name   VARCHAR(20) NOT NULL,
                                  CONSTRAINT uq_month_quarter_num UNIQUE (quarter_key, month_number)
);

CREATE TABLE public.dim_date (
                                 date_key     INTEGER PRIMARY KEY, -- format YYYYMMDD (ex. 20240115)
                                 full_date    DATE NOT NULL UNIQUE,
                                 month_key    INTEGER NOT NULL REFERENCES public.dim_month(month_key),
                                 day_of_month INTEGER NOT NULL CHECK (day_of_month BETWEEN 1 AND 31),
                                 day_of_week  INTEGER NOT NULL CHECK (day_of_week BETWEEN 1 AND 7), -- 1=Lundi .. 7=Dimanche
                                 day_name     VARCHAR(20) NOT NULL,
                                 is_weekend   BOOLEAN NOT NULL
);

-- -----------------------------------------------------------------------------
-- 4. Flocon horaire : dim_time -> dim_day_period
-- -----------------------------------------------------------------------------

CREATE TABLE public.dim_day_period (
                                       day_period_id INTEGER PRIMARY KEY,
                                       period_name   VARCHAR(30) NOT NULL UNIQUE,
                                       hour_range    VARCHAR(20) NOT NULL
);

CREATE TABLE public.dim_time (
                                 time_key       INTEGER PRIMARY KEY, -- format HHMM (0 .. 2359)
                                 hour_of_day    INTEGER NOT NULL CHECK (hour_of_day BETWEEN 0 AND 23),
                                 minute_of_hour INTEGER NOT NULL CHECK (minute_of_hour BETWEEN 0 AND 59),
                                 formatted_time CHAR(5) NOT NULL UNIQUE, -- ex. '08:35'
                                 day_period_id  INTEGER NOT NULL REFERENCES public.dim_day_period(day_period_id)
);

-- -----------------------------------------------------------------------------
-- 5. Table de faits : fact_trip (grain = 1 course de taxi jaune)
-- -----------------------------------------------------------------------------

CREATE TABLE public.fact_trip (
                                  trip_id               BIGSERIAL PRIMARY KEY,

    -- Clés étrangères vers les dimensions
                                  vendor_id             INTEGER NOT NULL REFERENCES public.dim_vendor(vendor_id),
                                  ratecode_id           INTEGER NOT NULL REFERENCES public.dim_ratecode(ratecode_id),
                                  payment_type_id       INTEGER NOT NULL REFERENCES public.dim_payment_type(payment_type_id),
                                  store_and_fwd_flag    CHAR(1) NOT NULL REFERENCES public.dim_store_flag(flag_code),
                                  pu_location_id        INTEGER NOT NULL REFERENCES public.dim_zone(location_id),
                                  do_location_id        INTEGER NOT NULL REFERENCES public.dim_zone(location_id),
                                  pickup_date_key       INTEGER NOT NULL REFERENCES public.dim_date(date_key),
                                  dropoff_date_key      INTEGER NOT NULL REFERENCES public.dim_date(date_key),
                                  pickup_time_key       INTEGER NOT NULL REFERENCES public.dim_time(time_key),
                                  dropoff_time_key      INTEGER NOT NULL REFERENCES public.dim_time(time_key),

    -- Horodatages complets conservés pour l'audit et la précision à la seconde
                                  tpep_pickup_datetime  TIMESTAMP NOT NULL,
                                  tpep_dropoff_datetime TIMESTAMP NOT NULL,

    -- Mesures quantitatives
                                  passenger_count       INTEGER NOT NULL CHECK (passenger_count BETWEEN 1 AND 6),
                                  trip_distance         NUMERIC(10, 2) NOT NULL CHECK (trip_distance > 0),
                                  trip_duration_minutes NUMERIC(10, 2) NOT NULL CHECK (trip_duration_minutes > 0),
                                  fare_amount           NUMERIC(10, 2) NOT NULL CHECK (fare_amount > 0),
                                  extra                 NUMERIC(10, 2) NOT NULL DEFAULT 0 CHECK (extra >= 0),
                                  mta_tax               NUMERIC(10, 2) NOT NULL DEFAULT 0 CHECK (mta_tax >= 0),
                                  tip_amount            NUMERIC(10, 2) NOT NULL DEFAULT 0 CHECK (tip_amount >= 0),
                                  tolls_amount          NUMERIC(10, 2) NOT NULL DEFAULT 0 CHECK (tolls_amount >= 0),
                                  improvement_surcharge NUMERIC(10, 2) NOT NULL DEFAULT 0 CHECK (improvement_surcharge >= 0),
                                  congestion_surcharge  NUMERIC(10, 2) NOT NULL DEFAULT 0 CHECK (congestion_surcharge >= 0),
                                  airport_fee           NUMERIC(10, 2) NOT NULL DEFAULT 0 CHECK (airport_fee >= 0),
                                  cbd_congestion_fee    NUMERIC(10, 2) NOT NULL DEFAULT 0 CHECK (cbd_congestion_fee >= 0),
                                  total_amount          NUMERIC(10, 2) NOT NULL CHECK (total_amount > 0),

                                  CONSTRAINT chk_trip_datetime_order CHECK (tpep_dropoff_datetime > tpep_pickup_datetime)
);

-- -----------------------------------------------------------------------------
-- 6. Index sur les clés étrangères pour accélérer les agrégations OLAP / BI
-- -----------------------------------------------------------------------------

CREATE INDEX idx_fact_trip_pickup_date  ON public.fact_trip (pickup_date_key);
CREATE INDEX idx_fact_trip_pickup_time  ON public.fact_trip (pickup_time_key);
CREATE INDEX idx_fact_trip_pu_location  ON public.fact_trip (pu_location_id);
CREATE INDEX idx_fact_trip_do_location  ON public.fact_trip (do_location_id);
CREATE INDEX idx_fact_trip_vendor       ON public.fact_trip (vendor_id);
CREATE INDEX idx_fact_trip_payment_type ON public.fact_trip (payment_type_id);
CREATE INDEX idx_fact_trip_ratecode     ON public.fact_trip (ratecode_id);