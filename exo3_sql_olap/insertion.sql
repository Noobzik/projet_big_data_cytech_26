-- =============================================================================
-- Exercice 3 : Insertion des données de référence métier NYC Yellow Taxi
-- Exécuter après creation.sql
-- =============================================================================

BEGIN;

-- 1. Fournisseurs TPEP (dim_vendor)
INSERT INTO public.dim_vendor (vendor_id, vendor_name, vendor_short_name) VALUES
                                                                              (1, 'Creative Mobile Technologies, LLC',   'CMT'),
                                                                              (2, 'VeriFone Inc. / Curb Mobility, LLC',  'VTS/Curb'),
                                                                              (6, 'Myle Technologies Inc',               'Myle'),
                                                                              (7, 'Helix',                               'Helix')
    ON CONFLICT (vendor_id) DO NOTHING;

-- 2. Codes tarifaires (dim_ratecode)
INSERT INTO public.dim_ratecode (ratecode_id, ratecode_name, description) VALUES
                                                                              (1,  'Standard rate',         'Tarif standard dans New York City'),
                                                                              (2,  'JFK',                   'Forfait aéroport JFK'),
                                                                              (3,  'Newark',                'Course vers aéroport de Newark (EWR)'),
                                                                              (4,  'Nassau or Westchester', 'Course vers les comtés de Nassau ou Westchester'),
                                                                              (5,  'Negotiated fare',       'Tarif négocié'),
                                                                              (6,  'Group ride',            'Course partagée / de groupe'),
                                                                              (99, 'Null/unknown',          'Code tarifaire inconnu (filtré en branche 1)')
    ON CONFLICT (ratecode_id) DO NOTHING;

-- 3. Modes de paiement (dim_payment_type)
INSERT INTO public.dim_payment_type (payment_type_id, payment_type_name, description) VALUES
                                                                                          (0, 'Flex Fare trip', 'Course à tarif flexible (fichiers récents)'),
                                                                                          (1, 'Credit card',    'Paiement par carte bancaire'),
                                                                                          (2, 'Cash',           'Paiement en espèces'),
                                                                                          (3, 'No charge',      'Course sans frais'),
                                                                                          (4, 'Dispute',        'Course contestée'),
                                                                                          (5, 'Unknown',        'Mode de paiement inconnu'),
                                                                                          (6, 'Voided trip',    'Course annulée')
    ON CONFLICT (payment_type_id) DO NOTHING;

-- 4. Indicateur de mise en mémoire (dim_store_flag)
INSERT INTO public.dim_store_flag (flag_code, flag_label) VALUES
                                                              ('Y', 'Course enregistrée localement puis transmise (hors ligne)'),
                                                              ('N', 'Course transmise en temps réel')
    ON CONFLICT (flag_code) DO NOTHING;

-- 5. Référentiels géographiques de base (dim_borough & dim_service_zone)
INSERT INTO public.dim_borough (borough_name) VALUES
                                                  ('Manhattan'),
                                                  ('Brooklyn'),
                                                  ('Queens'),
                                                  ('Bronx'),
                                                  ('Staten Island'),
                                                  ('EWR'),
                                                  ('Unknown'),
                                                  ('N/A')
    ON CONFLICT (borough_name) DO NOTHING;

INSERT INTO public.dim_service_zone (service_zone_name) VALUES
                                                            ('Yellow Zone'),
                                                            ('Boro Zone'),
                                                            ('Airports'),
                                                            ('EWR'),
                                                            ('N/A')
    ON CONFLICT (service_zone_name) DO NOTHING;

-- Zones officielles 1 à 265 importées depuis taxi_zone_lookup.csv
CREATE TEMP TABLE stg_taxi_zone_lookup (
    location_id  INTEGER,
    borough      VARCHAR(50),
    zone_name    VARCHAR(120),
    service_zone VARCHAR(50)
) ON COMMIT DROP;

COPY stg_taxi_zone_lookup (location_id, borough, zone_name, service_zone)
    FROM '/tmp/taxi_zone_lookup.csv'
    WITH (FORMAT csv, HEADER true, ENCODING 'UTF8');

INSERT INTO public.dim_borough (borough_name)
SELECT DISTINCT COALESCE(NULLIF(TRIM(borough), ''), 'Unknown')
FROM stg_taxi_zone_lookup
    ON CONFLICT (borough_name) DO NOTHING;

INSERT INTO public.dim_service_zone (service_zone_name)
SELECT DISTINCT COALESCE(NULLIF(TRIM(service_zone), ''), 'N/A')
FROM stg_taxi_zone_lookup
    ON CONFLICT (service_zone_name) DO NOTHING;

INSERT INTO public.dim_zone (location_id, zone_name, borough_id, service_zone_id)
SELECT
    s.location_id,
    COALESCE(NULLIF(TRIM(s.zone_name), ''), 'Unknown'),
    b.borough_id,
    sz.service_zone_id
FROM stg_taxi_zone_lookup s
         JOIN public.dim_borough b
              ON b.borough_name = COALESCE(NULLIF(TRIM(s.borough), ''), 'Unknown')
         JOIN public.dim_service_zone sz
              ON sz.service_zone_name = COALESCE(NULLIF(TRIM(s.service_zone), ''), 'N/A')
    ON CONFLICT (location_id) DO UPDATE SET
        zone_name       = EXCLUDED.zone_name,
        borough_id      = EXCLUDED.borough_id,
        service_zone_id = EXCLUDED.service_zone_id;

-- 6. Flocon calendrier : années, trimestres, mois et jours (2009 -> 2027)
--    2027 est inclus pour couvrir une dépose le 01/01/2027 d'une course du 31/12/2026
INSERT INTO public.dim_year (year_id, is_leap_year)
SELECT
    y,
    ((y % 4 = 0 AND y % 100 <> 0) OR (y % 400 = 0))
FROM generate_series(2009, 2027) AS y
    ON CONFLICT (year_id) DO NOTHING;

INSERT INTO public.dim_quarter (quarter_key, year_id, quarter_number, quarter_label)
SELECT
    y * 10 + q,
    y,
    q,
    'T' || q
FROM generate_series(2009, 2027) AS y
         CROSS JOIN generate_series(1, 4) AS q
    ON CONFLICT (quarter_key) DO NOTHING;

INSERT INTO public.dim_month (month_key, quarter_key, month_number, month_name)
SELECT
    y * 100 + m,
    y * 10 + ((m - 1) / 3 + 1),
    m,
    CASE m
        WHEN 1  THEN 'Janvier'
        WHEN 2  THEN 'Février'
        WHEN 3  THEN 'Mars'
        WHEN 4  THEN 'Avril'
        WHEN 5  THEN 'Mai'
        WHEN 6  THEN 'Juin'
        WHEN 7  THEN 'Juillet'
        WHEN 8  THEN 'Août'
        WHEN 9  THEN 'Septembre'
        WHEN 10 THEN 'Octobre'
        WHEN 11 THEN 'Novembre'
        WHEN 12 THEN 'Décembre'
        END
FROM generate_series(2009, 2027) AS y
         CROSS JOIN generate_series(1, 12) AS m
    ON CONFLICT (month_key) DO NOTHING;

INSERT INTO public.dim_date (
    date_key,
    full_date,
    month_key,
    day_of_month,
    day_of_week,
    day_name,
    is_weekend
)
SELECT
    TO_CHAR(d, 'YYYYMMDD')::INTEGER,
    d::DATE,
    TO_CHAR(d, 'YYYYMM')::INTEGER,
    EXTRACT(DAY FROM d)::INTEGER,
    EXTRACT(ISODOW FROM d)::INTEGER,
    CASE EXTRACT(ISODOW FROM d)::INTEGER
        WHEN 1 THEN 'Lundi'
        WHEN 2 THEN 'Mardi'
        WHEN 3 THEN 'Mercredi'
        WHEN 4 THEN 'Jeudi'
        WHEN 5 THEN 'Vendredi'
        WHEN 6 THEN 'Samedi'
        WHEN 7 THEN 'Dimanche'
END,
    EXTRACT(ISODOW FROM d)::INTEGER IN (6, 7)
FROM generate_series(DATE '2009-01-01', DATE '2027-12-31', INTERVAL '1 day') AS d
ON CONFLICT (date_key) DO NOTHING;

-- 7. Flocon horaire : tranches de journée et minutes (00:00 -> 23:59)
INSERT INTO public.dim_day_period (day_period_id, period_name, hour_range) VALUES
                                                                               (1, 'Nuit',       '00:00 - 05:59'),
                                                                               (2, 'Matin',      '06:00 - 11:59'),
                                                                               (3, 'Après-midi', '12:00 - 17:59'),
                                                                               (4, 'Soir',       '18:00 - 23:59')
    ON CONFLICT (day_period_id) DO NOTHING;

INSERT INTO public.dim_time (
    time_key,
    hour_of_day,
    minute_of_hour,
    formatted_time,
    day_period_id
)
SELECT
    h * 100 + mi,
    h,
    mi,
    LPAD(h::TEXT, 2, '0') || ':' || LPAD(mi::TEXT, 2, '0'),
    CASE
        WHEN h BETWEEN 0 AND 5   THEN 1
        WHEN h BETWEEN 6 AND 11  THEN 2
        WHEN h BETWEEN 12 AND 17 THEN 3
        ELSE 4
        END
FROM generate_series(0, 23) AS h
         CROSS JOIN generate_series(0, 59) AS mi
    ON CONFLICT (time_key) DO NOTHING;

COMMIT;