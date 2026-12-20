-- Exécuté par EntrepotPostgres dans une transaction déjà ouverte.
-- lot_a_publier contient les courses transformées et déduplique seulement les retries JDBC.
CREATE TEMP TABLE jours_a_charger ON COMMIT DROP AS
    SELECT date_depart AS jour FROM lot_a_publier
    UNION SELECT date_arrivee FROM lot_a_publier
    UNION SELECT mois_source FROM lot_a_publier;

INSERT INTO taxi.dim_annee (annee)
SELECT DISTINCT EXTRACT(YEAR FROM jour)::SMALLINT FROM jours_a_charger
ON CONFLICT DO NOTHING;

INSERT INTO taxi.dim_mois (mois, annee, numero)
SELECT DISTINCT DATE_TRUNC('month', jour::TIMESTAMP)::DATE,
       EXTRACT(YEAR FROM jour)::SMALLINT, EXTRACT(MONTH FROM jour)::SMALLINT
FROM jours_a_charger
ON CONFLICT DO NOTHING;

INSERT INTO taxi.dim_jour (jour, mois, jour_mois, jour_semaine)
SELECT jour, DATE_TRUNC('month', jour::TIMESTAMP)::DATE,
       EXTRACT(DAY FROM jour)::SMALLINT, EXTRACT(ISODOW FROM jour)::SMALLINT
FROM jours_a_charger
ON CONFLICT DO NOTHING;

-- Le mois de publication est la partition logique de remplacement, pas le mois de départ.
DELETE FROM taxi.fait_course
WHERE mois_source = (SELECT MIN(mois_source) FROM lot_a_publier);

INSERT INTO taxi.fait_course (
    mois_source, ligne_source, fournisseur_id, tarif_id, paiement_id, transmission,
    zone_depart_id, zone_arrivee_id, date_depart, date_arrivee, depart, arrivee,
    heure_depart, nombre_passagers, distance_miles, duree_secondes,
    montant_compteur, supplement, taxe_mta, pourboire, peages, supplement_amelioration,
    montant_total, supplement_congestion, frais_aeroport, frais_congestion_cbd,
    source_demande, indicateurs_qualite
)
SELECT mois_source, ligne_source, fournisseur_id, tarif_id, paiement_id, transmission,
       zone_depart_id, zone_arrivee_id, date_depart, date_arrivee, depart, arrivee,
       heure_depart, nombre_passagers, distance_miles, duree_secondes,
       montant_compteur, supplement, taxe_mta, pourboire, peages, supplement_amelioration,
       montant_total, supplement_congestion, frais_aeroport, frais_congestion_cbd,
       source_demande, indicateurs_qualite
FROM lot_a_publier;
