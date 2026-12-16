# Exercice 5 : prédiction du prix d'une course

Prédit le **prix d'une course de taxi jaune au moment de monter dans le taxi**, à partir du parquet propre de l'exo 2 (branche 1, bucket `nyc-clean`). Entraînement et inférence en scripts Python (pas de notebook), projet uv.

## Choix (décidés par le groupe)

- **Cas d'usage :** un client monte dans le taxi et veut savoir combien il va payer. Le modèle ne reçoit que ce qui est connu à ce moment-là : zone de départ, zone d'arrivée, date et heure, nombre de passagers (facultatif), code tarifaire (2 = forfait JFK, ...), vendeur.
- **Cible :** `price = total_amount - tip_amount`, le prix demandé par le taximètre avant le pourboire. Le pourboire est laissé au choix du client et n'est pas enregistré pour les paiements en espèces (toujours 0) : le garder ajouterait du bruit sans rapport avec la course.
- **Distance et durée estimées, pas mesurées.** La vraie distance n'est connue qu'à l'arrivée. `RouteStats` apprend, sur les courses d'entraînement seulement, la distance et la durée médianes de chaque couple (zone de départ, zone d'arrivée), et la durée par tranche horaire (circulation). Un couple trop rare (moins de `--min-pair-count` courses) se replie sur la zone de départ, puis sur toute la ville.
- **Jamais utilisés comme variables :** la vraie durée, le type de paiement et les composantes du prix (`fare_amount`, `extra`, `tolls_amount`, `airport_fee`, ...). Elles sont connues seulement après la course et donneraient la réponse au modèle (fuite de données).
- **Le mois est une variable.** Les tarifs n'ont pas changé en 2024, mais la circulation varie selon la saison : une course de 2 miles dure 12,8 min en janvier et 14,6 min en décembre (médianes), donc coûte plus cher. Le motif se répète : le prix moyen d'une course de 2 miles, mois par mois, a une corrélation de 0,97 entre 2023 et 2024. Le client connaît le mois en montant dans le taxi. Le gain mesuré sur la validation est petit mais net (voir « Résultats »). `--no-month` retire cette variable.
- **Découpage aléatoire dans chaque mois de 2024 :** 70 % entraînement, 15 % validation, 15 % test, avec une graine fixe. Chaque mois est représenté dans les trois parties. Les réglages se choisissent sur la validation ; le test ne sert qu'une fois, avec les réglages définitifs (`--evaluate-test`).
- **Contrôle dans le temps :** le modèle retenu est aussi réentraîné sur janvier à octobre et testé sur novembre et décembre, pour vérifier qu'il tient sur des mois jamais vus. Dans ce cas, sans le mois : le modèle n'aurait jamais vu les valeurs 11 et 12.
- **Échantillon de 20 % de chaque mois** (`--sample-frac`), soit environ 5 millions de courses d'entraînement. Une course reste dans la même partie quelle que soit la taille de l'échantillon.
- **Filtres** (mêmes règles pour l'entraînement et le test, d'après le README de l'exo 2) : prix > 0 (retire les annulations), distance et durée > 0, paiements carte et espèces (`--payment-types 1 2`), prix ≤ 500 $ (`--max-price`).

## Installation

Prérequis : [uv](https://docs.astral.sh/uv/) (`winget install astral-sh.uv` sous Windows), RustFS lancé (`docker compose up -d` à la racine) avec les mois voulus dans `nyc-clean` (exo 1 `ingest`, puis exo 2 `ingest`).

Depuis `exo5_ml_prediction_service/` :

```
uv sync                       # crée .venv et installe les dépendances de uv.lock (Python 3.12 compris)
```

## Lancement

```
uv run python scripts/prepare_data.py --months 2024-01 2024-02 2024-03   # copie nyc-clean dans data/processed/exo5/
uv run python scripts/train.py --model route_linear                       # entraîne, évalue sur la validation, enregistre
uv run python scripts/tune_lightgbm.py --trials 14                        # recherche d'hyperparamètres (environ 30 min)
uv run python scripts/compare.py                                          # tableau de tous les essais
uv run python scripts/predict.py --model models/baseline_route_linear.joblib \
    --pickup-zone 132 --dropoff-zone 236 --pickup-datetime "2024-04-10 08:30" --rate-code 2
uv run pytest                                                             # tests unitaires
uv run flake8 src scripts tests                                           # PEP 8
```

`prepare_data.py` est facultatif : `train.py` lit RustFS lui-même si un mois n'est pas encore en cache. Le cache (`data/processed/exo5/`, ignoré par git) évite de relire RustFS à chaque essai (environ 60 Mo par mois).

Options principales de `train.py` (voir `--help`) :

| Option | Rôle | Défaut |
|---|---|---|
| `--model` | modèle du registre (`mean`, `route_linear`, ...) | obligatoire |
| `--param clé=valeur` | hyperparamètre du modèle, répétable (`--param alpha=0.1 --param max_iter=500`) | aucun |
| `--months` | mois `AAAA-MM` du découpage aléatoire | les 12 mois de 2024 |
| `--evaluate-test` | évalue aussi sur le test : seulement avec les réglages définitifs | non |
| `--train-months`, `--test-months` | découpage dans le temps, à la place du découpage aléatoire | aucun |
| `--sample-frac` | part des courses de chaque mois utilisée | 0,2 |
| `--payment-types`, `--max-price` | filtres | `1 2`, 500 |
| `--min-pair-count` | courses nécessaires pour se fier à un couple de zones | 20 |
| `--no-month` | n'utilise pas le mois | non |
| `--encoding` | `onehot`, `ordinal` ou `route` à la place de celui du modèle | celui du modèle |
| `--use-actual-distance` | utilise la vraie distance (comparaison pour le rapport uniquement) | non |
| `--run-name` | nom de l'essai | modèle + date |
| `--no-save-model` | n'écrit que les résultats | non |

Chaque essai écrit :
- `results/<essai>.json` (**commité**) : configuration complète (de quoi refaire l'essai), RMSE / MAE / R² sur chaque partie, et les mêmes mesures par groupe (aéroport ou non, tranche de distance, code tarifaire, mois) pour voir où le modèle se trompe ;
- `models/<essai>.joblib` (ignoré par git) : le pipeline entraîné, avec sa configuration. `predict.py` n'a besoin de rien d'autre.

`predict.py` prédit une course (options `--pickup-zone`, `--dropoff-zone`, `--pickup-datetime`, `--passengers`, `--rate-code`, `--vendor`) ou un fichier de courses (`--input courses.parquet --output predictions.parquet`, colonnes de `config.REQUEST_COLUMNS`). Une entrée invalide (zone hors 1-265, date illisible, code inconnu) est refusée avec un message clair.

## Organisation du code

`src/taxi_fare/` :

| Fichier | Rôle |
|---|---|
| `config.py` | chemins, accès RustFS, colonnes, codes autorisés de la TLC (les mêmes que l'exo 2), valeurs par défaut |
| `data.py` | lecture de `nyc-clean` (pyarrow, dossiers `year=`/`month=`), cache local, cible, filtres, découpage et échantillonnage mois par mois |
| `validation.py` | contrôle des données en entrée : à l'entraînement (`validate_training_frame`) et à l'inférence (`validate_request_frame`) |
| `features.py` | variables de calendrier, `RouteStats`, prétraitement (`onehot`, `ordinal`, `route`) et `build_pipeline` |
| `evaluation.py` | mesures, mesures par groupe, fichiers de résultats et de modèles |
| `models/` | registre des modèles ; `baseline.py` contient les modèles de référence, `gradient_boosting.py` LightGBM |

`scripts/` : `prepare_data.py`, `train.py`, `tune_lightgbm.py`, `compare.py`, `predict.py`. `tests/` : tests `pytest` sur des données synthétiques (pas besoin de RustFS) : contrôles des entrées à l'entraînement et à l'inférence, cible et filtres, découpage (parts, pas de course dans deux parties), `RouteStats` (replis, pas de fuite), entraînement et prédiction de chaque modèle du registre, scripts de bout en bout.

Le pipeline d'un modèle : `TimeFeatures` → `RouteStats` → prétraitement → estimateur. Il est entraîné sur les courses complètes, mais ne lit que les colonnes connues au départ pour ses variables.

## Ajouter un modèle

1. Créer `src/taxi_fare/models/<nom>.py` avec une classe :
   ```python
   class MyModel:
       ENCODING = "ordinal"   # "onehot" (modèles linéaires), "ordinal" (arbres) ou "route"

       @staticmethod
       def build_estimator(params):
           """NumpyDoc docstring."""
           return SomeRegressor(**params)
   ```
2. L'ajouter à `REGISTRY` dans `src/taxi_fare/models/__init__.py`. Les tests l'entraînent automatiquement (`uv run pytest`).
3. Ajouter sa bibliothèque si besoin : `uv add lightgbm` (met à jour `pyproject.toml` et `uv.lock`, à commiter).
4. Essais rapides avec `--sample-frac 0.05`, puis avec 0,2 (défaut) pour comparer aux autres modèles. Choisir les réglages sur la **validation** (`val_rmse` dans `compare.py`), puis lancer une seule fois `--evaluate-test`.
5. Travailler sur une sous-branche, par exemple `exo5-ml-prediction/<nom>`.

Docstrings au format NumpyDoc ; pour générer un squelette : `uv run pyment -o numpydoc -w <fichier.py>`.

## Résultats

Découpage aléatoire sur 2024, 20 % de chaque mois : 4 965 887 courses d'entraînement, 1 064 121 de validation, 1 064 118 de test.

| Essai | RMSE validation | RMSE test | MAE test | R² test |
|---|---|---|---|---|
| `baseline_mean` : toujours le prix moyen | 20,15 | 20,02 | 13,21 | 0,00 |
| `baseline_route_linear` : régression linéaire sur distance et durée estimées | 9,18 | 9,06 | 4,48 | 0,80 |
| idem avec la vraie distance (pour comparaison) | 6,86 | | | |
| `lightgbm_no_month` : LightGBM sans le mois | 6,16 | | | |
| `lightgbm_final` : LightGBM avec le mois | **6,11** | **5,98** | 2,95 | 0,91 |

Contrôle dans le temps : entraînement de janvier à octobre, test sur novembre et décembre (1 258 987 courses).

| Essai | RMSE test | MAE test | R² test |
|---|---|---|---|
| `baseline_route_linear_time_split` | 9,31 | 4,72 | 0,78 |
| `lightgbm_time_split` (sans le mois) | **6,31** | 3,24 | 0,90 |

Pour refaire les deux essais LightGBM :

```
uv run python scripts/train.py --model lightgbm --param n_estimators=1100 --param num_leaves=255 --param min_child_samples=2000 --param colsample_bytree=0.8 --param cat_smooth=50 --param cat_l2=50 --param min_data_per_group=100 --evaluate-test --run-name lightgbm_final
uv run python scripts/train.py --model lightgbm --param n_estimators=1100 --param num_leaves=255 --param min_child_samples=2000 --param colsample_bytree=0.8 --param cat_smooth=50 --param cat_l2=50 --param min_data_per_group=100 --no-month --train-months 2024-01 2024-02 2024-03 2024-04 2024-05 2024-06 2024-07 2024-08 2024-09 2024-10 --test-months 2024-11 2024-12 --run-name lightgbm_time_split
```

À retenir :

- **Réglages :** 14 combinaisons comparées sur la validation (`results/tuning_lightgbm.csv`), RMSE de 6,11 à 6,23. Le choix du modèle compte beaucoup plus que ses réglages.
- **Mois :** il fait gagner 0,05 de RMSE sur la validation (intervalle à 95 % : 0,045 à 0,060).
- **Taille de l'échantillon :** RMSE de validation de 6,17 avec 10 % des courses, 6,11 avec 20 % et 6,07 avec 40 %. Doubler l'échantillon ne rapporte plus que 0,04.
- **Précision sur le test :** l'erreur est d'au plus 2 $ pour 51 % des courses et d'au plus 5 $ pour 86 %.
- **Où le modèle se trompe :** 1 % des courses causent 64 % de l'erreur quadratique. La RMSE est de 12,3 pour les courses d'aéroport, contre 4,7 pour les autres. Elle monte à 34,9 pour les tarifs négociés (code 5) et à 64,2 pour Nassau et Westchester (code 4), deux codes rares.
- **Mois jamais vus :** le modèle entraîné de janvier à octobre sous-estime un peu les prix (0,38 $ en moyenne en novembre, 1,00 $ en décembre), car la circulation y est plus lente.

Limites : les réglages ont été choisis avec des courses de validation de toute l'année, novembre et décembre compris ; le contrôle dans le temps n'est donc pas totalement indépendant. Le modèle vaut pour les tarifs de 2024 : la taxe de congestion (`cbd_congestion_fee`), appliquée depuis janvier 2025, n'y est pas.

## État

- Fait : projet uv, chargement et cache de `nyc-clean`, contrôles des entrées, `RouteStats`, découpage aléatoire par mois et contrôle dans le temps, modèles de référence, LightGBM réglé et testé, tests unitaires, flake8
- En cours : les modèles des autres membres (choix libre)
- À faire : choisir le modèle final, résultats et justification de la cible dans le rapport (`docs/`), front-end Streamlit (optionnel)
