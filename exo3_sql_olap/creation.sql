-- Ex 3, création du Data Warehouse des taxis jaunes de New York (PostgreSQL 17), modèle en flocon.
--
-- Exécuté automatiquement à la première création du conteneur PostgreSQL (dossier /docker-entrypoint-initdb.d/),
-- avant insertion.sql qui remplit les dimensions. Pour tout recréer, docker compose down puis
-- docker volume rm <projet>_pg-data (voir le README).
--
--   fact_trip                       une ligne par course valide (branche 2 de l'Ex 2), partitionnée par mois
--     ├── dim_date, dim_time        jour et minute de la prise en charge
--     ├── dim_location (2 fois)     zone de prise en charge et zone de dépose
--     │     ├── dim_borough           ┐ chaque zone renvoie à son arrondissement et à son type de zone,
--     │     └── dim_service_zone      ┘ et ce sont ces deux tables qui font du modèle un flocon
--     ├── dim_vendor                fournisseur du taximètre
--     ├── dim_rate_code             tarif
--     └── dim_payment_type          mode de paiement
--
-- Les valeurs autorisées viennent de references/taxi_zone_lookup.csv et du dictionnaire de données de la TLC
-- https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf

BEGIN;

-- Dimensions géographiques
CREATE TABLE dim_borough (
    borough_id   smallint    PRIMARY KEY,
    borough_name varchar(20) NOT NULL UNIQUE
);
COMMENT ON TABLE dim_borough IS 'Arrondissement de New York (colonne Borough de taxi_zone_lookup.csv)';

CREATE TABLE dim_service_zone (
    service_zone_id   smallint    PRIMARY KEY,
    service_zone_name varchar(20) NOT NULL UNIQUE
);
COMMENT ON TABLE dim_service_zone IS 'Type de zone de service : Yellow Zone, Boro Zone, Airports, EWR (taxi_zone_lookup.csv)';

CREATE TABLE dim_location (
    location_id     smallint    PRIMARY KEY CHECK (location_id BETWEEN 1 AND 265),
    zone_name       varchar(60) NOT NULL,  -- pas UNIQUE, le même nom sert aux zones 103, 104 et 105
    borough_id      smallint    NOT NULL REFERENCES dim_borough (borough_id),
    service_zone_id smallint    NOT NULL REFERENCES dim_service_zone (service_zone_id)
);
CREATE INDEX dim_location_borough_idx ON dim_location (borough_id);
CREATE INDEX dim_location_service_zone_idx ON dim_location (service_zone_id);
COMMENT ON TABLE dim_location IS 'Zone de taxi de la TLC (PULocationID et DOLocationID) ; 264 = inconnue, 265 = hors de New York';

-- Codes du dictionnaire de la TLC, avec le libellé du contrat et un libellé français pour les tarifs et les paiements
CREATE TABLE dim_vendor (
    vendor_id   smallint    PRIMARY KEY,
    vendor_name varchar(60) NOT NULL
);
COMMENT ON TABLE dim_vendor IS 'Fournisseur du taximètre (VendorID)';

CREATE TABLE dim_rate_code (
    rate_code_id    smallint    PRIMARY KEY,
    rate_code_name  varchar(40) NOT NULL,
    rate_code_label varchar(40) NOT NULL
);
COMMENT ON TABLE dim_rate_code IS 'Tarif appliqué en fin de course (RatecodeID) ; un code absent est chargé en 99 (Null/unknown)';

CREATE TABLE dim_payment_type (
    payment_type_id    smallint    PRIMARY KEY,
    payment_type_name  varchar(40) NOT NULL,
    payment_type_label varchar(40) NOT NULL
);
COMMENT ON TABLE dim_payment_type IS 'Mode de paiement (payment_type)';

-- Dimensions temporelles
CREATE TABLE dim_date (
    date_id      integer     PRIMARY KEY,  -- AAAAMMJJ, par exemple 20261031
    full_date    date        NOT NULL UNIQUE,
    year         smallint    NOT NULL,
    quarter      smallint    NOT NULL CHECK (quarter BETWEEN 1 AND 4),
    month        smallint    NOT NULL CHECK (month BETWEEN 1 AND 12),
    month_name   varchar(10) NOT NULL,
    day_of_month smallint    NOT NULL CHECK (day_of_month BETWEEN 1 AND 31),
    day_of_week  smallint    NOT NULL CHECK (day_of_week BETWEEN 1 AND 7),  -- norme ISO, 1 = lundi, 7 = dimanche
    day_name     varchar(10) NOT NULL,
    is_weekend   boolean     NOT NULL,
    CHECK (date_id = year * 10000 + month * 100 + day_of_month)
);
COMMENT ON TABLE dim_date IS 'Calendrier (un jour par ligne) : jour de la prise en charge';

CREATE TABLE dim_time (
    time_id       smallint    PRIMARY KEY CHECK (time_id BETWEEN 0 AND 1439),  -- minute de la journée
    hour          smallint    NOT NULL CHECK (hour BETWEEN 0 AND 23),
    minute        smallint    NOT NULL CHECK (minute BETWEEN 0 AND 59),
    time_label    char(5)     NOT NULL,  -- « 08:05 »
    period_of_day varchar(12) NOT NULL CHECK (period_of_day IN ('nuit', 'matin', 'après-midi', 'soirée')),
    CHECK (time_id = hour * 60 + minute)
);
COMMENT ON TABLE dim_time IS 'Minute de la journée (heure × 60 + minute) de la prise en charge';

-- Table de faits, une ligne par course validée par la branche 1 de l'Ex 2.
--
-- Une partition par mois, créée par ensure_fact_trip_partition. Recharger un mois revient à vider sa partition
-- (TRUNCATE, instantané), donc relancer le job ne crée ni doublon ni espace perdu. Les contraintes CHECK reprennent les
-- règles de validation, en dernier garde-fou.
--
-- Pas d'index B-tree sur les clés étrangères. Les analyses agrègent des mois entiers (lecture séquentielle, jointures
-- par hachage sur de petites dimensions) et chaque index coûterait environ 0,3 Go pour 45 M de lignes (28 Mio mesurés
-- sur la partition d'octobre 2026).
CREATE TABLE fact_trip (
    trip_id               bigint       GENERATED ALWAYS AS IDENTITY,
    pickup_date_id        integer      NOT NULL REFERENCES dim_date (date_id),
    pickup_time_id        smallint     NOT NULL REFERENCES dim_time (time_id),
    pickup_location_id    smallint     NOT NULL REFERENCES dim_location (location_id),
    dropoff_location_id   smallint     NOT NULL REFERENCES dim_location (location_id),
    vendor_id             smallint     NOT NULL REFERENCES dim_vendor (vendor_id),
    rate_code_id          smallint     NOT NULL REFERENCES dim_rate_code (rate_code_id),
    payment_type_id       smallint     NOT NULL REFERENCES dim_payment_type (payment_type_id),
    -- attributs de la course sans table propre (dimensions « dégénérées »)
    store_and_forward     boolean,  -- store_and_fwd_flag, Y = vrai, N = faux, absent (Flex Fare) = null
    request_source        varchar(8)   CHECK (request_source ~ '^(CC|A|HV[0-9]{4}|EH[0-9]{4})$'),
    -- mesures
    passenger_count       smallint     CHECK (passenger_count BETWEEN 0 AND 9),
    trip_distance         numeric(6,2) NOT NULL CHECK (trip_distance BETWEEN 0 AND 100),
    trip_duration_s       integer      NOT NULL CHECK (trip_duration_s BETWEEN 1 AND 21600),
    fare_amount           numeric(8,2) NOT NULL CHECK (fare_amount BETWEEN 0 AND 1000),
    extra                 numeric(8,2) NOT NULL CHECK (extra BETWEEN 0 AND 1000),
    mta_tax               numeric(8,2) NOT NULL CHECK (mta_tax BETWEEN 0 AND 1000),
    tip_amount            numeric(8,2) NOT NULL CHECK (tip_amount BETWEEN 0 AND 1000),
    tolls_amount          numeric(8,2) NOT NULL CHECK (tolls_amount BETWEEN 0 AND 1000),
    improvement_surcharge numeric(8,2) NOT NULL CHECK (improvement_surcharge BETWEEN 0 AND 1000),
    congestion_surcharge  numeric(8,2)          CHECK (congestion_surcharge BETWEEN 0 AND 1000),
    airport_fee           numeric(8,2)          CHECK (airport_fee BETWEEN 0 AND 1000),
    cbd_congestion_fee    numeric(8,2)          CHECK (cbd_congestion_fee BETWEEN 0 AND 1000),
    total_amount          numeric(8,2) NOT NULL CHECK (total_amount BETWEEN 0 AND 1000),
    PRIMARY KEY (trip_id, pickup_date_id)  -- une clé primaire de table partitionnée contient la clé de partition
) PARTITION BY RANGE (pickup_date_id);
COMMENT ON TABLE fact_trip IS 'Une course de taxi jaune validée (grain : la course) ; une partition par mois';
COMMENT ON COLUMN fact_trip.trip_duration_s IS 'Durée de la course en secondes (dépose - prise en charge)';

-- Crée si besoin la partition du mois de p_month et renvoie son nom. Le job Spark l'appelle avant chaque chargement.
CREATE FUNCTION ensure_fact_trip_partition(p_month date) RETURNS text
LANGUAGE plpgsql AS $$
DECLARE
    first_day      date := date_trunc('month', p_month)::date;
    partition_name text := format('fact_trip_%s', to_char(first_day, 'YYYY_MM'));
BEGIN
    EXECUTE format('CREATE TABLE IF NOT EXISTS %I PARTITION OF fact_trip FOR VALUES FROM (%s) TO (%s)',
                   partition_name,
                   to_char(first_day, 'YYYYMMDD'),
                   to_char(first_day + interval '1 month', 'YYYYMMDD'));
    RETURN partition_name;
END;
$$;

-- Suivi des chargements. Tables techniques hors du flocon, remplies par le job Spark et lues par le tableau de bord.
CREATE TABLE etl_load_log (
    load_id       bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_month  date        NOT NULL CHECK (extract(day FROM source_month) = 1),
    source_file   text        NOT NULL,
    rows_read     bigint      NOT NULL CHECK (rows_read >= 0),
    rows_valid    bigint      NOT NULL CHECK (rows_valid >= 0),
    rows_rejected bigint      NOT NULL CHECK (rows_rejected >= 0),
    rows_loaded   bigint      NOT NULL CHECK (rows_loaded >= 0),
    started_at    timestamptz NOT NULL,
    finished_at   timestamptz NOT NULL DEFAULT now(),
    CHECK (rows_read = rows_valid + rows_rejected)
);
COMMENT ON TABLE etl_load_log IS 'Historique des chargements : un enregistrement par mois chargé et par exécution';

CREATE TABLE etl_rejection_stats (
    source_month  date        NOT NULL,
    rule_code     varchar(40) NOT NULL,
    rows_rejected bigint      NOT NULL CHECK (rows_rejected > 0),
    PRIMARY KEY (source_month, rule_code)
);
COMMENT ON TABLE etl_rejection_stats IS 'Nombre de courses rejetées par règle de validation (dernier chargement de chaque mois)';

-- Agrégats du tableau de bord (Ex 4), de 2 000 à 18 000 lignes pour l'année au lieu de 45 M. refresh_dashboard_views()
-- les rafraîchit à la fin de chaque exécution de l'Ex 2. month_id = AAAAMM (date_id / 100).
CREATE MATERIALIZED VIEW mv_daily_summary AS
SELECT f.pickup_date_id          AS date_id,
       f.payment_type_id,
       f.vendor_id,
       count(*)                  AS trips,
       sum(f.total_amount)       AS total_amount,
       sum(f.fare_amount)        AS fare_amount,
       sum(f.tip_amount)         AS tip_amount,
       sum(f.trip_distance)      AS trip_distance,
       sum(f.trip_duration_s)    AS trip_duration_s,
       sum(f.passenger_count)    AS passengers,
       count(f.passenger_count)  AS trips_with_passenger_count
FROM fact_trip f
GROUP BY f.pickup_date_id, f.payment_type_id, f.vendor_id;
CREATE UNIQUE INDEX mv_daily_summary_key ON mv_daily_summary (date_id, payment_type_id, vendor_id);

CREATE MATERIALIZED VIEW mv_hourly_profile AS
SELECT f.pickup_date_id / 100    AS month_id,
       d.day_of_week,
       t.hour,
       count(*)                  AS trips,
       sum(f.total_amount)       AS total_amount,
       sum(f.trip_distance)      AS trip_distance,
       sum(f.trip_duration_s)    AS trip_duration_s
FROM fact_trip f
JOIN dim_date d ON d.date_id = f.pickup_date_id
JOIN dim_time t ON t.time_id = f.pickup_time_id
GROUP BY f.pickup_date_id / 100, d.day_of_week, t.hour;
CREATE UNIQUE INDEX mv_hourly_profile_key ON mv_hourly_profile (month_id, day_of_week, hour);

CREATE MATERIALIZED VIEW mv_zone_monthly AS
SELECT f.pickup_date_id / 100    AS month_id,
       f.pickup_location_id,
       dl.borough_id             AS dropoff_borough_id,
       count(*)                  AS trips,
       sum(f.total_amount)       AS total_amount,
       sum(f.trip_distance)      AS trip_distance
FROM fact_trip f
JOIN dim_location dl ON dl.location_id = f.dropoff_location_id
GROUP BY f.pickup_date_id / 100, f.pickup_location_id, dl.borough_id;
CREATE UNIQUE INDEX mv_zone_monthly_key ON mv_zone_monthly (month_id, pickup_location_id, dropoff_borough_id);

CREATE FUNCTION refresh_dashboard_views() RETURNS void
LANGUAGE sql AS $$
    REFRESH MATERIALIZED VIEW mv_daily_summary;
    REFRESH MATERIALIZED VIEW mv_hourly_profile;
    REFRESH MATERIALIZED VIEW mv_zone_monthly;
$$;

COMMIT;
