-- Exercice 3 : modèle en flocon du Data Warehouse des courses Yellow Taxi (NYC TLC).
-- Les valeurs autorisées reprennent le "Data Dictionary – Yellow Taxi Trip Records".
-- Le script peut être rejoué : les tables déjà présentes sont conservées.
-- Qui remplit quoi : insertion.sql remplit les dimensions de référence (vendeur, tarif,
-- paiement, arrondissement, zone de service, zone). Le job Spark de l'exercice 2 remplit
-- dim_date (dates des courses chargées) puis fait_course. Aucune table n'est remplie par les deux.

-- Dimensions simples, une par code du dictionnaire de données (remplies par insertion.sql)
CREATE TABLE IF NOT EXISTS dim_vendeur (
    vendor_id SMALLINT PRIMARY KEY,
    nom       VARCHAR(50) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS dim_code_tarif (
    rate_code_id SMALLINT PRIMARY KEY,
    libelle      VARCHAR(50) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS dim_type_paiement (
    payment_type_id SMALLINT PRIMARY KEY,
    libelle         VARCHAR(50) NOT NULL UNIQUE
);

-- Branches du flocon : une zone appartient à un arrondissement et à une zone de service
-- (les trois tables sont remplies par insertion.sql, depuis taxi_zone_lookup.csv)
CREATE TABLE IF NOT EXISTS dim_arrondissement (
    arrondissement_id SMALLINT PRIMARY KEY,
    nom               VARCHAR(30) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS dim_zone_service (
    zone_service_id SMALLINT PRIMARY KEY,
    nom             VARCHAR(30) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS dim_zone (
    location_id       SMALLINT PRIMARY KEY CHECK (location_id BETWEEN 1 AND 265),
    nom               VARCHAR(100) NOT NULL,
    arrondissement_id SMALLINT NOT NULL REFERENCES dim_arrondissement,
    zone_service_id   SMALLINT NOT NULL REFERENCES dim_zone_service
);

-- Dimension temps : remplie par le job Spark (exercice 2), une ligne par jour où une course a lieu
CREATE TABLE IF NOT EXISTS dim_date (
    date_id       INTEGER PRIMARY KEY, -- AAAAMMJJ
    date_complete DATE NOT NULL UNIQUE,
    annee         SMALLINT NOT NULL,
    trimestre     SMALLINT NOT NULL CHECK (trimestre BETWEEN 1 AND 4),
    mois          SMALLINT NOT NULL CHECK (mois BETWEEN 1 AND 12),
    jour          SMALLINT NOT NULL CHECK (jour BETWEEN 1 AND 31),
    jour_semaine  SMALLINT NOT NULL CHECK (jour_semaine BETWEEN 1 AND 7), -- 1 = lundi
    est_weekend   BOOLEAN NOT NULL
);

-- Table de faits : une ligne par course conforme au contrat (remplie par le job Spark, exercice 2)
CREATE TABLE IF NOT EXISTS fait_course (
    course_id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    vendor_id             SMALLINT NOT NULL REFERENCES dim_vendeur,
    date_id               INTEGER NOT NULL REFERENCES dim_date, -- date de prise en charge
    pu_location_id        SMALLINT NOT NULL REFERENCES dim_zone,
    do_location_id        SMALLINT NOT NULL REFERENCES dim_zone,
    rate_code_id          SMALLINT NOT NULL REFERENCES dim_code_tarif,
    payment_type_id       SMALLINT NOT NULL REFERENCES dim_type_paiement,
    pickup_datetime       TIMESTAMP NOT NULL,
    dropoff_datetime      TIMESTAMP NOT NULL,
    store_and_fwd         BOOLEAN NOT NULL,
    passenger_count       SMALLINT NOT NULL CHECK (passenger_count >= 1),
    trip_distance         NUMERIC(10, 2) NOT NULL CHECK (trip_distance > 0),
    duree_minutes         NUMERIC(10, 2) NOT NULL CHECK (duree_minutes >= 0),
    fare_amount           NUMERIC(10, 2) NOT NULL CHECK (fare_amount >= 0),
    extra                 NUMERIC(10, 2) NOT NULL CHECK (extra >= 0),
    mta_tax               NUMERIC(10, 2) NOT NULL CHECK (mta_tax IN (0, 0.5)),
    tip_amount            NUMERIC(10, 2) NOT NULL CHECK (tip_amount >= 0),
    tolls_amount          NUMERIC(10, 2) NOT NULL CHECK (tolls_amount >= 0),
    improvement_surcharge NUMERIC(10, 2) NOT NULL CHECK (improvement_surcharge IN (0, 0.3, 1)),
    congestion_surcharge  NUMERIC(10, 2) NOT NULL CHECK (congestion_surcharge >= 0),
    airport_fee           NUMERIC(10, 2) NOT NULL CHECK (airport_fee IN (0, 1.25, 1.75)),
    cbd_congestion_fee    NUMERIC(10, 2) NOT NULL DEFAULT 0 CHECK (cbd_congestion_fee >= 0),
    total_amount          NUMERIC(10, 2) NOT NULL CHECK (total_amount >= 0),
    CHECK (dropoff_datetime > pickup_datetime)
);

-- Index sur les clés étrangères les plus utilisées pour l'analyse
CREATE INDEX IF NOT EXISTS idx_fait_course_date ON fait_course (date_id);
CREATE INDEX IF NOT EXISTS idx_fait_course_pu ON fait_course (pu_location_id);
CREATE INDEX IF NOT EXISTS idx_fait_course_do ON fait_course (do_location_id);
