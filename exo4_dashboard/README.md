# Exercice 4 — NYC Taxi Analytics (Streamlit)

Projet Python géré avec **uv** (obligatoire). L'application est **connectée directement au Data Warehouse PostgreSQL** (`nyc_dwh`, modèle en flocon de l'exercice 3). C'est aussi le point d'entrée unique du projet : elle regroupe la Business Intelligence, le modèle de prix de l'exercice 5 et une présentation du pipeline Data Engineering.

## Lancement
```bash
docker compose up -d rustfs postgres   # depuis la racine du projet
uv sync
uv run streamlit run src/dashboard/app.py
```
Ouvrir ensuite http://localhost:8501.

- Connexion au Data Warehouse : variable `DWH_URL`. Par défaut : `postgresql+psycopg://dwh:dwh@localhost:5433/nyc_dwh`.
- Les pages Machine Learning ont besoin du modèle entraîné : lancer `uv run taxi-train` dans `exo5_ml_prediction_service` au préalable.
- Les pages Performance du modèle et Architecture lisent aussi RustFS (paramètres de `taxi_fare.config`).

## Pages
La barre latérale regroupe la navigation en trois sections. Les filtres globaux (période, arrondissement de départ, semaine ou week-end) s'appliquent à toutes les pages de business intelligence.

**Business Intelligence**
- **Vue d'ensemble** : 5 indicateurs (courses, chiffre d'affaires, prix moyen, distance moyenne, pourboire). Quand un mois est choisi, chaque indicateur affiche son évolution par rapport au mois précédent. Viennent ensuite l'activité quotidienne, les constats clés (heure de pointe, effet aéroport, congestion, tous calculés sur la sélection), le top des zones, les moyens de paiement et le rythme horaire.
- **Activité** : courses par jour avec moyenne mobile sur 7 jours, semaine type, heatmap jour × heure et sa lecture.
- **Géographie** : carte sombre des zones de départ (taille = nombre de courses, couleur = prix moyen), top 10 des zones, top 10 des trajets, arrondissements (chemin `fact_trip → dim_location → dim_borough`, la branche « flocon »).
- **Prix et paiements** : médiane, 9ᵉ décile, prix au mile, distribution des prix, prix selon l'heure et selon l'arrondissement.
- **Trafic** : vitesse moyenne heure par heure, par moment de la journée et en heatmap jour × heure.

**Machine Learning** (pages fournies par le paquet `taxi_fare` de l'exercice 5)
- **Simulateur tarifaire** et **Performance du modèle** : voir le README de l'exercice 5.

**Data Engineering**
- **Architecture** : le pipeline NYC TLC → RustFS → Spark → PostgreSQL → Streamlit, avec les chiffres lus en direct (fichiers et tailles dans RustFS, lignes et taille de `fact_trip`), le rôle de chaque exercice et le schéma du modèle en flocon.
- **Qualité des données** : courses brutes, validées et rejetées par fichier ; contrôles de cohérence (mêmes lignes dans `nyc_clean/` et `fact_trip`, dates dans le mois) ; les règles du contrat de données Spark ; les contraintes PostgreSQL lues dans `pg_constraint`.

Chaque graphique a un bloc « Données détaillées » qui affiche le tableau correspondant. Les requêtes SQL sont regroupées dans `src/dashboard/queries.py`. Leurs résultats sont mis en cache 10 minutes.

## Organisation
```
src/dashboard/
├── app.py          # navigation multipage (st.navigation)
├── filters.py      # connexion, cache, filtres globaux de la barre latérale
├── queries.py      # requêtes SQL sur le Data Warehouse
├── bi.py           # pages Business Intelligence
└── engineering.py  # pages Architecture et Qualité des données
```
L'identité visuelle (palette, typographies, composants, gabarit Plotly, icônes SVG) vient du paquet partagé `../ui_kit`, déclaré comme dépendance locale dans `pyproject.toml`.

La carte utilise `references/taxi_zone_centroids.csv` : un point intérieur à chaque zone de taxi, calculé une fois pour toutes à partir du shapefile officiel NYC TLC (`taxi_zones.zip`, projection EPSG:2263 convertie en latitude/longitude). Le fond de carte (Carto) ne demande pas de clé d'API.

Captures d'écran : `reports/figures/dashboard_*.png` et `reports/figures/de_*.png`.
