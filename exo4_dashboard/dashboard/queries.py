"""Requêtes SQL du tableau de bord sur le Data Warehouse de l'Ex 3.

Les graphiques lisent les vues matérialisées (``mv_daily_summary``,
``mv_hourly_profile``, ``mv_zone_monthly``), recalculées par l'Ex 2 à la fin
de chaque chargement, plutôt que les dizaines de millions de lignes de
``fact_trip``. Chaque requête ne parcourt que quelques milliers de lignes.
Les jointures vers les dimensions du flocon (zone, arrondissement, date,
paiement, fournisseur) donnent les libellés.

Les sommes sont converties en ``float8`` ou ``bigint`` pour que pandas
reçoive des nombres, pas des objets ``Decimal``.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Period:
    """Période choisie dans le tableau de bord, en mois entiers.

    Parameters
    ----------
    first_month : int
        Premier mois inclus, au format AAAAMM.
    last_month : int
        Dernier mois inclus, au format AAAAMM.
    """

    first_month: int
    last_month: int

    @property
    def params(self):
        """Paramètres nommés des requêtes.

        Returns
        -------
        dict
            Bornes en mois (AAAAMM) et en jours (AAAAMMJJ, clés de
            ``dim_date``).
        """
        return {
            "first_month": self.first_month,
            "last_month": self.last_month,
            "first_day": self.first_month * 100 + 1,
            "last_day": self.last_month * 100 + 31,
        }


AVAILABLE_MONTHS = """
SELECT DISTINCT date_id / 100 AS month_id
FROM mv_daily_summary
ORDER BY month_id
"""

KPIS = """
SELECT sum(trips)::bigint                      AS trips,
       sum(total_amount)::float8               AS total_amount,
       sum(trip_distance)::float8              AS trip_distance,
       sum(trip_duration_s)::float8            AS trip_duration_s,
       (sum(tip_amount) FILTER (WHERE payment_type_id = 1)
        / nullif(sum(fare_amount) FILTER (WHERE payment_type_id = 1), 0)
       )::float8                               AS card_tip_rate
FROM mv_daily_summary
WHERE date_id BETWEEN :first_day AND :last_day
"""

DAILY = """
SELECT d.full_date,
       sum(s.trips)::bigint                    AS trips,
       sum(s.total_amount)::float8             AS total_amount
FROM mv_daily_summary s
JOIN dim_date d ON d.date_id = s.date_id
WHERE s.date_id BETWEEN :first_day AND :last_day
GROUP BY d.full_date
ORDER BY d.full_date
"""

MONTHLY = """
SELECT s.date_id / 100                         AS month_id,
       sum(s.trips)::bigint                    AS trips,
       (sum(s.total_amount) / sum(s.trips))::float8   AS average_total,
       (sum(s.trip_distance) / sum(s.trips))::float8  AS average_distance
FROM mv_daily_summary s
WHERE s.date_id BETWEEN :first_day AND :last_day
GROUP BY s.date_id / 100
ORDER BY month_id
"""

HOURLY = """
SELECT h.day_of_week,
       h.hour,
       sum(h.trips)::bigint                    AS trips,
       sum(h.trip_distance)::float8            AS trip_distance,
       sum(h.trip_duration_s)::float8          AS trip_duration_s
FROM mv_hourly_profile h
WHERE h.month_id BETWEEN :first_month AND :last_month
GROUP BY h.day_of_week, h.hour
"""

DAYS_PER_WEEKDAY = """
SELECT d.day_of_week,
       count(*)::int                           AS days
FROM dim_date d
WHERE d.date_id BETWEEN :first_day AND :last_day
GROUP BY d.day_of_week
"""

TOP_PICKUP_ZONES = """
SELECT l.location_id,
       l.zone_name,
       b.borough_name,
       sum(z.trips)::bigint                    AS trips,
       sum(z.total_amount)::float8             AS total_amount
FROM mv_zone_monthly z
JOIN dim_location l ON l.location_id = z.pickup_location_id
JOIN dim_borough b ON b.borough_id = l.borough_id
WHERE z.month_id BETWEEN :first_month AND :last_month
GROUP BY l.location_id, l.zone_name, b.borough_name
ORDER BY trips DESC
LIMIT 15
"""

BOROUGH_FLOWS = """
SELECT bp.borough_name                         AS pickup_borough,
       bd.borough_name                         AS dropoff_borough,
       sum(z.trips)::bigint                    AS trips
FROM mv_zone_monthly z
JOIN dim_location lp ON lp.location_id = z.pickup_location_id
JOIN dim_borough bp ON bp.borough_id = lp.borough_id
JOIN dim_borough bd ON bd.borough_id = z.dropoff_borough_id
WHERE z.month_id BETWEEN :first_month AND :last_month
GROUP BY bp.borough_name, bd.borough_name
"""

PAYMENTS = """
SELECT p.payment_type_label                    AS payment_type,
       sum(s.trips)::bigint                    AS trips,
       (sum(s.total_amount) / sum(s.trips))::float8   AS average_total,
       (sum(s.tip_amount) / nullif(sum(s.fare_amount), 0))::float8
                                               AS tip_rate
FROM mv_daily_summary s
JOIN dim_payment_type p ON p.payment_type_id = s.payment_type_id
WHERE s.date_id BETWEEN :first_day AND :last_day
GROUP BY p.payment_type_label
ORDER BY trips DESC
"""

VENDORS = """
SELECT v.vendor_name                           AS vendor,
       sum(s.trips)::bigint                    AS trips,
       (sum(s.total_amount) / sum(s.trips))::float8   AS average_total
FROM mv_daily_summary s
JOIN dim_vendor v ON v.vendor_id = s.vendor_id
WHERE s.date_id BETWEEN :first_day AND :last_day
GROUP BY v.vendor_name
ORDER BY trips DESC
"""

LOADS = """
SELECT DISTINCT ON (l.source_month)
       to_char(l.source_month, 'YYYYMM')::int  AS month_id,
       l.rows_read,
       l.rows_valid,
       l.rows_rejected,
       l.rows_loaded,
       l.finished_at
FROM etl_load_log l
WHERE to_char(l.source_month, 'YYYYMM')::int
      BETWEEN :first_month AND :last_month
ORDER BY l.source_month, l.finished_at DESC
"""

REJECTIONS = """
SELECT to_char(r.source_month, 'YYYYMM')::int  AS month_id,
       r.rule_code,
       r.rows_rejected
FROM etl_rejection_stats r
WHERE to_char(r.source_month, 'YYYYMM')::int
      BETWEEN :first_month AND :last_month
"""

RULE_LABELS = {
    "vendor_invalide": "Fournisseur hors contrat",
    "date_manquante": "Date manquante",
    "hors_mois_fichier": "Prise en charge hors du mois",
    "duree_negative_ou_nulle": "Durée négative ou nulle",
    "duree_excessive": "Durée de plus de 6 h",
    "passagers_invalide": "Passagers hors de 0 à 9",
    "distance_invalide": "Distance absente ou hors bornes",
    "vitesse_impossible": "Vitesse de plus de 100 mph",
    "ratecode_invalide": "Code tarifaire hors contrat",
    "store_and_fwd_invalide": "Indicateur store_and_fwd invalide",
    "zone_invalide": "Zone hors de 1 à 265",
    "paiement_invalide": "Paiement hors contrat",
    "montant_manquant": "Montant obligatoire manquant",
    "montant_negatif": "Montant négatif",
    "montant_excessif": "Montant de plus de 1 000 $",
    "source_demande_invalide": "Source de la demande invalide",
}
"""Libellés des 16 règles de validation de l'Ex 2 (``Validation.scala``)."""
