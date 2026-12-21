# Exercice 4 : tableau de bord

Application Streamlit branchée sur le Data Warehouse. Toutes les agrégations sont faites par PostgreSQL : le dashboard ne charge pas les millions de courses.

Filtres : mois et arrondissement de départ.

On y voit les chiffres clés, les courses par jour, les heures de pointe, les modes de paiement, le top 10 des zones de départ, et un tableau par arrondissement.

## Lancer

Le job de l'exercice 2 doit avoir rempli `fact_trip`.

```bash
pip install -r requirements.txt
streamlit run app.py
```

Par défaut la connexion est `postgresql+psycopg2://bigdata:bigdata123@localhost:5432/nyc_dwh`. On peut la changer avec `DWH_URL`.

Captures : `reports/figures/dashboard_1.png` et `dashboard_2.png`.
