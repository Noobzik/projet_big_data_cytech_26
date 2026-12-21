-- ============================================================
-- EXERCICE 3 : TRANSFORMATION OLAP
-- Source : nyc_taxi_source.source.yellow_tripdata
-- Cible  : nyc_taxi_dw.dw.fact_trip
-- Modèle : flocon de neige
-- ============================================================

-- 1. Connexion SQL à la base source via postgres_fdw

CREATE EXTENSION IF NOT EXISTS postgres_fdw;

CREATE SCHEMA IF NOT EXISTS source_fdw;

CREATE SERVER IF NOT EXISTS source_server
FOREIGN DATA WRAPPER postgres_fdw
OPTIONS (
    host '/var/run/postgresql',
    port '5432',
    dbname 'nyc_taxi_source'
);

CREATE USER MAPPING IF NOT EXISTS FOR admin
SERVER source_server
OPTIONS (
    user 'admin',
    password 'admin'
);

-- Import de la table source
DROP FOREIGN TABLE IF EXISTS source_fdw.yellow_tripdata;

IMPORT FOREIGN SCHEMA source
LIMIT TO (yellow_tripdata)
FROM SERVER source_server
INTO source_fdw;


-- 2. Chargement de la table de faits

BEGIN;

-- Permet de relancer le script sans dupliquer les trajets
TRUNCATE TABLE dw.fact_trip RESTART IDENTITY;

INSERT INTO dw.fact_trip (
    pickup_date_key,
    pickup_time_key,
    dropoff_date_key,
    dropoff_time_key,
    vendor_key,
    payment_type_key,
    ratecode_key,
    pickup_location_key,
    dropoff_location_key,
    pickup_datetime,
    dropoff_datetime,
    passenger_count,
    trip_distance,
    trip_duration_min,
    fare_amount,
    extra,
    mta_tax,
    tip_amount,
    tolls_amount,
    improvement_surcharge,
    total_amount,
    congestion_surcharge,
    airport_fee,
    cbd_congestion_fee
)

SELECT
    -- Dimensions temporelles
    dp.date_key,
    tp.time_key,
    dd.date_key,
    td.time_key,

    -- Dimensions métier
    v.vendor_key,
    p.payment_type_key,
    r.ratecode_key,

    -- Localisations (flocon : localisation -> borough)
    lp.location_key,
    ld.location_key,

    -- Informations du trajet
    s.tpep_pickup_datetime,
    s.tpep_dropoff_datetime,
    s.passenger_count::numeric,
    s.trip_distance::numeric,

    -- Durée en minutes
    EXTRACT(
        EPOCH FROM (
            s.tpep_dropoff_datetime - s.tpep_pickup_datetime
        )
    ) / 60.0,

    -- Montants
    s.fare_amount::numeric,
    s.extra::numeric,
    s.mta_tax::numeric,
    s.tip_amount::numeric,
    s.tolls_amount::numeric,
    s.improvement_surcharge::numeric,
    s.total_amount::numeric,
    s.congestion_surcharge::numeric,
    s.airport_fee::numeric,
    s.cbd_congestion_fee::numeric

FROM source_fdw.yellow_tripdata s

-- Date et heure de prise en charge
LEFT JOIN dw.dim_date dp
    ON dp.full_date = s.tpep_pickup_datetime::date

LEFT JOIN dw.dim_time tp
    ON tp.hour_number = EXTRACT(HOUR FROM s.tpep_pickup_datetime)
   AND tp.minute_number = EXTRACT(MINUTE FROM s.tpep_pickup_datetime)

-- Date et heure de dépose
LEFT JOIN dw.dim_date dd
    ON dd.full_date = s.tpep_dropoff_datetime::date

LEFT JOIN dw.dim_time td
    ON td.hour_number = EXTRACT(HOUR FROM s.tpep_dropoff_datetime)
   AND td.minute_number = EXTRACT(MINUTE FROM s.tpep_dropoff_datetime)

-- Transporteur
LEFT JOIN dw.dim_vendor v
    ON v.vendor_code = s.vendor_id::integer

-- Mode de paiement
LEFT JOIN dw.dim_payment_type p
    ON p.payment_code = s.payment_type::integer

-- Tarif : 99 représente les valeurs nulles ou inconnues
LEFT JOIN dw.dim_ratecode r
    ON r.ratecode_code =
       CASE
           WHEN s.ratecode_id IN (1, 2, 3, 4, 5, 6)
               THEN s.ratecode_id::integer
           ELSE 99
       END

-- Localisation de départ
LEFT JOIN dw.dim_location lp
    ON lp.source_location_id = s.pu_location_id::integer

-- Localisation d'arrivée
LEFT JOIN dw.dim_location ld
    ON ld.source_location_id = s.do_location_id::integer;

COMMIT;


-- 3. Mise à jour des statistiques PostgreSQL

ANALYZE dw.fact_trip;


-- 4. Contrôle du chargement

SELECT
    COUNT(*) AS nombre_de_trajets,
    COUNT(pickup_date_key) AS trajets_avec_date_depart,
    COUNT(dropoff_date_key) AS trajets_avec_date_arrivee,
    COUNT(vendor_key) AS trajets_avec_vendor,
    COUNT(pickup_location_key) AS trajets_avec_localisation_depart,
    COUNT(dropoff_location_key) AS trajets_avec_localisation_arrivee
FROM dw.fact_trip;

