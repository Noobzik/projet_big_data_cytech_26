Si utilisation de python, projet sous UV obligatoire

# Exo 5 : prédiction du prix d'une course de taxi jaune

Devis **avant la course** : le modèle estime le prix payé hors pourboire
(`total_amount − tip_amount`) à partir de ce que l'on sait à la réservation
(zones, date et heure, distance, code tarifaire, fournisseur, Flex Fare).
Ni la durée, ni l'heure de dépose, ni aucun montant ne sont utilisés.

## Prérequis

- `uv` et Python 3.11 (3.11.1 ou plus récent) ; `uv sync` installe les
  dépendances ;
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
  stockage, par exemple le serveur MLflow du `docker-compose`
  (`http://localhost:5001`). La variable peut être définie dans le `.env`
  à la racine du dépôt : `train.py` et l'API la lisent tous les deux.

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

## Rapport de dérive (Evidently)

Compare la période avant le péage urbain (octobre → décembre 2024) à la
période après (janvier → mars 2025). Le péage de Manhattan démarre le
5 janvier 2025. Les colonnes comparées sont les 19 variables du modèle, la
cible `prix` et 5 montants de la course, sur un échantillon de 2 % par
période (environ 210 000 courses chacune, 45 s) :

```powershell
uv run python drift.py
```

Le script écrit `reports/exo5-derive-peage.html`, le rapport interactif, à
ouvrir dans un navigateur, et `reports/exo5-derive-peage.json`, un résumé
avec le score et la dérive de chaque colonne. Evidently utilise la distance
de Wasserstein pour les colonnes numériques et celle de Jensen-Shannon pour
les catégorielles. Une colonne est en dérive au-delà de 0,1.

Résultat : 3 colonnes sur 25 sont en dérive.

| Colonne | Score | Lecture |
|---|---|---|
| `cbd_congestion_fee` | 0,59 | 0 $ avant, 0,75 $ sur 73 % des courses après |
| `cbd_trip` | 0,58 | variable du modèle : toujours fausse avant le 5 janvier |
| `fare_amount` | 0,10 | tarif au compteur moyen de 20,10 $ → 18,33 $ |

La cible `prix` bouge moins (0,08) : en moyenne, 25,52 $ → 24,03 $. La
baisse du tarif au compteur compense en partie le péage. La démo
ci-dessous montre qu'elle vient surtout d'un trafic plus rapide dans la
zone du péage.

## Effet du péage sur le modèle (démo)

Un modèle entraîné **avant le péage** (octobre-novembre 2024, 10 %) est
suivi mois par mois jusqu'en mars 2025, sur 5 % des courses de chaque mois
(environ 1 million au total, moins d'une minute). Janvier est coupé au 5,
et les courses sont classées en trois groupes : départ et arrivée dans la
zone du péage, une seule extrémité dans la zone, hors zone.

```powershell
uv run python toll_effect.py
uv run marimo edit ../notebooks/3.0-hj-effet-peage.py   # graphiques
```

Sorties : `reports/exo5-effet-peage.csv` (une ligne par zone et par
période) et `reports/exo5-effet-peage.json` (le tableau et les chiffres
clés). Le run est aussi enregistré dans MLflow, dans l'expérience
`taxi-fare-peage`, avec une courbe par métrique. Aucun modèle n'est ajouté
au registre : l'API n'est pas concernée.

Courses dont le départ et l'arrivée sont dans la zone :

| | oct.-déc. 2024 | 5 janv.-mars 2025 |
|---|---|---|
| Péage moyen payé | 0 $ | 0,75 $ |
| Vitesse médiane | 7,4 mph | 8,4 mph (+13 %) |
| Prix moyen hors pourboire | 18,69 $ | 18,09 $ |
| Biais du modèle d'avant le péage | −0,92 $ (décembre) | +0,28 $ |

- Hors zone, la vitesse ne gagne que 4 % : les taxis vont surtout plus
  vite **dans** la zone, ce que vise le péage.
- Le compteur tourne moins longtemps : le prix baisse malgré le péage, et
  le modèle d'avant le péage **surestime** ces courses (+0,65 $ du 5 au
  31 janvier) au lieu de les sous-estimer de 0,75 $.
- Son erreur ne se dégrade pas : RMSE dans la zone de 2,5 à 2,8 $ après le
  péage, contre 4,2 $ en décembre, mois de fêtes plus irrégulier.
- Limites : trois mois après le péage seulement, et la saison se mêle à
  l'effet du péage. Il faudrait les mêmes mois un an plus tôt pour les
  séparer complètement.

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
| `drift.py` | rapport de dérive avant / après le péage (Evidently) |
| `toll_effect.py` | effet du péage sur les courses et sur le modèle |

## Qualité

```powershell
uv run pytest        # tests (sans RustFS : données synthétiques)
uv run flake8 src tests train.py predict.py drift.py toll_effect.py
```

pandas est fixé en version 2 (`pandas>=2.2,<3`) : Evidently 0.7.23, la
dernière version, ne fonctionne pas encore avec pandas 3.

Python 3.11.0 est exclu (`requires-python = ">=3.11.1"`) : un bug de typage de
cette version, corrigé en 3.11.1, fait échouer l'import d'Evidently
(`KeyError: ~TResult`). Si seul Python 3.11.0 est installé, `uv sync`
télécharge une version 3.11 plus récente.
