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

## Suivi des entraînements (MLflow)

Chaque `train.py` crée un *run* dans l'expérience MLflow `taxi-fare` :
paramètres (modèle, hyperparamètres, mois, échantillon), métriques du
modèle et de la baseline sur le mois de test, modèle scikit-learn avec sa
signature, et une nouvelle version du modèle enregistré `taxi-fare`.

Par défaut, tout est stocké en local dans `mlruns/` (non versionné).
Pour consulter les runs dans le navigateur (http://localhost:5000) :

```powershell
uv run mlflow ui --backend-store-uri sqlite:///mlruns/mlflow.db --port 5000
```

- `--no-mlflow` : entraîner sans enregistrer de run ;
- `--mlflow-uri` ou la variable `MLFLOW_TRACKING_URI` : utiliser un autre
  stockage, par exemple un serveur MLflow (`http://localhost:5000`).

## API de devis (FastAPI)

L'API charge le modèle au démarrage, dans cet ordre :

1. la variable `TAXI_FARE_MODEL` si elle est définie : version du registre
   (`models:/taxi-fare/3`), run MLflow (`runs:/<id>/model`) ou fichier
   `.joblib` ;
2. sinon la dernière version du **registre MLflow**
   (`models:/taxi-fare/latest`, dans `MLFLOW_TRACKING_URI` ou `mlruns/`) ;
3. sinon, si le registre est vide ou injoignable, `artifacts/model.joblib`.

`GET /health` indique la source utilisée (champ `source`).

```powershell
uv run uvicorn taxi_fare.api:app --port 8000
```

| Route | Rôle |
|---|---|
| `GET /health` | état du service, modèle chargé, mois d'entraînement, RMSE de test |
| `POST /predict` | prix estimé d'une course |
| `POST /predict/batch` | prix estimés de 1 à 1000 courses, dans l'ordre |
| `GET /docs` | documentation interactive (on peut y tester les routes) |

Exemple de demande (seuls les quatre premiers champs sont obligatoires ;
par défaut : 1 passager, code tarifaire 1, vendeur 2, pas de Flex Fare) :

```powershell
$course = @{ pickup_datetime = "2025-03-14T18:30:00"; pu_location_id = 161
             do_location_id = 132; trip_distance = 17.5; ratecode_id = 2 }
Invoke-RestMethod -Method Post -Uri http://localhost:8000/predict `
  -ContentType "application/json" -Body ($course | ConvertTo-Json)
# prix_estime : 85.32  devise : USD  modele : hgb
```

Une demande invalide (zone hors 1–265, distance nulle, code inconnu…)
reçoit une erreur 422 qui nomme le champ en cause. Sans modèle entraîné,
le service répond 503.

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
| `tracking.py` | enregistrement des runs et du modèle dans MLflow |
| `api.py` | API web de devis (FastAPI) |

## Qualité

```powershell
uv run pytest        # tests (sans RustFS : données synthétiques)
uv run flake8 src tests train.py predict.py
```
