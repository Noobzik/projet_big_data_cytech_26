-- ============================================================
-- EXO 3 - INSERTION DES DONNEES DE REFERENCE
-- Executer apres creation.sql
-- ============================================================

BEGIN;

-- ------------------------------------------------------------
-- 1. BOROUGHS
-- Les valeurs sont reprises du referentiel TLC deja charge.
-- ------------------------------------------------------------

INSERT INTO dw.dim_borough (borough_name)
SELECT DISTINCT borough
FROM dw.dim_location
WHERE borough IS NOT NULL
ON CONFLICT (borough_name) DO NOTHING;

-- ------------------------------------------------------------
-- 2. ASSOCIATION LOCATION -> BOROUGH
-- ------------------------------------------------------------

UPDATE dw.dim_location loc
SET borough_key = b.borough_key
FROM dw.dim_borough b
WHERE loc.borough = b.borough_name;

-- ------------------------------------------------------------
-- 3. VENDEURS
-- ------------------------------------------------------------

INSERT INTO dw.dim_vendor
    (vendor_key, vendor_code, vendor_name)
VALUES
    (1, 1, 'Creative Mobile Technologies'),
    (2, 2, 'Curb Mobility'),
    (3, 6, 'Myle Technologies'),
    (4, 7, 'Helix')
ON CONFLICT (vendor_code)
DO UPDATE SET vendor_name = EXCLUDED.vendor_name;

-- ------------------------------------------------------------
-- 4. TYPES DE PAIEMENT
-- ------------------------------------------------------------

INSERT INTO dw.dim_payment_type
    (payment_type_key, payment_code, payment_label)
VALUES
    (0, 0, 'Flex Fare'),
    (1, 1, 'Credit card'),
    (2, 2, 'Cash'),
    (3, 3, 'No charge'),
    (4, 4, 'Dispute'),
    (5, 5, 'Unknown'),
    (6, 6, 'Voided trip')
ON CONFLICT (payment_code)
DO UPDATE SET payment_label = EXCLUDED.payment_label;

-- ------------------------------------------------------------
-- 5. RATE CODES
-- ------------------------------------------------------------

INSERT INTO dw.dim_ratecode
    (ratecode_key, ratecode_code, ratecode_name)
VALUES
    (1, 1, 'Standard rate'),
    (2, 2, 'JFK'),
    (3, 3, 'Newark'),
    (4, 4, 'Nassau or Westchester'),
    (5, 5, 'Negotiated fare'),
    (6, 6, 'Group ride'),
    (99, 99, 'Null or unknown rate')
ON CONFLICT (ratecode_code)
DO UPDATE SET ratecode_name = EXCLUDED.ratecode_name;

-- ------------------------------------------------------------
-- 6. DIMENSION DATE
-- Conservation des dates existantes et ajout de 2026.
-- ------------------------------------------------------------

INSERT INTO dw.dim_date (
    date_key,
    full_date,
    day_of_month,
    month_number,
    month_name,
    quarter_number,
    year_number,
    day_of_week,
    day_name,
    is_weekend
)
SELECT
    TO_CHAR(d, 'YYYYMMDD')::INTEGER,
    d::DATE,
    EXTRACT(DAY FROM d)::SMALLINT,
    EXTRACT(MONTH FROM d)::SMALLINT,
    TO_CHAR(d, 'FMMonth'),
    EXTRACT(QUARTER FROM d)::SMALLINT,
    EXTRACT(YEAR FROM d)::SMALLINT,
    EXTRACT(ISODOW FROM d)::SMALLINT,
    TO_CHAR(d, 'FMDay'),
    EXTRACT(ISODOW FROM d) IN (6, 7)
FROM GENERATE_SERIES(
    DATE '2026-07-01',
    DATE '2026-09-30',
    INTERVAL '1 day'
) AS dates(d)
ON CONFLICT (date_key) DO NOTHING;

-- ------------------------------------------------------------
-- 7. DIMENSION TIME
-- 1440 minutes, de 00:00 a 23:59.
-- Ne remplit la dimension que si elle est vide.
-- ------------------------------------------------------------

INSERT INTO dw.dim_time (
    time_key,
    hour_number,
    minute_number,
    time_label
)
SELECT
    (h * 60 + m)::SMALLINT,
    h::SMALLINT,
    m::SMALLINT,
    LPAD(h::TEXT, 2, '0') || ':' || LPAD(m::TEXT, 2, '0')
FROM GENERATE_SERIES(0, 23) AS hours(h)
CROSS JOIN GENERATE_SERIES(0, 59) AS minutes(m)
WHERE NOT EXISTS (
    SELECT 1 FROM dw.dim_time
);

COMMIT;
