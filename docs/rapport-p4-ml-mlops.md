# Exercice 5 : prédiction du prix d'une course (ML et MLOps)

*Partie rédigée par HARIZI Jawad (P4). Code : `exo5_ml_prediction_service/`,
notebooks : `notebooks/1.0-hj-eda.py`, `2.0-hj-modeles.py`,
`3.0-hj-effet-peage.py`.*

## 1. Le problème

**Objectif (décision du groupe)** : donner un **devis au moment de la
réservation**, c'est-à-dire estimer le prix d'une course de taxi jaune avant
qu'elle ait lieu.

**Cible** : le prix payé hors pourboire,

```
prix = total_amount − tip_amount
```

Le pourboire est retiré pour deux raisons. Il est facultatif, donc il ne fait
pas partie du prix d'une course. Et il n'est pas enregistré quand le client
paie en espèces, ce qui le rendrait faux pour une partie des courses.

**Conséquence du cadre « avant la course »** : le modèle ne peut utiliser
que ce qui est connu à la réservation. Sont exclus comme variables la
durée, l'heure de dépose et tous les montants de la course (`fare_amount`,
suppléments, péages). Les utiliser serait une fuite de données : le modèle
paraîtrait excellent en test mais serait inutilisable en production.

**Métrique** : RMSE en dollars (erreur quadratique moyenne), qui pénalise
fortement les grosses erreurs de devis. La MAE et l'erreur médiane sont
données en complément, car elles se lisent plus facilement (« en moyenne, le
devis se trompe de X $ »). Objectif fixé par le groupe : **RMSE < 10 $**.

## 2. Données et exploration

Les données viennent de `nyc_clean` (sortie de la branche 1 de l'exercice 2,
dans RustFS) : uniquement les courses validées, d'octobre 2024 à mars 2025,
soit 21,1 millions de courses. L'exploration (`notebooks/1.0-hj-eda.py`)
porte sur un échantillon aléatoire de 5 % (1 054 000 courses), et le schéma
est revérifié à la lecture par pandera.

Constats principaux :

- **La distance explique l'essentiel du prix** : corrélation de 0,92 entre
  `trip_distance` et le prix, une fois retirées les valeurs aberrantes. Prix
  médian : 18,75 $, prix moyen : 24,88 $.
- **Valeurs aberrantes** : 0,36 % des courses sont retirées de
  l'entraînement, surtout des durées de moins d'une minute (0,30 %). Les
  autres règles écartent les prix nuls ou supérieurs à 500 $, les distances
  de plus de 100 miles, les vitesses de plus de 80 mph et les durées de
  plus de 3 h. La durée sert ici uniquement à repérer les lignes aberrantes,
  jamais de variable au modèle.
- **Flex Fare** : 13 % des courses ont `payment_type = 0`, et toutes ont le
  code tarifaire 99. Ce sont des courses à prix fixé à la réservation dans
  l'application. Leur nombre de passagers n'est jamais renseigné.
- **Composition de `total_amount`, deux pièges** : pour une course normale,
  `total_amount` est égal à la somme de ses composants. Ce n'est pas le cas
  pour :
  - le **fournisseur 1** (Creative Mobile, 23 % des courses) : le total est
    inférieur de 2,50 $ (médiane) à la somme des composants. Son total
    n'inclut pas la surcharge de congestion, alors que la colonne est
    remplie ;
  - les **Flex Fare** : le total est supérieur de 2,50 $ (médiane). Il
    inclut la surcharge de congestion, alors que la colonne est vide.

  La cible est gardée telle que décidée par le groupe, mais le fournisseur
  et l'indicateur Flex Fare sont ajoutés aux variables. Les deux sont
  connus à la réservation (le fournisseur est celui de l'application ou du
  taxi).
- **Péage urbain** : à partir du 5 janvier 2025, les courses qui entrent,
  sortent ou circulent dans la zone de péage de Manhattan (au sud de la
  60ᵉ rue) paient 0,75 $ (`cbd_congestion_fee`). Ce montant n'est pas connu
  à la réservation, mais il se déduit des zones de départ et d'arrivée et
  de la date.

## 3. Variables du modèle

19 variables, toutes connues à la réservation, construites à partir d'une
**demande de devis** validée par un schéma pandera (`TripRequestSchema`).
L'entraînement, la ligne de commande et l'API utilisent la même fonction de
construction des variables.

| Variable | Origine | Pourquoi |
|---|---|---|
| `trip_distance` | demande | principal déterminant du prix |
| `pu_location_id`, `do_location_id` | demande | quartiers, aéroports |
| `pu_borough`, `do_borough` | table des zones TLC | regroupement des zones |
| `ratecode_id` | demande | forfaits JFK, Newark, tarifs négociés |
| `hour`, `day_of_week`, `is_weekend` | date de prise en charge | trafic |
| `is_peak_hour`, `is_overnight` | date de prise en charge | suppléments TLC de pointe et de nuit |
| `pu_airport_fee`, `do_jfk`, `do_lga`, `do_ewr` | zones 1, 132, 138 | frais et forfaits aéroport |
| `cbd_trip` | zones + date ≥ 5 janvier 2025 | péage urbain |
| `vendor_id`, `flex_fare` | demande | composition du total (section 2) |
| `passenger_count` | demande, vide ou 0 = inconnu | décision du groupe |

La liste des 38 zones de la zone de péage a été déduite des données de
janvier et février 2025 : dans ces zones, 91 à 100 % des courses paient le
péage, contre moins de 2 % au nord de la 60ᵉ rue. Mars 2025, réservé au
test, n'a pas servi à la construire.

## 4. Protocole d'évaluation

**Validation temporelle** : le modèle est entraîné sur des mois passés et
testé sur un mois qui suit, comme en production, où il prédit des courses
futures. Un découpage aléatoire mélangerait les mois et surestimerait la
qualité du modèle.

- **Entraînement** : octobre 2024 à février 2025, échantillon de 20 %
  (3,44 millions de courses après nettoyage).
- **Réglages** (choix du modèle et de ses paramètres) : entraînement
  d'octobre à janvier, validation sur février, sans jamais toucher à mars.
- **Test** : **tout mars 2025** (3,81 millions de courses), utilisé une
  seule fois, pour les résultats finaux.

**Baseline** : la **grille tarifaire officielle de la TLC**, codée sans
apprentissage : prise en charge, prix au mile, forfait JFK, suppléments de
nuit, de pointe, de congestion, d'aéroport et de péage urbain. Un modèle
n'a d'intérêt que s'il fait mieux que cette formule.

## 5. Modèles et résultats

Trois modèles, au format scikit-learn (`fit` / `predict`) :

- **Baseline TLC** : la formule ci-dessus ;
- **Ridge** : régression linéaire régularisée, avec les catégories codées
  en indicatrices. Simple et lisible, mais un seul prix au mile pour toute
  la ville ;
- **Gradient boosting** (`HistGradientBoostingRegressor`) : il apprend les
  interactions (forfait JFK, trafic selon l'heure et la zone) et gère les
  valeurs manquantes sans imputation.

Réglage du boosting, sur la validation de février :

| Feuilles par arbre | RMSE février | MAE février |
|---|---|---|
| 63 | 3,64 $ | 1,92 $ |
| **127 (retenu)** | **3,62 $** | **1,90 $** |
| 255 | 3,64 $ | 1,91 $ |

Les autres paramètres sont : pas d'apprentissage 0,1, au moins 50 courses
par feuille, et arrêt anticipé sur 10 % des données (256 arbres au final).
La courbe d'apprentissage justifie l'échantillon de 20 % : RMSE de 3,89 $
avec 1 % des courses, 3,62 $ avec 10 %, 3,56 $ avec 25 %.

**Résultats sur tout mars 2025 (3,81 millions de courses)** :

| Modèle | RMSE | MAE | Erreur médiane | Biais | R² |
|---|---|---|---|---|---|
| Baseline : grille TLC | 7,45 $ | 4,88 $ | 3,50 $ | −4,68 $ | 0,83 |
| Ridge | 4,95 $ | 2,84 $ | 1,88 $ | −0,26 $ | 0,92 |
| **Gradient boosting (retenu)** | **3,93 $** | **1,98 $** | **1,20 $** | **−0,42 $** | **0,95** |

- L'objectif du groupe (RMSE < 10 $) est atteint, y compris par la formule
  TLC. C'est donc l'écart avec la baseline qui mesure l'apport du modèle :
  le boosting divise presque l'erreur par deux (**−47 %** de RMSE).
- Pour une course sur deux, le devis se trompe de moins de 1,20 $.
- La grille TLC sous-estime de 4,68 $ en moyenne. Elle ne connaît ni les
  péages d'autoroute ni le temps passé dans les bouchons, que le compteur
  facture aussi.
- Entraînement : environ 4 min sur un ordinateur portable, lecture des
  3,44 millions de courses comprise.

**Erreur du modèle retenu selon le type de course** (échantillon de 20 % de
mars, 763 000 courses). La colonne « Courses » donne la part des courses de
mars : les Flex Fare y sont plus nombreux (20 %) que sur toute la période
(13 %).

| Groupe | Courses | RMSE modèle | RMSE baseline | Biais modèle |
|---|---|---|---|---|
| Tarif standard (code 1) | 76 % | 2,41 $ | 5,73 $ | −0,16 $ |
| Forfait JFK (code 2) | 2,7 % | 2,52 $ | 6,44 $ | −0,20 $ |
| Flex Fare (code 99) | 20 % | 5,09 $ | 8,43 $ | −1,46 $ |
| Newark (code 3) | 0,2 % | 9,37 $ | 20,99 $ | −0,90 $ |
| Tarif négocié (code 5) | 0,4 % | 24,08 $ | 45,88 $ | +0,17 $ |
| Sans péage d'autoroute | 93 % | 3,29 $ | 6,18 $ | −0,33 $ |
| Avec péage d'autoroute | 7 % | 8,90 $ | 17,10 $ | −1,80 $ |
| Fournisseur 1 | 21 % | 3,83 $ | 6,95 $ | −0,27 $ |
| Fournisseur 2 | 79 % | 3,96 $ | 7,56 $ | −0,47 $ |

- Le modèle bat la baseline dans tous les groupes.
- Les plus grosses erreurs viennent de ce qui **n'est pas connu à la
  réservation** :
  - les **péages d'autoroute**, dont le montant dépend de l'itinéraire ;
  - les **tarifs négociés** (code 5), fixés entre le client et le
    chauffeur ;
  - les **Flex Fare**, dont le prix est fixé par l'application selon des
    règles qui ne sont pas dans les données.
- Les deux fournisseurs ont presque la même erreur : la variable
  `vendor_id` absorbe bien la différence de composition du total vue en
  section 2.

## 6. MLOps : du modèle au service

### 6.1 Suivi des entraînements avec MLflow

Chaque exécution de `train.py` crée un *run* MLflow dans l'expérience
`taxi-fare`. Il contient :

- les **paramètres** : modèle, mois, part des courses, graine,
  hyperparamètres ;
- les **métriques** de test du modèle et de la baseline ;
- le **commit Git** du code ;
- le **modèle**, avec sa signature d'entrée et un exemple.

Chaque modèle entraîné devient une **nouvelle version du modèle enregistré**
`taxi-fare` dans le registre MLflow.

Le serveur MLflow est partagé et tourne dans le `docker-compose` du projet
(service `mlflow`, port 5001) :

- les métadonnées (runs, métriques, versions) sont dans une base Postgres
  `mlflow`, séparée de l'entrepôt `nyc_dw` ;
- les fichiers des modèles sont dans RustFS, sous `datalake/mlflow/`. Le
  serveur les sert lui-même, donc les clients n'ont besoin que de son
  adresse (`MLFLOW_TRACKING_URI`), pas des clés S3.

Sans serveur, `train.py` garde tout en local, dans `mlruns/`.

### 6.2 API de devis (FastAPI)

`uvicorn taxi_fare.api:app` lance l'API :

| Route | Rôle |
|---|---|
| `POST /predict` | prix estimé d'une course |
| `POST /predict/batch` | prix de 1 à 1000 courses en un appel |
| `GET /health` | état du service et description du modèle chargé |
| `GET /docs` | documentation interactive générée par FastAPI |

- **Chargement du modèle**, une seule fois au démarrage :
  1. le modèle désigné par `TAXI_FARE_MODEL`, s'il est défini ;
  2. sinon la dernière version du registre MLflow
     (`models:/taxi-fare/latest`) ;
  3. sinon, si le registre est vide ou injoignable, le fichier local écrit
     par `train.py`.

  Si aucun modèle n'est disponible, l'API répond 503 avec un message
  clair au lieu de planter.
- **Validation à deux niveaux** : pydantic vérifie les types et les bornes
  (zones 1 à 265, distance positive, codes tarifaires connus), puis le
  schéma pandera `TripRequestSchema` revérifie la demande, comme pour la
  ligne de commande. Une demande invalide reçoit une erreur 422 qui nomme
  le champ en cause.
- **Exemple vérifié** : de Midtown Center à JFK, un vendredi à 18 h 30,
  17,5 miles, forfait JFK : **85,32 $**. C'est le même prix par l'API et
  par `predict.py`.
- **Utilisation par le dashboard** : l'onglet « Fare quote » du dashboard
  (exercice 4) envoie le formulaire à `POST /predict` et affiche le prix
  renvoyé. Test de bout en bout avec le modèle du registre : conteneur du
  dashboard construit depuis `main`, API lancée sur la machine hôte ; le
  conteneur la joint par `host.docker.internal`. Même trajet vers JFK, un
  dimanche à 10 h 32 : le dashboard affiche **80,12 $**, le prix que l'API
  donne directement pour cette demande
  ([capture](../reports/figures/fare-quote.jpg)).

### 6.3 Qualité

- **113 tests pytest**. Ils couvrent :
  - le nettoyage, les variables, la baseline et les métriques ;
  - l'entraînement de bout en bout et le suivi MLflow ;
  - les routes de l'API ;
  - le rapport de dérive et la démo du péage.

  Ils tournent sur un petit `nyc_clean` synthétique, sans Docker.
- flake8 propre, docstrings au format NumpyDoc.
- La CI GitHub Actions du groupe lance `uv sync --locked`, flake8 et
  pytest sur chaque pull request.
- Deux contraintes de versions, toutes deux documentées dans le README :
  - **pandas 2** : Evidently ne fonctionne pas encore avec pandas 3 ;
  - **Python 3.11.1 ou plus** : un bug de Python 3.11.0 empêche
    l'import d'Evidently. Ce bug a été trouvé à la relecture d'une pull
    request.

## 7. Dérive des données : l'effet du péage urbain

Le modèle de production est entraîné jusqu'en février 2025. Mais le péage
urbain du 5 janvier 2025 est un changement réel des données en cours de
période : c'est un cas concret pour surveiller la dérive d'un modèle.

### 7.1 Rapport de dérive (Evidently)

`drift.py` compare la période **avant le péage** (octobre à décembre 2024)
à la période **après** (janvier à mars 2025). Il porte sur un échantillon
de 2 % (environ 210 000 courses par période) et sur 25 colonnes : les 19
variables, le prix et 5 montants. Evidently mesure, pour chaque colonne,
une distance entre les deux périodes :

- la distance de Wasserstein pour les nombres ;
- la distance de Jensen-Shannon pour les catégories.

Au-delà de 0,1, la colonne est considérée en dérive. Le rapport interactif
est dans `reports/exo5-derive-peage.html`.

**3 colonnes sur 25 sont en dérive** :

| Colonne | Score | Lecture |
|---|---|---|
| `cbd_congestion_fee` | 0,59 | 0 $ avant, 0,75 $ sur 72 % des courses après |
| `cbd_trip` | 0,58 | variable du modèle, toujours fausse avant le 5 janvier |
| `fare_amount` | 0,10 | tarif au compteur moyen : 20,10 $ → 18,33 $ |

Le prix lui-même dérive peu (0,08) : en moyenne, il **baisse** de 25,52 $ à
24,03 $ malgré le péage. C'est le tarif au compteur qui baisse.

### 7.2 Démo : un modèle entraîné avant le péage

Pour comprendre cette baisse, `toll_effect.py` procède en trois étapes :

1. Il entraîne un boosting **uniquement sur octobre et novembre 2024**,
   donc sans jamais voir le péage.
2. Il le suit mois par mois jusqu'en mars 2025, sur 5 % des courses de
   chaque mois. Janvier est coupé au 5.
3. Il classe les courses selon leur position par rapport à la zone du
   péage.

Le résultat est enregistré dans MLflow (expérience `taxi-fare-peage`, une
courbe par métrique) et tracé dans `notebooks/3.0-hj-effet-peage.py`.

Courses dont le départ et l'arrivée sont dans la zone :

| | Octobre-décembre 2024 | 5 janvier-mars 2025 |
|---|---|---|
| Péage moyen payé | 0 $ | 0,75 $ |
| Vitesse médiane | 7,4 mph | **8,4 mph (+13 %)** |
| Prix moyen hors pourboire | 18,69 $ | 18,09 $ |
| Biais du modèle d'avant le péage | −0,92 $ (décembre) | +0,28 $ |

- **Les taxis roulent plus vite dans la zone** : +13 % de vitesse médiane,
  contre +4 % hors zone. Les courses durent moins longtemps (12 min → 10,5
  min en médiane). C'est l'effet recherché par le péage : moins de voitures
  dans la zone.
- Le compteur facture aussi le temps passé à l'arrêt. Le tarif au compteur
  baisse donc, et **le prix baisse malgré les 0,75 $ de péage**.
- Sans autre changement, le modèle d'avant le péage aurait dû
  sous-estimer ces courses de 0,75 $. Au contraire, il les **surestime**
  (+0,65 $ du 5 au 31 janvier), puis l'écart se résorbe (0,00 $ en mars).
- **Son erreur ne se dégrade pas** : RMSE de 2,5 à 2,8 $ dans la zone après
  le péage, contre 4,2 $ en décembre, mois des fêtes plus irrégulier. Le
  modèle de production, entraîné jusqu'en février, connaît en plus le
  péage (variable `cbd_trip`) et le trafic d'après.

**Conclusion** : la dérive détectée par Evidently est réelle, mais elle ne
justifie pas à elle seule un réentraînement d'urgence, car l'erreur du
modèle reste stable. En production, on combinerait les deux signaux :

- le rapport de dérive pour **détecter** un changement ;
- le suivi de l'erreur mois par mois pour **décider** de réentraîner.

## 8. Limites et pistes

- **Ce qui n'est pas connu à la réservation** limite le modèle : péages
  d'autoroute (RMSE 8,90 $ sur ces courses), tarifs négociés, prix des Flex
  Fare. Piste : estimer l'itinéraire, et donc les péages probables, avec un
  service de calcul d'itinéraire.
- **`trip_distance` est la distance du compteur**, mesurée après la course.
  Le modèle l'utilise comme substitut de la distance qu'un service
  d'itinéraire donnerait au moment du devis. En production, l'erreur serait
  un peu plus élevée.
- **Effet du péage** : seulement trois mois après son entrée en vigueur, et
  la saison (fêtes de décembre, hiver) se mêle à son effet. Comparer la zone
  au reste de la ville en retire une partie, pas tout. Il faudrait les mêmes
  mois un an plus tôt (octobre 2023 à mars 2024), qui ne sont pas dans le
  data lake.
- **Réentraînement** : il est manuel (`train.py`). Piste : le planifier
  chaque mois, et ne promouvoir la nouvelle version du registre que si son
  erreur sur le dernier mois est meilleure.

## Annexe : reproduire les résultats

Depuis `exo5_ml_prediction_service/`, avec la stack Docker démarrée :

```powershell
uv sync
uv run pytest                                  # 113 tests, sans Docker
uv run python train.py                         # entraînement, environ 4 min
uv run python predict.py --help                # devis en ligne de commande
uv run uvicorn taxi_fare.api:app --port 8000   # API, puis http://localhost:8000/docs
uv run python drift.py                         # rapport Evidently, environ 1 min
uv run python toll_effect.py                   # démo du péage, moins d'une minute
```

Le dashboard Docker joint l'API par `host.docker.internal:8000`. Avec Docker
Desktop (Windows, macOS), la commande ci-dessus suffit : vérifié sous
Windows, le conteneur obtient le devis. Sur Linux, l'adresse passe par la
passerelle du réseau Docker (`host-gateway`) : lancer alors l'API avec
`--host 0.0.0.0`, sinon uvicorn n'écoute que sur `127.0.0.1` et le
conteneur ne peut pas l'atteindre.

Interface MLflow : http://localhost:5001 (définir
`MLFLOW_TRACKING_URI=http://localhost:5001` dans le `.env`).
