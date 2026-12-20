# Exercice 5 — Prédiction du prix des courses Yellow Taxi

## État du module

Les tickets #55 à #64 sont validés fonctionnellement sur le poste Windows du membre du groupe ; leur clôture est prévue par la PR de finalisation. Les sorties d'entraînement, d'inférence et de 65 tests ont été transmises. La recette finale (68 tests attendus, Flake8, Pyment et interface Streamlit) a été confirmée globalement, sans nouveau log détaillé.

## Cas d'usage et architecture

Estimer le montant total enregistré (`total_amount`, en USD) d'une course à partir
des caractéristiques disponibles avant le départ et d'une distance estimée. La
colonne historique `trip_distance` est une approximation de cette distance : une
estimation de trajet imparfaite à l'inférence peut dégrader la précision.

```mermaid
flowchart TD
    A["RustFS : nyc-clean / Parquet"] --> B["Lecture PyArrow : data_loader.py"]
    B --> C["Contrôles et périmètre : preprocessing.py"]
    C --> D["Train : jours anciens"]
    C --> E["Test : jours récents"]
    D --> F["Baseline : moyenne du train"]
    F --> G["RMSE sur le test"]
    E --> G
    D --> H["Ridge / Gradient Boosting"]
    H --> I["Artefact Joblib"]
    I --> J["predict.py : inférence"]
    J --> K["app.py : formulaire Streamlit"]
```

La référence est la sortie de la première branche de l'exercice 2 : le Parquet
propre, et non le Parquet brut ou la table PostgreSQL. Spark écrit un préfixe
`yellow_tripdata_2024-01.parquet/` contenant des fichiers `part-*.parquet` ; PyArrow
lit l'ensemble du dataset et ignore les fichiers de contrôle (`_SUCCESS`, etc.).
La projection sur six colonnes limite le volume transféré. Le comptage seul
n'implique pas la matérialisation de toutes les colonnes.

## Variables retenues

| Colonne | Rôle | Justification |
|---|---|---|
| `trip_distance` | Feature | Approximation historique de la distance estimée (miles) |
| `passenger_count` | Feature | Nombre de passagers prévu |
| `PULocationID` | Feature catégorielle | Zone de départ TLC |
| `DOLocationID` | Feature catégorielle | Zone d'arrivée TLC |
| `tpep_pickup_datetime` | Feature brute | Produire heure cyclique et jour de semaine ; sert aussi au split temporel |
| `total_amount` | Cible | Montant total enregistré en dollars |

Le modèle ne reçoit ni `total_amount`, ni ses composantes (tarif, pourboires,
taxes, péages et surcharges), ni l'heure réelle d'arrivée. Les zones ne doivent pas
être interprétées comme des distances numériques. Aucun calcul de feature ne doit
utiliser la cible du test. Le prix enregistré peut ne pas inclure certains
pourboires en espèces ; il n'est pas assimilé à un revenu net du chauffeur.

## Périmètre et qualité

Le contrat de l'exercice 2 conserve les valeurs extrêmes en l'absence de borne
métier. Nous ajoutons une restriction **propre au ML** : distance strictement
positive et au plus 100 miles ; 1 à 8 passagers. Les seuils de 100 et 8 sont des
hypothèses explicites, à confirmer avec l'équipe ; ce ne sont pas des limites
officielles du dataset. Les valeurs hors périmètre sont comptées et exclues avant
le split, sans modifier RustFS ou PostgreSQL. L'inférence devra respecter ce même
périmètre. La cible doit rester finie et positive ou nulle ; aucune borne supérieure
sur la cible ni exclusion fondée sur l'erreur du modèle n'est appliquée.
Les entrées invalides (type, null, valeur infinie, zone hors 1–265, code non entier)
font échouer le contrôle au lieu d'être corrigées silencieusement.

## Installation et recette (Windows CMD)

Depuis la racine du dépôt, après avoir exécuté l'exercice 2 pour janvier 2024 :

```cmd
docker compose up -d rustfs
cd exo5_ml_prediction_service
uv sync --locked
uv run pytest -q
uv run flake8
```

`uv sync` génère `uv.lock` s'il manque ; le versionner avec `pyproject.toml`.
La version Python demandée dans `.python-version` est 3.12 (3.13 également
compatible avec la contrainte déclarée ; résolution réelle à vérifier via UV).
Le projet inclut pytest, flake8 et pyment comme dépendances de développement.
La recette Pyment figure en fin de document ; ne pas appliquer un patch généré à l’aveugle.

Les identifiants, bucket, port et préfixe sont lus depuis le `.env` racine, avec
priorité aux variables d'environnement. Aucun identifiant n'est stocké dans le
module. Les commandes ci-dessous sont exécutées depuis le dossier de l'exo 5.

### Vérifier la source (ticket #56)

```cmd
uv run python data_loader.py --month 2024-01 --expect-count 2724055
```

Attendu : `Lignes propres : 2724055`, un ou plusieurs fichiers Parquet, et les
colonnes ML présentes. Si le mois n'a pas été chargé, exécuter les exercices 1
et 2 pour ce mois ; ne pas recréer ni supprimer les volumes. Une URL S3 différente
peut être fournie avec `--endpoint http://localhost:9000` (valeur par défaut de
la configuration actuelle). Le code utilise les options `endpoint_override` et
`force_virtual_addressing=False` de [PyArrow S3FileSystem](https://arrow.apache.org/docs/python/generated/pyarrow.fs.S3FileSystem.html).

### Mesurer la baseline (ticket #57)

```cmd
uv run python baseline.py --month 2024-01
```

La séparation se fait par jours distincts ordonnés : 80 % des jours pour le train,
20 % pour le test (arrondi au jour entier, pas nécessairement 80/20 en nombre de
lignes). Si janvier contient les 31 jours, le test commence le 25 janvier 2024.
La moyenne du montant du **train** est la prédiction constante. La RMSE du test est
calculée en dollars. Le modèle est comparé à cette même baseline sur le
même périmètre ; les réglages de modèle seront choisis sans utiliser le test final.
Il faudra signaler le nombre de lignes écartées dans le rapport et ne pas
extrapoler la RMSE à la population hors périmètre ou à d'autres mois.

## Résultats observés — baseline de janvier 2024

| Indicateur | Résultat observé |
|---|---:|
| Fichiers Parquet | 3 |
| Lignes propres | 2 724 055 |
| Lignes hors périmètre | 36 |
| Lignes retenues | 2 724 019 |
| Train | 2 071 082 |
| Test | 652 937 |
| Premier jour de test | 2024-01-25 |
| Prix moyen train | 27,5505 USD |
| RMSE baseline test | 20,8190 USD |

Le membre du groupe a transmis ces sorties ainsi que 26 tests réussis et
une exécution de Flake8 sans diagnostic. Les résultats du modèle final figurent ci-dessous.

## Entraîner et sauvegarder (#58, #59)

```cmd
uv run python train.py --month 2024-01 --threads 4
```

La séparation finale reste celle de la baseline. Les 24 premiers jours sont
à nouveau séparés chronologiquement en train interne et validation (19 jours
et 5 jours si tous sont présents). Deux candidats sont entraînés sur le train
interne : Ridge avec encodage one-hot des zones et du jour de semaine, et
HistGradientBoostingRegressor avec encodage catégoriel (groupement appris des
catégories rares, maximum 255 par colonne). L'heure est représentée par sinus
et cosinus pour préserver sa cyclicité. Le modèle qui minimise la RMSE de
validation est réentraîné sur les 24 premiers jours, puis évalué sur les sept
derniers jours. Pas de sélection sur le test, pas de filtrage par prix ou erreur.
Les prédictions négatives sont ramenées à zéro pour les deux candidats.

`models/model.joblib` contient le pipeline, les features et les métadonnées.
`models/metrics.json` contient les scores de validation, la RMSE et MAE finales,
la baseline et la réduction relative. Le rechargement est testé sur des exemples.
Ces artefacts sont ignorés par Git ; ne charger que des modèles de confiance,
avec les mêmes versions de dépendances (`uv.lock`). Le script `predict.py` recharge le pipeline sans entraînement. La RMSE < 10 USD
est atteinte pour le jeu de test de janvier 2024, sans garantie pour d’autres
périodes ni pour des distances estimées imprécises. La distance réelle historique reste une approximation optimiste de
la distance estimée avant départ.

```cmd
uv run pytest -q
uv run flake8
```

Les tests synthétiques contrôlent également l'absence de cible dans les features,
les catégories inconnues et nombreuses, les métriques et le rechargement.
La recette RustFS et l’entraînement réel ont été confirmés par les sorties
transmises du poste Windows.

## Résultats réels de l’entraînement — janvier 2024

Source : sortie `models/metrics.json` transmise par le membre du groupe.

| Jeu | Période | Courses |
|---|---|---:|
| Train interne | 1–19 janvier | 1 628 011 |
| Validation | 20–24 janvier | 443 071 |
| Train final (train interne + validation) | 1–24 janvier | 2 071 082 |
| Test final | 25–31 janvier | 652 937 |

| Modèle | RMSE validation (USD) | MAE validation (USD) |
|---|---:|---:|
| Ridge | 6,3781 | 3,4115 |
| Histogram Gradient Boosting (retenu) | 5,8150 | 2,8215 |

Sur le test final : RMSE **5,8689 USD**, MAE **2,7994 USD**, contre une
RMSE de baseline de 20,8190 USD. Réduction relative de RMSE : **71,81 %**.
Objectif du sujet (RMSE < 10 USD) atteint ; `reload_verified: true`.
Les 36 exclusions (sur 2 724 055 lignes propres) concernent le périmètre
ML, et non la cible ou les erreurs de prédiction. La RMSE est mesurée sur
la distance historique réellement parcourue, qui approxime la distance
estimée avant le départ ; il ne s’agit pas d’une validation prospective
d’un service de réservation. Ne pas généraliser à d’autres mois sans test.

## Inférence sans réentraînement (#60)

Depuis `exo5_ml_prediction_service`, après avoir généré `models/model.joblib` :

```cmd
uv run python predict.py --pickup 2024-01-27T18:30:00 --distance 5.2 --passengers 2 --pu 161 --do 236
```

La date et l’heure sont locales à New York, sans décalage UTC. La distance
est en miles. Les deux zones TLC sont des entiers de 1 à 265. La sortie
`Montant estimé : ... USD` dépend du modèle local ; aucune valeur n’est
prédéterminée. Le modèle rechargé contient les encodeurs appris et utilise
exactement la même fonction de features que l’entraînement. Aucun accès à
RustFS, Spark ou PostgreSQL n’est nécessaire à l’inférence.

Les contrôles partagés rejettent colonnes absentes, valeurs nulles, types
invalides, nombres non finis, distances non positives, codes fractionnaires
ou hors limites. L’inférence exige en outre une distance au plus 100 miles
et au plus 8 passagers. Exemple de rejet attendu (code de sortie 2) :

```cmd
uv run python predict.py --pickup 2024-01-27T18:30:00 --distance -5 --passengers 2 --pu 161 --do 236
```

```cmd
uv run pytest -q
uv run flake8
```

Les tests de ce bloc sont synthétiques : ils contrôlent les entrées, la
compatibilité de l’artefact et l’identité des prédictions après rechargement.
L’environnement de préparation ne dispose pas de PyArrow, Flake8 ni Pyment ;
exécuter la recette complète sous UV sur le poste du groupe. Ne charger que
des fichiers Joblib de confiance : la désérialisation peut exécuter du code.
Conserver le modèle déjà entraîné et le même `uv.lock`.

## Vérifications d’inférence observées

Le 14 décembre 2026, sur le modèle local entraîné :

- Exemple du 27 janvier à 18 h 30, 5,2 miles, deux passagers, zones 161 et 236 : **38,77 USD**.
- Distance négative : `Erreur : Distance non positive`.
- `65 passed in 1.58s` ; aucune sortie Flake8.

## Démonstration Streamlit (#64)

Depuis ce module, synchroniser les dépendances verrouillées :

```cmd
uv sync --locked
uv run python predict.py --pickup 2024-01-27T18:30:00 --distance 5.2 --passengers 2 --pu 161 --do 236
uv run streamlit run app.py --server.port 8502
```

Ouvrir http://localhost:8502. Le port 8502 évite le conflit avec le dashboard
OLAP (8501). Le formulaire est prérempli avec le cas de référence ; vérifier
38,77 USD sur le même artefact, puis modifier les entrées. Le modèle est
chargé via `predict.py`, mis en cache et rechargé si son fichier change.
Les noms de zones sont lus depuis `exo3_sql_olap/insertion.sql` sans connexion
à PostgreSQL. Aucun accès à Spark ou RustFS n’est requis pour prédire.
Les métriques du dernier entraînement sont lues dans `models/metrics.json`.
Les fichiers du modèle restent locaux ; conserver `uv.lock` et vérifier que
l’ajout de Streamlit n’a pas modifié la version scikit-learn utilisée pour
produire le modèle. Ne charger aucun fichier Joblib externe.

## Recette qualité finale (#63)

```cmd
uv run pyment --help
for %F in (config.py data_loader.py preprocessing.py baseline.py model.py train.py predict.py zones.py app.py) do uv run pyment -o numpydoc %F
uv run pytest -q
uv run flake8
```

Pyment génère des propositions de patch par défaut ; relire les changements
et ne pas les appliquer automatiquement. Les docstrings existantes décrivent
les entrées et sorties en style NumpyDoc. Les fichiers `.patch`, caches et
artefacts Joblib ne doivent pas être versionnés. Si Pyment échoue, relever
l’erreur avant de clôturer #63. Les trois tests supplémentaires contrôlent
les libellés TLC, les identifiants manquants et les doublons.

L’interface est déclarée fonctionnelle par le membre du groupe. Conserver la capture réelle `docs/ml/01-prediction.png` et les métriques du dernier entraînement pour le rapport.

