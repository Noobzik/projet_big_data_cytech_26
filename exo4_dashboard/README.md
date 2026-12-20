# Ex 4 : tableau de bord (Streamlit, connecté au Data Warehouse PostgreSQL)

Consigne du template : « Si utilisation de python, projet sous UV obligatoire ». C'est le cas (Python 3.12,
`pyproject.toml`, `uv.lock`).

Le tableau de bord lit directement le Data Warehouse PostgreSQL de l'Ex 3, comme l'exige le sujet (Projet p. 3).
Il interroge les **vues matérialisées** (agrégats recalculés par l'Ex 2 à la fin de chaque exécution) et les
dimensions du modèle en flocon, jamais les 45 millions de lignes de `fact_trip` : chaque requête lit moins de
20 000 lignes et répond en moins d'une seconde.

| Onglet | Ce qu'on y voit | Tables lues |
|---|---|---|
| (en haut) | période choisie, indicateurs : courses, chiffre d'affaires, prix moyen, distance et durée moyennes, pourboire | `mv_daily_summary` |
| Évolution | courses par jour (survol : date, courses, chiffre d'affaires), courses par mois, prix moyen par mois | `mv_daily_summary`, `dim_date` |
| Heures et jours | affluence jour × heure (carte de chaleur), vitesse moyenne selon l'heure, semaine et week-end | `mv_hourly_profile`, `dim_date` |
| Zones | 15 zones de départ les plus fréquentes, départs et arrivées par arrondissement, flux entre arrondissements | `mv_zone_monthly`, `dim_location`, `dim_borough` |
| Paiements | courses par mode de paiement et par fournisseur, prix moyen, pourboire | `mv_daily_summary`, `dim_payment_type`, `dim_vendor` |
| Qualité des données | lignes lues, valides et rejetées par mois, rejets par règle de validation | `etl_load_log`, `etl_rejection_stats` |

Sous chaque graphique, « Voir les données » affiche la table des valeurs.

## Pourquoi Streamlit

Le sujet propose un outil « de type Tableau voire Power BI » (Projet p. 1), et Streamlit aux plus motivés
(Projet p. 3). Le groupe travaille sous Mac, Linux et Windows (WSL) : Power BI Desktop n'existe que sous Windows,
et Tableau Desktop ne fonctionne pas sous Linux. Streamlit tourne partout, s'installe avec uv comme l'Ex 5, et son
code est versionné et testé avec le reste du dépôt.

## Lancer

Prérequis, depuis la racine du dépôt : `docker compose up -d`, puis l'Ex 1 et l'Ex 2 (qui remplissent la base).

```bash
cd exo4_dashboard
uv run streamlit run app.py        # puis http://localhost:8501
uv run pytest                      # 43 tests ; ceux qui interrogent la base sont sautés si elle ne répond pas
uv run flake8                      # PEP 8
```

L'adresse de la base se règle avec les variables `POSTGRES_*` (voir `../.env.example`) ; sans elles, on vise la
stack locale.

## Organisation du code

| Fichier | Rôle |
|---|---|
| `app.py` | la page Streamlit : choix de la période, indicateurs, onglets |
| `dashboard/queries.py` | les requêtes SQL (paramètres nommés, période en mois entiers) |
| `dashboard/charts.py` | les graphiques Altair : une couleur par série, traits fins, un seul axe vertical, info-bulle au survol |
| `dashboard/formatting.py` | nombres, mois et jours à la française |
| `dashboard/db.py` | l'adresse de la base, lue dans l'environnement |
| `tests/` | mise en forme, adresse de la base, requêtes (exécutées sur la base si elle répond), validité des graphiques |
| `tools/capture_dashboard.py` | captures d'écran du rapport (`../docs/images/`) |

Captures : `../docs/images/ex4_*.png`.
