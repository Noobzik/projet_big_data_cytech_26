# Exercice 4 : dashboard

Tableau de bord Streamlit branché sur le Data Warehouse PostgreSQL (tables de l'exo 3, remplies par l'exo 2). Il ne fait que lire la base.

## Prérequis

- [uv](https://docs.astral.sh/uv/) (`winget install astral-sh.uv` sous Windows)
- PostgreSQL lancé (`docker compose up -d` à la racine du repo) et au moins un mois chargé par l'exo 2 (`sbt "run ingest 2024 1"` dans `exo2_data_ingestion/`)
- Internet pour le fond de carte uniquement (les contours des zones sont dans `assets/`)

## Lancement

Depuis `exo4_dashboard/` :

```
uv sync                          # crée .venv et installe les dépendances de uv.lock
uv run streamlit run app.py      # ouvre le dashboard sur http://localhost:8501
uv run pytest                    # tests unitaires (sans base de données)
uv run flake8 app.py src tests   # PEP 8
```

Si la page d'estimation de l'exo 5 tourne déjà sur le port 8501 : `uv run streamlit run app.py --server.port 8502`.

La connexion par défaut est celle du `docker-compose.yml` (`localhost:5432`, base `nyc_taxi_dw`, `postgres` / `postgres`). Elle peut être changée avec les variables d'environnement `DW_HOST`, `DW_PORT`, `DW_NAME`, `DW_USER` et `DW_PASSWORD`.

## Contenu

Une rangée de filtres en haut s'applique à tous les onglets : période, arrondissement de prise en charge, type de paiement, vendeur, et le mois des vues horaires.

| Onglet | Ce qu'il montre | Table lue |
|---|---|---|
| Overview | indicateurs clés (courses, chiffre d'affaires net, prix moyen, distance, durée, part des annulations), courses par jour, chiffre d'affaires par mois | `agg_trip_daily` |
| Map | carte des 263 zones colorée par nombre de courses, prix moyen ou distance moyenne ; zones les plus fréquentées ; comparaison des arrondissements | `agg_trip_daily` |
| City rhythm | courses par jour de la semaine ; heatmap jour x heure ; vitesse moyenne par heure | `agg_trip_daily`, `fact_trip` (1 mois) |
| Payments & tips | part de chaque type de paiement, lignes d'annulation par type, taux de pourboire par carte (par arrondissement et par heure) | `agg_trip_daily`, `fact_trip` (1 mois) |
| Airports & routes | prises en charge à JFK, LaGuardia et Newark ; prix moyen par code tarifaire ; trajets origine → destination les plus fréquents | `agg_trip_daily`, `fact_trip` (1 mois) |
| Data loads | historique des chargements mensuels de l'exo 2 : lignes chargées et rejetées par mois | `etl_load` |

Chaque graphique a un tableau dépliable avec les chiffres affichés.

## Choix

**Lecture de `agg_trip_daily` d'abord.** Cette table de l'exo 3 a été faite pour le dashboard : 63 fois moins de lignes que `fact_trip` (mesuré par l'exo 3). Sur l'année 2024, les vues agrégées répondent en moins de 0,2 s.

**Vues horaires et trajets sur un mois de `fact_trip`.** L'heure de la course et la zone de dépose ne sont pas dans `agg_trip_daily`. Plutôt que de modifier le schéma de l'exo 3, ces vues lisent `fact_trip` pour **un mois choisi** (filtre « Month »), ce que l'index BRIN sur la date rend rapide : environ 2 à 3 s par mois, puis 10 min de cache. Ajouter une table `agg_trip_hourly` à l'exo 3 rendrait ces vues instantanées sur toute l'année ; le groupe a choisi de ne pas toucher au schéma.

**Les moyennes sont des rapports de sommes**, calculés après le filtrage (`metrics.py`). Par exemple, le taux de pourboire est `SUM(tip) / SUM(fare)` et non la moyenne des `tip / fare` de chaque course : sur janvier 2024, cette dernière dépasse 50 % à certaines heures à cause de courses au prix presque nul.

**Définitions reprises de l'exo 3.**
- Une course remboursée apparaît deux fois dans les données (la course, puis une ligne de montants négatifs). Le nombre de courses ne compte pas les lignes d'annulation, mais le chiffre d'affaires est **net** (les deux lignes s'annulent).
- Le pourboire n'est enregistré que pour les paiements par carte (il vaut toujours 0 en espèces) : les vues sur les pourboires ne portent que sur les paiements par carte.
- Vitesse = distance totale / durée totale des courses de l'heure, sans les annulations ni les courses de moins d'1 minute ou de plus de 3 heures.

**Couleurs.** Un seul bleu pour une série, une rampe de bleus (du clair au foncé) pour les valeurs de la carte et de la heatmap. Les catégories sont sur un axe, jamais distinguées par la couleur seule. Pas de camemberts : les parts sont en barres triées.

## Organisation du code

| Fichier | Rôle |
|---|---|
| `app.py` | la page Streamlit : filtres, onglets, mise en cache des requêtes |
| `src/nyc_dashboard/config.py` | connexion à la base et chemins |
| `src/nyc_dashboard/db.py` | exécution d'une requête en lecture (SQLAlchemy + psycopg 3) |
| `src/nyc_dashboard/queries.py` | les requêtes SQL et le filtre commun (`Filters`, `where_clause`) |
| `src/nyc_dashboard/metrics.py` | moyennes et taux calculés à partir des sommes, contrôle des colonnes reçues |
| `src/nyc_dashboard/charts.py` | les graphiques Plotly (style commun, barres, lignes, heatmap, carte) |
| `assets/taxi_zones.geojson` | contours des zones de taxi, copiés de l'exo 5 (`scripts/build_zones.py`) |
| `tests/` | 32 tests `pytest` : requêtes (dates, bornes des mois, filtres), indicateurs (annulations, moyennes pondérées, divisions par zéro), graphiques |

Les docstrings suivent le format NumpyDoc ; pour générer un squelette : `uv run pyment -o numpydoc -w <fichier.py>`.

## Ce que montrent les données (janvier 2024)

- 89 % des prises en charge sont à Manhattan, pour des courses courtes (2,3 miles, 22,63 $ en moyenne). Le Queens ne pèse que 9 %, mais avec 12,4 miles et 69,88 $ par course : ce sont les aéroports. JFK est la 3e zone de départ de la ville.
- La vitesse moyenne tombe à environ 10 mph entre 10 h et 18 h, contre près de 20 mph à 5 h du matin.
- Le jeudi est le jour le plus chargé, le lundi et le dimanche les plus calmes, avec des courses plus longues.
- Le taux de pourboire par carte est de 24 % à Manhattan et de 20 % dans le Queens, mais de 6 % à Brooklyn et 1 % dans le Bronx (premiers mois de 2024).
- Les trajets les plus fréquents sont courts et restent dans l'Upper East Side.

## État

- Fait : projet uv, connexion au warehouse, 6 onglets, filtres communs, carte des zones, tests unitaires, flake8
- À faire : captures d'écran sur les 12 mois de 2024 pour le rapport (`docs/`)
