# Projet Big Data — NYC Yellow Taxi

CY Tech · ING3 Intelligence Artificielle · UE3 Big Data

**Sofiane Ait El Hadj, Romain Comparetto, Assia Brouziyne, Adam Terrak, Fatima Aguel**

Pipeline local sur les courses de taxis jaunes de New York : collecte dans un Data Lake RustFS, nettoyage Spark, Data Warehouse PostgreSQL en flocon, tableau de bord Streamlit, modèle de prix, orchestration Airflow, et catalogue DataHub en bonus.

Le rapport est dans [`docs/rapport.pdf`](docs/rapport.pdf).

## Sommaire

- [Architecture](#architecture)
- [Structure du dépôt](#structure-du-dépôt)
- [Prérequis](#prérequis)
- [Lancer le projet](#lancer-le-projet)
- [Modèle de prix](#modèle-de-prix)
- [Airflow](#airflow)
- [DataHub](#datahub)
- [Tests](#tests)
- [Résultats](#résultats)
- [Dépannage](#dépannage)

## Architecture

```
Site TLC
   │  exercice 1
   ▼
RustFS  datalake/nyc_raw
   │  exercice 2
   ▼
job Spark (nettoyage)
   ├── nyc_clean  ──────────────►  modèle de prix (exercice 5)
   └── PostgreSQL fact_trip
          ▲
          │  exercice 3 (flocon)
          ▼
     dashboard Streamlit (exercice 4)

Airflow (exercice 6) relance la collecte et le job Spark chaque mois.
DataHub (bonus) catalogue les tables PostgreSQL et les fichiers RustFS.
```

| Brique | Outil | Rôle |
| --- | --- | --- |
| Data Lake | RustFS | fichiers bruts (`nyc_raw`) et propres (`nyc_clean`) |
| Traitement | Spark 3.5, Scala 2.13, Java 17 | collecte, nettoyage, insertion |
| Entrepôt | PostgreSQL 16 | modèle en flocon |
| Restitution | Streamlit, Plotly | lecture de l'entrepôt |
| Machine learning | scikit-learn | prédiction de `total_amount` |
| Orchestration | Airflow 3.4 | collecte + intégration mensuelles |
| Catalogue | DataHub | schémas du lac et de l'entrepôt |

Les noms de bucket S3 n'acceptent pas `_`. Le bucket s'appelle donc `datalake`, et `nyc_raw` / `nyc_clean` sont des dossiers à l'intérieur.

## Structure du dépôt

| Chemin | Contenu |
| --- | --- |
| [`spark_data_integration_exercice1`](spark_data_integration_exercice1) | Collecte TLC → RustFS |
| [`spark_data_integration_exercice2`](spark_data_integration_exercice2) | Nettoyage, `nyc_clean` et `fact_trip` |
| [`spark_data_integration_exercice3`](spark_data_integration_exercice3) | `creation.sql`, `insertion.sql` |
| [`dataviz_exercice4`](dataviz_exercice4) | Tableau de bord Streamlit |
| [`machine-learning_exercice5`](machine-learning_exercice5) | Entraînement et prédiction |
| [`orchestration_exercice6`](orchestration_exercice6) | DAG Airflow |
| [`datahub`](datahub) | Recettes d'ingestion DataHub |
| [`references/taxi_zone_lookup.csv`](references/taxi_zone_lookup.csv) | 265 zones TLC |
| [`scripts`](scripts) | Bucket et initialisation du DWH |
| [`notebooks/exploration.ipynb`](notebooks/exploration.ipynb) | Notes d'exploration |
| [`reports/figures`](reports/figures) | Captures dashboard, Airflow et DataHub |
| [`docs`](docs) | Rapport |
| `data/` | Données locales, non versionnées |

Chaque dossier d'exercice a son propre README.

## Prérequis

- Java **17** (Spark 3.5 ne tourne pas correctement sous Java 21)
- sbt
- Docker et Docker Compose
- Python 3

Vérifier Java :

```bash
java -version
```

Services locaux :

| Service | Adresse | Identifiants |
| --- | --- | --- |
| RustFS API | http://localhost:9000 | `rustfsadmin` / `rustfsadmin123` |
| RustFS console | http://localhost:9001 | `rustfsadmin` / `rustfsadmin123` |
| PostgreSQL | localhost:5432 | `bigdata` / `bigdata123`, base `nyc_dwh` |
| Streamlit | http://localhost:8501 | — |
| Airflow | http://localhost:8080 | pas d'écran de connexion en local |
| DataHub UI | http://localhost:9002 | `datahub` / `datahub` |
| DataHub GMS | http://localhost:18080 | — |

## Lancer le projet

Toutes les commandes partent de la racine du dépôt.

### 1. Infrastructure

```bash
docker compose up -d
```

### 2. Bucket `datalake`

Au choix :

- console RustFS : http://localhost:9001, créer le bucket `datalake`
- ou :

```bash
pip install boto3
python3 scripts/create_bucket.py
```

### 3. Collecte (exercice 1)

```bash
cd spark_data_integration_exercice1
sbt "run 2025-01 2025-02 2026-10"
cd ..
```

### 4. Data Warehouse (exercice 3)

```bash
./scripts/init_dwh.sh
```

`creation.sql` commence par des `DROP TABLE`. Ne le relancer que pour reconstruire l'entrepôt.

### 5. Nettoyage et ingestion (exercice 2)

Environ 8 minutes pour janvier 2025, février 2025 et octobre 2026.

```bash
cd spark_data_integration_exercice2
sbt "runMain fr.cytech.integration.Main 2025-01 2025-02 2026-10"
cd ..
```

Pour explorer un mois brut avant le nettoyage :

```bash
sbt "runMain fr.cytech.integration.Explore"
```

### 6. Tableau de bord (exercice 4)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r dataviz_exercice4/requirements.txt
streamlit run dataviz_exercice4/app.py
```

Le dashboard lit uniquement PostgreSQL. Il faut donc que l'exercice 2 ait rempli `fact_trip`.

Captures : [`reports/figures/dashboard_2.png`](reports/figures/dashboard_2.png), [`reports/figures/dashboard_1.png`](reports/figures/dashboard_1.png).

## Modèle de prix

Prérequis : RustFS lancé, exercice 2 exécuté.

```bash
source .venv/bin/activate
pip install -r machine-learning_exercice5/requirements.txt
cd machine-learning_exercice5

python train.py                  # 2 M de courses par défaut
python train.py --sample 0       # toutes les courses

python predict.py --pickup "2025-02-14 18:30" --pu 132 --do 161 \
    --distance 17.5 --passengers 1 --ratecode 2 --payment 1
```

Le modèle est écrit dans `machine-learning_exercice5/models/model.joblib`. Il n'est pas versionné.

Détail des variables, des métriques et des commandes : [`machine-learning_exercice5/README.md`](machine-learning_exercice5/README.md).

## Airflow

À lancer **après** le `docker compose` de la racine.

```bash
cd orchestration_exercice6
cp .env.example .env
# adapter AIRFLOW_UID avec : id -u
docker compose up -d --build
```

Interface : http://localhost:8080. Le DAG `nyc_taxi_integration` est en pause au départ.

Détail du planning, du contrôle qualité et des problèmes rencontrés : [`orchestration_exercice6/README.md`](orchestration_exercice6/README.md).

## DataHub

Bonus. À lancer après que le lac et l'entrepôt sont remplis. Le port 18080 évite le conflit avec Airflow. Les recettes pointent vers ce port.

```bash
brew install datahub-project/tap/datahub
# ou : python3 -m pip install acryl-datahub
DATAHUB_MAPPED_GMS_PORT=18080 datahub docker quickstart
datahub ingest -c datahub/postgres.yml
datahub ingest -c datahub/rustfs.yml
python3 datahub/lineage.py
```

Interface : http://localhost:9002 (`datahub` / `datahub`). Pour arrêter : `datahub docker quickstart --stop`. Détail : [`datahub/README.md`](datahub/README.md).

Captures : [`reports/figures/datahub_1.png`](reports/figures/datahub_1.png), [`reports/figures/datahub_2.png`](reports/figures/datahub_2.png).

## Tests

```bash
cd spark_data_integration_exercice1 && sbt test && cd ..    # 4 tests
cd spark_data_integration_exercice2 && sbt test && cd ..    # 16 tests
cd machine-learning_exercice5 && python -m pytest && cd ..  # 50 tests
```

Les tests Scala et ceux du modèle n'ont besoin ni de RustFS ni de PostgreSQL.

Tests Airflow (35), dans le conteneur :

```bash
cd orchestration_exercice6
docker compose run --rm --no-deps --entrypoint bash airflow-init \
    -c "cd /opt/airflow && pytest -q && flake8 dags tests"
```

## Résultats

Janvier 2025, février 2025 et octobre 2026, après nettoyage, lus dans le dashboard :

| Mesure | Valeur |
| --- | --- |
| Courses | 10 703 841 |
| Chiffre d'affaires | 308,0 M$ |
| Prix moyen | 28,78 $ |
| Distance moyenne | 3,34 mi |
| Pourboire moyen (carte) | 25,8 % |

Manhattan concentre environ 88,5 % des départs. Une course qui part du Queens est plus longue et plus chère, surtout à cause de JFK et LaGuardia.

Le modèle de prix atteint un RMSE de test de 6,21 $ (objectif du sujet : moins de 10 $). Voir le README de l'exercice 5.

## Dépannage

**Spark refuse de démarrer.** Vérifier `java -version`. Il faut Java 17.

**`s3a://datalake/...` introuvable.** RustFS tourne, mais le bucket `datalake` n'existe pas encore.

**Le dashboard est vide.** L'exercice 3 puis l'exercice 2 n'ont pas été lancés, ou PostgreSQL n'est pas démarré.

**Airflow ne joint pas `rustfs` ou `postgres`.** Le Compose de la racine doit tourner, et `BIGDATA_NETWORK` dans `.env` doit correspondre au nom du dossier (`projet-bigdata_default` par défaut).

**Port 8080 déjà pris.** Changer `AIRFLOW_PORT` dans `orchestration_exercice6/.env`.

**DataHub ne démarre pas.** Docker a besoin d'environ 8 Go de RAM. Si Airflow tourne déjà, le service DataHub doit rester sur 18080 : `DATAHUB_MAPPED_GMS_PORT=18080`.
