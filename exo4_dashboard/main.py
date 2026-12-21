import pandas as pd
import matplotlib.pyplot as plt
from sqlalchemy import create_engine

engine = create_engine("postgresql+psycopg2://admin:admin@localhost:5432/nyc_taxi_dw")

def query(sql: str) -> pd.DataFrame:
    return pd.read_sql(sql, engine)

# 1. Contrôle de base
print(query("SELECT count(*) AS trajets FROM dw.fact_trip"))

# 2. Trajets et pourboire moyen par heure de prise en charge
par_heure = query("""
    SELECT t.hour_number AS heure,
           count(*)                       AS trajets,
           round(avg(f.tip_amount), 2)    AS pourboire_moyen,
           round(avg(f.trip_distance), 2) AS distance_moyenne
    FROM dw.fact_trip f
    JOIN dw.dim_time t ON t.time_key = f.pickup_time_key
    GROUP BY t.hour_number
    ORDER BY t.hour_number
""")
print(par_heure)

# 3. Chiffre d'affaires par type de paiement
par_paiement = query("""
    SELECT p.payment_label,
           count(*)                    AS trajets,
           round(sum(f.total_amount))  AS chiffre_affaires
    FROM dw.fact_trip f
    JOIN dw.dim_payment_type p ON p.payment_type_key = f.payment_type_key
    GROUP BY p.payment_label
    ORDER BY chiffre_affaires DESC
""")
print(par_paiement)

# 4. Départs par borough (nécessite dim_location chargée : étape 4)
par_borough = query("""
    SELECT b.borough_name,
           count(*)                    AS trajets,
           round(avg(f.total_amount), 2) AS montant_moyen
    FROM dw.fact_trip f
    JOIN dw.dim_location l ON l.location_key = f.pickup_location_key
    JOIN dw.dim_borough  b ON b.borough_key  = l.borough_key
    GROUP BY b.borough_name
    ORDER BY trajets DESC
""")
print(par_borough)

# Graphique
par_heure.plot(x="heure", y="trajets", kind="bar", legend=False,
               title="Trajets par heure de prise en charge")
plt.tight_layout()
plt.savefig("trajets_par_heure.png")