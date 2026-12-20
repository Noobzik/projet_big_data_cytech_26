-- Rapprochement : chaque fichier publié doit avoir autant de faits que de lignes validées.
SELECT c.mois_source, c.nombre_courses AS courses_attendues, COUNT(f.course_id) AS courses_chargees,
       c.nombre_courses = COUNT(f.course_id) AS effectif_conforme, c.charge_le
FROM taxi.chargement_mensuel c
LEFT JOIN taxi.fait_course f USING (mois_source)
GROUP BY c.mois_source, c.nombre_courses, c.charge_le
ORDER BY c.mois_source;

-- Activité par mois réel de départ : navigation dans la hiérarchie calendaire.
SELECT m.annee, m.numero AS mois, COUNT(*) AS nombre_courses,
       SUM(f.montant_total) AS montant_total_usd,
       ROUND(AVG(f.montant_total), 2) AS prix_moyen_usd,
       ROUND(AVG(f.duree_secondes) / 60, 2) AS duree_moyenne_minutes
FROM taxi.fait_course f
JOIN taxi.dim_jour j ON j.jour = f.date_depart
JOIN taxi.dim_mois m ON m.mois = j.mois
GROUP BY m.annee, m.numero
ORDER BY m.annee, m.numero;

-- Activité par arrondissement de départ, grâce au flocon géographique.
SELECT a.nom AS arrondissement, COUNT(*) AS nombre_courses,
       SUM(f.montant_total) AS montant_total_usd
FROM taxi.fait_course f
JOIN taxi.dim_zone z ON z.zone_id = f.zone_depart_id
JOIN taxi.dim_arrondissement a ON a.arrondissement_id = z.arrondissement_id
GROUP BY a.arrondissement_id, a.nom
ORDER BY nombre_courses DESC;

-- Analyse du paiement, avec un ratio protégé contre la division par zéro.
SELECT p.libelle AS paiement, COUNT(*) AS nombre_courses,
       ROUND(AVG(f.pourboire / NULLIF(f.montant_total, 0)) * 100, 2) AS pourboire_moyen_pct
FROM taxi.fait_course f
JOIN taxi.dim_paiement p USING (paiement_id)
GROUP BY p.paiement_id, p.libelle
ORDER BY p.paiement_id;

-- Une course peut porter plusieurs indicateurs ; les effectifs ne s'additionnent pas.
SELECT indicateur, COUNT(*) AS nombre_courses
FROM taxi.fait_course f
CROSS JOIN LATERAL UNNEST(f.indicateurs_qualite) AS q(indicateur)
GROUP BY indicateur
ORDER BY nombre_courses DESC, indicateur;
