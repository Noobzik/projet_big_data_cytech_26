# Ex 5 : prédire le prix payé d'une course

> Consigne du template : « Si utilisation de python, projet sous UV obligatoire ».

Ce module entraîne un modèle de machine learning « traditionnel » qui prédit **le prix payé** d'une course de taxi
jaune (colonne `total_amount`), à partir des Parquet validés que l'Ex 2 range dans le Data Lake RustFS. Le sujet
impose un entraînement et une inférence **en scripts Python, pas en notebook**, un **RMSE < 10**, des docstrings
NumpyDoc générées avec `pyment`, le respect de PEP 8 vérifié par `flake8`, et des tests unitaires sur les données
d'entrée, à l'entraînement et à l'inférence (Projet p. 3).

**Résultat** : RMSE de **6,94 $** sur tout octobre 2026, un mois que le modèle n'a jamais vu
(4 143 025 courses). Prédire le prix moyen donne 21,95 $, une droite sur la distance 10,75 $.

## Lancer

Prérequis : la stack tourne (`docker compose up -d` à la racine) et l'Ex 2 a rempli la zone propre
`s3://nyc-datalake/nyc_clean`. Les réglages (endpoint, identifiants, chemins) se lisent dans les variables
d'environnement de [`.env.example`](../.env.example), avec les mêmes valeurs par défaut.

```bash
cd exo5_ml_prediction_service
uv sync                                    # Python 3.12 et les dépendances, dans .venv/

uv run python train.py                     # entraîne et évalue : 2 à 3 min, 3 Go de RAM
uv run python predict.py --trip '{"tpep_pickup_datetime": "2026-10-15 08:30", "PULocationID": 161,
  "DOLocationID": 237, "trip_distance": 3.2, "passenger_count": 1, "VendorID": 2, "RatecodeID": 1,
  "payment_type": 1}'                      # une course
uv run python predict.py --month 2026-10 --limit 100000 --output predictions.parquet   # un lot
uv run streamlit run front.py --server.port 8502   # option : formulaire (http://localhost:8502)

uv run pytest                              # 59 tests, sans Docker ni RustFS
uv run flake8                              # PEP 8 : aucune sortie = aucune erreur
```

`train.py` écrit le modèle dans `models/taxi_fare_model.joblib` (non versionné, plusieurs Mo) et ses mesures dans
[`models/metrics.json`](models/metrics.json). Il sort avec le code 1 si le RMSE n'atteint pas l'objectif ou si le Data
Lake est injoignable. `predict.py` sort avec le code 2 si la course ne respecte pas le contrat d'entrée.

## Démarche

### 1. Les données et le périmètre

Le modèle lit la zone propre du Data Lake : les courses qui ont passé les 16 règles de validation de l'Ex 2
(branche 1). Il n'en lit que 9 colonnes, et un mois à la fois.

Il ne garde que les courses de **distance strictement positive** et de **prix strictement positif** : une course de
0 mile ou à 0 $ ne se prédit pas à partir de son trajet. Ce périmètre couvre 96,5 % des courses d'octobre 2026.

### 2. Un découpage dans le temps

Le modèle apprend sur les **11 mois qui précèdent** le mois de test (novembre 2025 à septembre 2026) et il est évalué
sur **octobre 2026 entier**. C'est la situation réelle : on entraîne sur le passé pour prédire des courses futures.
Un tirage au hasard mélangerait les mois et donnerait une mesure trop optimiste.

Pour l'entraînement, 200 000 courses sont tirées au hasard dans chaque mois (2 129 810 au total, après le filtre du
périmètre). Les 4,1 millions de courses du mois de test sont toutes évaluées.

### 3. Les variables

| Variable | D'où elle vient | Pourquoi |
|---|---|---|
| `trip_distance` | distance mesurée | le prix au compteur dépend surtout de la distance |
| `pickup_hour`, `pickup_weekday` | heure de prise en charge | heures de pointe et nuit ont des suppléments |
| `pickup_month_index` | mois de prise en charge | les prix augmentent au fil de l'année |
| `passenger_count` | nombre de passagers | supplément éventuel ; absent pour les courses Flex Fare |
| `PULocationID`, `DOLocationID`, `route` | zones de départ et d'arrivée, et le couple des deux | aéroports, péages, zone de congestion de Manhattan |
| `pickup_borough`, `dropoff_borough`, `pickup_service_zone`, `dropoff_service_zone` | table des zones de la TLC (`references/taxi_zone_lookup.csv`) | regroupe les zones rares |
| `VendorID`, `RatecodeID`, `payment_type` | catégories du contrat de la TLC | forfait JFK, Newark ; pourboire presque toujours absent pour les espèces |

**Exclues, pour éviter la fuite de la réponse** : toutes les composantes du prix (`fare_amount`, `extra`, `mta_tax`,
`tip_amount`, `tolls_amount`, les suppléments et les taxes), l'heure de dépose et la durée. La somme des composantes
donne le prix : un modèle qui les verrait recopierait la réponse au lieu de la prédire. Un test le vérifie
(`test_no_price_component_is_a_feature`).

Deux variables demandent une précaution :

- la **distance** est mesurée à l'arrivée ; en production, on la remplacerait par celle d'un calcul d'itinéraire ;
- le **mode de paiement** est connu au moment de payer : pour une estimation avant la course, il faut le demander au
  client. Il compte, car `total_amount` comprend le pourboire enregistré : en octobre 2026, 91 % des courses payées
  par carte en ont un, contre 0,02 % de celles payées en espèces.

### 4. Le modèle

Le modèle est un **gradient boosting d'arbres** (`HistGradientBoostingRegressor` de scikit-learn) : une suite
d'arbres de décision, chacun corrigeant l'erreur des précédents. Ce choix vient des données :

- le prix n'est pas une droite : forfait fixe pour JFK, péages sur certains trajets, suppléments selon l'heure. Des
  arbres découpent ces cas sans qu'on les écrive à la main ;
- les 265 zones donnent jusqu'à 70 000 trajets possibles : trop pour un codage « une colonne par valeur ». Un
  **encodage par la cible** (`TargetEncoder`) remplace chaque zone et chaque trajet par le prix moyen observé, avec une
  validation croisée en 5 plis pour ne pas apprendre sur la réponse. Un trajet jamais vu reçoit le prix moyen global ;
- les catégories à peu de valeurs (fournisseur, code tarifaire, paiement, arrondissement) sont données telles
  quelles aux arbres, avec une liste de valeurs fixe pour que l'entraînement et l'inférence les codent pareil ;
- l'entraînement sur 2,1 millions de courses prend environ 1 min 40 s.

Réglages : 500 arbres au plus, 63 feuilles par arbre, 100 courses au moins par feuille, taux d'apprentissage 0,1,
arrêt précoce sur 10 % de l'entraînement. Toutes les graines sont fixées : deux entraînements donnent le même modèle.
Les 500 arbres servent tous ; un essai avec 2 000 au plus (`--max-iter 2000`) s'arrête de lui-même à 756 arbres et ne
gagne qu'un centime (RMSE 6,93 $), pour un entraînement plus long et un fichier plus lourd : 500 suffisent.

### 5. Les résultats (octobre 2026)

| Prédiction | RMSE | MAE | R² |
|---|---|---|---|
| Prix moyen de l'entraînement | 21,95 $ | 14,47 $ | −0,006 |
| Droite prix = a × distance + b | 10,75 $ | 6,44 $ | 0,759 |
| **Gradient boosting** | **6,94 $** | **3,94 $** | **0,899** |

L'objectif du sujet est atteint avec de la marge. Le RMSE pénalise fortement les grosses erreurs ; le MAE (erreur
moyenne en valeur absolue) est donné en plus, car il se lit directement : le modèle se trompe en moyenne de 3,94 $.

Erreur selon le mode de paiement et le code tarifaire :

| Segment | Courses | RMSE |
|---|---|---|
| Carte bancaire | 2 589 023 | 5,51 $ |
| Espèces | 324 218 | 6,48 $ |
| Flex Fare (`payment_type` = 0) | 1 211 267 | 9,33 $ |
| Tarif standard | 2 688 787 | 4,21 $ |
| Aéroport JFK (forfait) | 97 089 | 6,53 $ |
| Nassau ou Westchester | 8 241 | 47,45 $ |
| Prix négocié | 19 140 | 32,09 $ |

Les variables qui comptent le plus, mesurées par la hausse du RMSE quand on mélange leurs valeurs (importance par
permutation, sur 100 000 courses de test) : la distance (+17,4 $), le code tarifaire (+5,7 $), le trajet (+4,1 $),
l'heure (+1,1 $). L'importance de `pickup_month_index` vaut 0 par construction : toutes les courses du mois de test
ont la même valeur, la mélanger ne change rien.

### 6. Limites

- **Courses Flex Fare** (29 % d'octobre) : les données de la TLC n'ont pour elles ni code tarifaire ni nombre de
  passagers. Le modèle en sait moins, d'où un RMSE de 9,33 $.
- **Nassau ou Westchester, prix négocié** : prix fixés hors compteur, que rien dans les données ne permet de deviner.
  Ces courses font 0,7 % du mois mais une bonne part de l'erreur quadratique.
- **Pourboires en espèces** : presque jamais enregistrés (0,02 % des courses payées en espèces en octobre 2026),
  alors que ceux par carte le sont. Le mode de paiement compense en partie.
- **Le modèle vieillit** : les prix montent au fil des mois (28,5 $ de moyenne en novembre 2025, 32,2 $ en octobre
  2026). Il faut le ré-entraîner chaque mois ; le DAG de l'Ex 6 ne le fait pas encore.

## Qualité du code

- **Docstrings** : générées au format NumpyDoc avec `uv run pyment -o numpydoc -w <fichier>`, puis complétées à la
  main (types, descriptions, exceptions levées).
- **PEP 8** : `uv run flake8` ne signale aucune erreur (lignes de 79 caractères au plus ; réglages dans `.flake8`).
- **Tests** (`uv run pytest`, 59 tests, moins de 15 s) : ils tournent sur des courses fabriquées dont le prix suit une
  règle connue, et sur un petit Data Lake local partitionné comme RustFS. Ils n'ont donc besoin ni de Docker ni des
  vraies données.

| Fichier | Ce qu'il vérifie |
|---|---|
| `tests/test_input_data.py` | **données d'entrée** : chaque règle du contrat, les colonnes manquantes, la cible à l'entraînement, le périmètre |
| `tests/test_data.py` | lecture du Data Lake : mois disponibles, colonnes lues, échantillon reproductible ; configuration |
| `tests/test_features.py` | variables : heure, jour, trajet, arrondissements, catégories fixes, aucune composante du prix |
| `tests/test_training.py` | **entraînement** : le modèle bat largement la moyenne, apprend le forfait JFK, refuse des données hors contrat, est reproductible |
| `tests/test_inference.py` | **inférence** : une course, un lot, une zone jamais vue, refus hors contrat, sauvegarde puis rechargement, script `predict.py` |
| `tests/test_scripts.py` | `train.py` et `predict.py` de bout en bout : découpage dans le temps, mesures, Data Lake injoignable |
| `tests/test_front.py` | front-end Streamlit, exécuté sans navigateur |

## Le front-end (option)

`front.py` estime le prix d'une course décrite dans un formulaire, à chaque modification. Les libellés viennent de
`exo3_sql_olap/insertion.sql`, et les couleurs du thème sont celles du tableau de bord de l'Ex 4.

![Front-end Streamlit de l'Ex 5](../docs/images/ex5_front.png)

## Fichiers

```
exo5_ml_prediction_service/
├── pyproject.toml, uv.lock   dépendances (uv) ; .python-version : 3.12 ; .flake8 : réglages de flake8
├── train.py                  script d'entraînement et d'évaluation
├── predict.py                script d'inférence (une course en JSON, ou un mois du Data Lake)
├── front.py                  option : formulaire Streamlit (réglages dans .streamlit/config.toml)
├── taxi_fare/
│   ├── config.py             réglages lus dans l'environnement
│   ├── data.py               lecture de la zone propre de RustFS (pyarrow, API S3)
│   ├── validation.py         contrat des données d'entrée
│   ├── features.py           variables du modèle
│   └── model.py              pipeline, mesures, sauvegarde
├── models/                   modèle entraîné (ignoré par git) et metrics.json
└── tests/                    tests unitaires (pytest)
```
