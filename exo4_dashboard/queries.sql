-- Requêtes de l'exercice 4, utilisées par Streamlit et testables avec psql.
-- Variables psql : date_debut et date_fin (AAAAMMJJ, incluses),
-- arrondissement_id (0 = tous, sinon ID du lieu de prise en charge).

-- name: bounds
SELECT MIN(d.date_complete) AS debut, MAX(d.date_complete) AS fin
FROM dim_date d
WHERE EXISTS (SELECT 1 FROM fait_course f WHERE f.date_id = d.date_id);

-- name: boroughs
SELECT arrondissement_id, nom
FROM dim_arrondissement
ORDER BY nom;

-- name: kpis
SELECT
    COUNT(*) AS nombre_courses,
    COALESCE(SUM(f.total_amount), 0) AS montant_total,
    COALESCE(AVG(f.total_amount), 0) AS prix_moyen,
    COALESCE(AVG(f.trip_distance), 0) AS distance_moyenne
FROM fait_course f
JOIN dim_zone z ON f.pu_location_id = z.location_id
WHERE f.date_id BETWEEN :date_debut AND :date_fin
  AND (:arrondissement_id = 0 OR z.arrondissement_id = :arrondissement_id);

-- name: hourly
SELECT EXTRACT(HOUR FROM f.pickup_datetime)::int AS heure,
       COUNT(*) AS nombre_courses
FROM fait_course f
JOIN dim_zone z ON f.pu_location_id = z.location_id
WHERE f.date_id BETWEEN :date_debut AND :date_fin
  AND (:arrondissement_id = 0 OR z.arrondissement_id = :arrondissement_id)
GROUP BY heure
ORDER BY heure;

-- name: geography
SELECT a.nom AS arrondissement, COUNT(*) AS nombre_courses
FROM fait_course f
JOIN dim_zone z ON f.pu_location_id = z.location_id
JOIN dim_arrondissement a ON z.arrondissement_id = a.arrondissement_id
WHERE f.date_id BETWEEN :date_debut AND :date_fin
  AND (:arrondissement_id = 0 OR z.arrondissement_id = :arrondissement_id)
GROUP BY a.nom
ORDER BY nombre_courses DESC, a.nom;

-- name: daily
SELECT d.date_complete AS jour, SUM(f.total_amount) AS montant_total,
       COUNT(*) AS nombre_courses
FROM fait_course f
JOIN dim_zone z ON f.pu_location_id = z.location_id
JOIN dim_date d ON f.date_id = d.date_id
WHERE f.date_id BETWEEN :date_debut AND :date_fin
  AND (:arrondissement_id = 0 OR z.arrondissement_id = :arrondissement_id)
GROUP BY d.date_complete
ORDER BY jour;

-- name: payments
SELECT p.libelle AS moyen_paiement, COUNT(*) AS nombre_courses,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pourcentage
FROM fait_course f
JOIN dim_zone z ON f.pu_location_id = z.location_id
JOIN dim_type_paiement p ON f.payment_type_id = p.payment_type_id
WHERE f.date_id BETWEEN :date_debut AND :date_fin
  AND (:arrondissement_id = 0 OR z.arrondissement_id = :arrondissement_id)
GROUP BY p.libelle
ORDER BY nombre_courses DESC, p.libelle;
