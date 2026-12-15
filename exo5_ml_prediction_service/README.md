Si utilisation de python, projet sous UV obligatoire

# Exo 5 : prédiction du prix d'une course de taxi jaune

Devis **avant la course** : le modèle estime le prix payé hors pourboire
(`total_amount − tip_amount`) à partir de ce que l'on sait à la réservation
(zones, date et heure, distance, code tarifaire, fournisseur, Flex Fare).
Ni la durée, ni l'heure de dépose, ni aucun montant ne sont utilisés.

## Prérequis

- `uv` et Python 3.11 ; `uv sync` installe les dépendances ;
- la stack Docker démarrée (`docker compose up -d` à la racine du dépôt) et
  `nyc_clean` rempli par les exos 1 et 2 ;
- le fichier `.env` à la racine du dépôt (copie de `.env.example`) pour
  l'accès à RustFS.

## Utilisation

Depuis `exo5_ml_prediction_service/` :

```powershell
# entraîner (octobre 2024 -> février 2025, 20 %), évaluer sur mars 2025
uv run python train.py

# devis pour une course : Midtown Center (161) -> JFK (132), 17,5 miles
uv run python predict.py --pickup "2025-03-14 18:30" --pu 161 --do 132 --distance 17.5

# devis pour un fichier de demandes (CSV ou parquet)
uv run python predict.py --input demandes.csv --output devis.csv
```

`train.py` écrit `artifacts/model.joblib` et `artifacts/metrics.json`
(non versionnés). Options : `uv run python train.py --help`.

Colonnes d'un fichier de demandes : `pickup_datetime`, `pu_location_id`,
`do_location_id`, `trip_distance`, `passenger_count` (vide si inconnu),
`ratecode_id`, `vendor_id`, `flex_fare` (true/false). Elles sont validées
par le schéma pandera `TripRequestSchema`, le même qu'à l'entraînement.

## Résultats (test sur tout mars 2025, 3,8 millions de courses)

| Modèle | RMSE | MAE |
|---|---|---|
| Baseline : grille tarifaire TLC | 7,45 $ | 4,88 $ |
| Ridge | 4,95 $ | 2,84 $ |
| **Gradient boosting (retenu)** | **3,93 $** | **1,98 $** |

Détails : `notebooks/2.0-hj-modeles.py` et
`reports/exo5-comparaison-modeles.csv`. Exploration des données :
`notebooks/1.0-hj-eda.py`.

## Organisation du code (`src/taxi_fare/`)

| Module | Rôle |
|---|---|
| `config.py` | lecture du `.env` (accès RustFS) |
| `loader.py` | lecture de `nyc_clean` (RustFS ou dossier local) |
| `schema.py` | schémas pandera : course `nyc_clean`, demande de devis |
| `features.py` | cible, nettoyage de l'entraînement, variables |
| `baseline.py` | prix selon la grille tarifaire officielle TLC |
| `evaluation.py` | découpage temporel, métriques |
| `models.py` | modèles candidats (ridge, gradient boosting) |
| `train.py`, `predict.py` | entraînement et devis en ligne de commande |

## Qualité

```powershell
uv run pytest        # tests (sans RustFS : données synthétiques)
uv run flake8 src tests train.py predict.py
```
