-- Exécution avec psql -v mois_source=2026-09-01 -f controle_chargement.sql.
-- Lecture seule, avec une vue cohérente des faits pendant tous les contrôles.
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;

SELECT CURRENT_TIMESTAMP AS controle_le, CURRENT_DATABASE() AS base, VERSION() AS version;

SELECT c.mois_source, c.lot_id, c.nombre_courses AS courses_attendues,
       COUNT(f.course_id) AS courses_chargees,
       c.nombre_courses = COUNT(f.course_id) AS effectif_conforme, c.charge_le
FROM taxi.chargement_mensuel c
LEFT JOIN taxi.fait_course f USING (mois_source)
WHERE c.mois_source = :'mois_source'::DATE
GROUP BY c.mois_source, c.lot_id, c.nombre_courses, c.charge_le;

SELECT COUNT(*) AS courses, SUM(montant_compteur) AS somme_compteur_usd,
       SUM(montant_total) AS somme_total_usd, SUM(distance_miles) AS somme_distance_miles,
       SUM(duree_secondes) AS somme_duree_secondes,
       MIN(depart) AS premier_depart, MAX(depart) AS dernier_depart,
       COUNT(*) FILTER (WHERE tarif_id = 0) AS tarifs_absents,
       COUNT(*) FILTER (WHERE tarif_id = 99) AS tarifs_code_99,
       COUNT(*) FILTER (WHERE nombre_passagers IS NULL) AS passagers_absents,
       COUNT(*) FILTER (WHERE nombre_passagers = 0) AS passagers_zero,
       COUNT(*) FILTER (WHERE transmission IS NULL) AS transmissions_absentes,
       COUNT(*) FILTER (WHERE montant_total < 0) AS totaux_negatifs,
       COUNT(*) FILTER (WHERE zone_depart_id = 0 OR zone_arrivee_id = 0) AS zones_techniques
FROM taxi.fait_course WHERE mois_source = :'mois_source'::DATE;

SELECT indicateur, COUNT(*) AS nombre_courses
FROM taxi.fait_course f
CROSS JOIN LATERAL UNNEST(f.indicateurs_qualite) AS q(indicateur)
WHERE f.mois_source = :'mois_source'::DATE
GROUP BY indicateur ORDER BY indicateur;

SELECT COUNT(*) AS erreurs_de_coherence
FROM taxi.fait_course f
WHERE f.mois_source = :'mois_source'::DATE AND (
    f.arrivee < f.depart OR f.distance_miles < 0 OR f.duree_secondes < 0
    OR f.date_depart <> f.depart::DATE OR f.date_arrivee <> f.arrivee::DATE
    OR f.heure_depart <> EXTRACT(HOUR FROM f.depart)
    OR f.duree_secondes <> EXTRACT(EPOCH FROM (f.arrivee - f.depart))
);

SELECT COUNT(*) AS references_manquantes
FROM taxi.fait_course f
LEFT JOIN taxi.dim_fournisseur v USING (fournisseur_id)
LEFT JOIN taxi.dim_tarif t USING (tarif_id)
LEFT JOIN taxi.dim_paiement p USING (paiement_id)
LEFT JOIN taxi.dim_zone zd ON zd.zone_id = f.zone_depart_id
LEFT JOIN taxi.dim_zone za ON za.zone_id = f.zone_arrivee_id
LEFT JOIN taxi.dim_jour jd ON jd.jour = f.date_depart
LEFT JOIN taxi.dim_jour ja ON ja.jour = f.date_arrivee
WHERE f.mois_source = :'mois_source'::DATE AND (
    v.fournisseur_id IS NULL OR t.tarif_id IS NULL OR p.paiement_id IS NULL
    OR zd.zone_id IS NULL OR za.zone_id IS NULL OR jd.jour IS NULL OR ja.jour IS NULL
);

SELECT COUNT(*) AS lignes_staging_restantes FROM taxi.staging_course;
COMMIT;
