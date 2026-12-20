-- Exercice 3 : modèle en flocon, PostgreSQL 16.
-- Grain : une ligne du fichier mensuel = une course (y compris deux lignes identiques).
-- Script réexécutable sur le schéma de cette version, sans supprimer les données.
BEGIN;
CREATE SCHEMA IF NOT EXISTS taxi;

CREATE TABLE IF NOT EXISTS taxi.dim_fournisseur (
    fournisseur_id SMALLINT PRIMARY KEY,
    libelle TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS taxi.dim_tarif (
    tarif_id SMALLINT PRIMARY KEY,
    libelle TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS taxi.dim_paiement (
    paiement_id SMALLINT PRIMARY KEY,
    libelle TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS taxi.dim_transmission (
    transmission CHAR(1) PRIMARY KEY CHECK (transmission IN ('Y', 'N')),
    libelle TEXT NOT NULL UNIQUE
);

-- Hiérarchie géographique : zone -> arrondissement et catégorie de service.
CREATE TABLE IF NOT EXISTS taxi.dim_arrondissement (
    arrondissement_id SMALLINT PRIMARY KEY,
    nom TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS taxi.dim_service (
    service_id SMALLINT PRIMARY KEY,
    libelle TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS taxi.dim_zone (
    zone_id SMALLINT PRIMARY KEY CHECK (zone_id BETWEEN 0 AND 265),
    nom TEXT NOT NULL,
    arrondissement_id SMALLINT NOT NULL REFERENCES taxi.dim_arrondissement,
    service_id SMALLINT NOT NULL REFERENCES taxi.dim_service
);

-- Hiérarchie calendaire : jour -> mois -> année.
-- Les dates réelles de départ ET d'arrivée sont utilisées, même hors du mois source.
CREATE TABLE IF NOT EXISTS taxi.dim_annee (
    annee SMALLINT PRIMARY KEY CHECK (annee BETWEEN 1 AND 9999)
);
CREATE TABLE IF NOT EXISTS taxi.dim_mois (
    mois DATE PRIMARY KEY CHECK (EXTRACT(DAY FROM mois) = 1),
    annee SMALLINT NOT NULL REFERENCES taxi.dim_annee,
    numero SMALLINT NOT NULL CHECK (numero BETWEEN 1 AND 12),
    CHECK (annee = EXTRACT(YEAR FROM mois) AND numero = EXTRACT(MONTH FROM mois)),
    UNIQUE (annee, numero)
);
CREATE TABLE IF NOT EXISTS taxi.dim_jour (
    jour DATE PRIMARY KEY,
    mois DATE NOT NULL REFERENCES taxi.dim_mois,
    jour_mois SMALLINT NOT NULL CHECK (jour_mois BETWEEN 1 AND 31),
    jour_semaine SMALLINT NOT NULL CHECK (jour_semaine BETWEEN 1 AND 7),
    CHECK (jour_mois = EXTRACT(DAY FROM jour)),
    CHECK (jour_semaine = EXTRACT(ISODOW FROM jour)),
    CHECK (mois = DATE_TRUNC('month', jour::TIMESTAMP)::DATE)
);

-- Traçabilité : dernier chargement validé de chaque fichier mensuel.
CREATE TABLE IF NOT EXISTS taxi.chargement_mensuel (
    mois_source DATE PRIMARY KEY CHECK (EXTRACT(DAY FROM mois_source) = 1),
    lot_id VARCHAR(36) NOT NULL UNIQUE,
    chemin_source TEXT NOT NULL,
    nombre_courses BIGINT NOT NULL CHECK (nombre_courses > 0),
    charge_le TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS taxi.fait_course (
    course_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    mois_source DATE NOT NULL REFERENCES taxi.chargement_mensuel,
    ligne_source BIGINT NOT NULL CHECK (ligne_source >= 0),
    fournisseur_id SMALLINT NOT NULL REFERENCES taxi.dim_fournisseur,
    tarif_id SMALLINT NOT NULL REFERENCES taxi.dim_tarif,
    paiement_id SMALLINT NOT NULL REFERENCES taxi.dim_paiement,
    transmission CHAR(1) REFERENCES taxi.dim_transmission,
    zone_depart_id SMALLINT NOT NULL REFERENCES taxi.dim_zone,
    zone_arrivee_id SMALLINT NOT NULL REFERENCES taxi.dim_zone,
    date_depart DATE NOT NULL REFERENCES taxi.dim_jour,
    date_arrivee DATE NOT NULL REFERENCES taxi.dim_jour,
    -- Horaires locaux TLC ; aucune conversion implicite vers un autre fuseau.
    depart TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    arrivee TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    heure_depart SMALLINT NOT NULL CHECK (heure_depart BETWEEN 0 AND 23),
    nombre_passagers INTEGER CHECK (nombre_passagers >= 0),
    distance_miles NUMERIC(18,6) NOT NULL CHECK (distance_miles >= 0),
    duree_secondes NUMERIC(18,6) NOT NULL CHECK (duree_secondes >= 0),
    -- Les montants négatifs sont conservés, comme dans la branche RustFS.
    montant_compteur NUMERIC(18,2) NOT NULL,
    supplement NUMERIC(18,2),
    taxe_mta NUMERIC(18,2),
    pourboire NUMERIC(18,2),
    peages NUMERIC(18,2),
    supplement_amelioration NUMERIC(18,2),
    montant_total NUMERIC(18,2) NOT NULL,
    supplement_congestion NUMERIC(18,2),
    frais_aeroport NUMERIC(18,2),
    frais_congestion_cbd NUMERIC(18,2),
    source_demande TEXT,
    indicateurs_qualite TEXT[] NOT NULL,
    UNIQUE (mois_source, ligne_source),
    CHECK (arrivee >= depart),
    CHECK (date_depart = depart::DATE AND date_arrivee = arrivee::DATE),
    CHECK (heure_depart = EXTRACT(HOUR FROM depart)),
    CHECK (duree_secondes = EXTRACT(EPOCH FROM (arrivee - depart)))
);

CREATE INDEX IF NOT EXISTS fait_course_date_depart_idx ON taxi.fait_course (date_depart);
CREATE INDEX IF NOT EXISTS fait_course_zone_depart_idx ON taxi.fait_course (zone_depart_id);
CREATE INDEX IF NOT EXISTS fait_course_zone_arrivee_idx ON taxi.fait_course (zone_arrivee_id);

-- Le staging reprend les types et NOT NULL des faits, sans leurs FK/PK.
-- Plusieurs copies d'une même ligne sont admises en cas de retry d'une tâche Spark.
CREATE TABLE IF NOT EXISTS taxi.staging_course (
    lot_id VARCHAR(36) NOT NULL,
    LIKE taxi.fait_course
);
ALTER TABLE taxi.staging_course DROP COLUMN IF EXISTS course_id;
CREATE INDEX IF NOT EXISTS staging_course_lot_idx ON taxi.staging_course (lot_id);

COMMENT ON TABLE taxi.fait_course IS
    'Une ligne source par course ; remplacement transactionnel par mois de publication.';
COMMENT ON COLUMN taxi.fait_course.tarif_id IS
    '0 = NULL source (convention équipe) ; 99 = code TLC inconnu, conservé distinctement.';
COMMENT ON COLUMN taxi.fait_course.zone_depart_id IS
    '0 = code absent ou invalide ; 264 et 265 restent des codes TLC distincts.';
COMMENT ON COLUMN taxi.fait_course.mois_source IS
    'Mois du fichier publié, distinct du mois réel de départ de la course.';
COMMIT;
