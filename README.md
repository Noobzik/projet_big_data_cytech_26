# NYC Yellow Taxi Analytics - Projet Big Data

Pipeline Big Data de bout en bout sur les courses de taxis jaunes de New York : collecte de données publiques, stockage objet, traitement distribué, alimentation d'un entrepôt analytique et visualisation décisionnelle. Un modèle de régression estime également le montant total des courses à partir des données nettoyées. Apache Airflow automatise la collecte et l'intégration mensuelles, avec contrôle des résultats.

Projet pédagogique Cy Tech · Données [NYC Taxi & Limousine Commission (TLC)](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page).

> **État au 14 décembre 2026 :** les six exercices sont intégrés dans `main` (dashboard : PR #81, ML : PR #82, Airflow : PR #83). Les 49 tickets d'étapes techniques sur 50 sont clôturés ; seul le [rapport final (#13)](https://github.com/EmineOA/projet_big_data_cytech_26/issues/13) reste ouvert. Le DAG Airflow a réussi un lancement manuel complet sur janvier 2024 ; sa planification mensuelle est active, mais un lancement automatique n'a pas encore été observé.

| Interface | Adresse locale | Fonction |
|---|---|---|
| Analytics | http://localhost:8501 | KPI, quatre graphiques et filtres |
| Prédiction ML | http://localhost:8502 | Estimation du prix d'une course |
| Airflow | http://localhost:8083 | Planification et supervision |
| Spark Master | http://localhost:8080 | Calcul distribué |
| RustFS | http://localhost:9001 | Console du Data Lake |

## Sommaire

- [Architecture générale](#architecture-générale)
- [Les exercices](#les-exercices)
- [Stack technique](#stack-technique)
- [Organisation du dépôt](#organisation-du-dépôt)
- [Installation et configuration](#installation-et-configuration)
- [Tutoriel : lancer le pipeline](#tutoriel--lancer-le-pipeline)
- [Tests et vérifications](#tests-et-vérifications)
- [Dépannage](#dépannage)
- [Arrêt et reprise](#arrêt-et-reprise)
- [Documentation et suivi](#documentation-et-suivi)

## Architecture générale

### Flux des données

Le projet sépare la collecte, la validation des données, leur mise à disposition pour le Machine Learning et leur exploitation analytique. Le Data Lake est un stockage objet RustFS compatible S3 ; PostgreSQL héberge le Data Warehouse relationnel. Spark exécute les transformations sur un cluster Standalone.

```mermaid
flowchart TD
    TLC["NYC TLC<br/>Parquet mensuel"] --> E1["Exo 1 — Collecte<br/>Scala / Spark / S3A"]
    E1 -->|Mode classique| DISK["data/raw/<br/>Fichier local"]
    DISK --> RAW[("RustFS<br/>nyc-raw")]
    E1 -->|Mode direct| RAW
    RAW --> E2["Exo 2 — Job Spark unique<br/>Contrat, validation, nettoyage"]
    E2 -->|Non conformes| REJECT["Rejets et statistiques<br/>dans les logs"]
    E2 --> VALID["DataFrame conforme<br/>mis en cache"]
    VALID -->|Branche 1 : Parquet| CLEAN[("RustFS<br/>nyc-clean")]
    VALID -->|Branche 2 : transformations et JDBC| DW[("PostgreSQL<br/>nyc_dw")]
    E3["Exo 3 — SQL OLAP<br/>Schéma en flocon et référentiels"] -->|Initialisation| DW
    DW -->|Agrégations SQL paramétrées| E4["Exo 4 — Dashboard<br/>Streamlit / Plotly :8501"]
    CLEAN --> E5["Exo 5 — Machine Learning<br/>PyArrow / scikit-learn"]
    E5 --> PRED["Prédiction du prix<br/>CLI / Streamlit :8502"]
    AF["Exo 6 — Airflow<br/>Orchestration facultative"] -.->|Planification| E1
    AF -.->|Ordonnancement| E2
    DW -.->|Contrôle des comptages| AF
    CFG["Configuration racine .env"] -.-> E1
    CFG -.-> E2
    CFG -.-> DW
    CFG -.-> E4
    CFG -.-> E5
    CFG -.-> AF
```

Les deux branches de l'exercice 2 utilisent **le même DataFrame conforme** : l'alimentation de PostgreSQL ne dépend pas d'une relecture du Parquet nettoyé. Les lignes non conformes sont exclues des deux destinations et comptabilisées dans les logs ; il n'existe pas de bucket de quarantaine dédié dans la version actuelle.

### Déploiement distribué

La compilation Scala est réalisée sur le poste hôte avec sbt. Le JAR est accessible depuis le conteneur `spark-master` grâce au montage du dépôt dans `/workspace`. Le script `submit-spark.sh` lance `spark-submit` en mode `client` : le driver tourne dans ce conteneur, tandis que les executors sont lancés sur les workers.

```mermaid
flowchart LR
    subgraph HOST["Poste hôte"]
        SRC["Code Scala"] --> SBT["sbt package"] --> JAR["JAR dans target/"]
        BROWSER["Navigateur"] --> DASH["Streamlit Analytics<br/>localhost:8501"]
        BROWSER --> PRED["Streamlit ML<br/>localhost:8502"]
        ML["Python : entraînement"] --> MODEL["Joblib local"] --> PRED
        ENV[".env"]
    end
    subgraph NET["Docker Compose — spark-net"]
        subgraph MASTER["Conteneur spark-master"]
            SUB["spark-submit / Driver"]
            SM["Master Standalone<br/>7077"]
        end
        W1["spark-worker-1<br/>2 cœurs / 2 GiB<br/>Executor"]
        W2["spark-worker-2<br/>2 cœurs / 2 GiB<br/>Executor"]
        AF["Airflow optionnel<br/>standalone :8083"]
        AV["Volume airflow-home"]
        SOCK["Socket Docker"]
        R[("RustFS<br/>9000")]
        P[("PostgreSQL<br/>5432")]
        RV["Volume rustfs-data"]
        PV["Volume postgres-data"]
        SM -->|Allocation| W1
        SM -->|Allocation| W2
        AF --- AV
        AF -.-> SOCK
        SOCK -.->|docker exec| SUB
        SOCK -.->|docker exec / psql| P
        SUB -->|Soumission| SM
        SUB <-->|Pilotage des tâches| W1
        SUB <-->|Pilotage des tâches| W2
        SUB <-->|S3A / métadonnées| R
        SUB <-->|JDBC| P
        W1 <-->|S3A| R
        W2 <-->|S3A| R
        W1 -->|JDBC| P
        W2 -->|JDBC| P
        R --- RV
        P --- PV
    end
    JAR -->|Montage /workspace| SUB
    ENV -.->|Compose et configuration Scala| SUB
    ENV -.->|Paramètres de connexion| DASH
    DASH -->|Port publié 5432 / SQL| P
    R -->|Port publié 9000 / S3| ML
    ENV -.-> ML
    BROWSER -->|Port publié 8083| AF
```

Les deux workers déclarent au total **4 cœurs et 4 GiB**. Le script demande des executors de 2 cœurs et 1 GiB chacun, avec un maximum de 4 cœurs pour l'application. L'allocation effective se vérifie dans l'interface Spark.

Dans l'exercice 1, le transfert HTTP et la copie vers RustFS sont effectués par le driver ; c'est la relecture et le comptage Spark qui bénéficient du cluster. Dans l'exercice 2, les transformations DataFrame et les écritures Spark sont distribuées. Il ne s'agit pas d'un cluster Hadoop HDFS/YARN : le stockage repose sur RustFS et le gestionnaire de ressources est Spark Standalone.

## Les exercices

| Exercice | Rôle | Entrée | Sortie | État |
|---|---|---|---|---|
| 1 — Data Retrieval | Téléchargement et collecte | Parquet NYC TLC | `data/raw/` et `nyc-raw` | Terminé |
| 2 — Data Ingestion | Contrat de données, validation, transformation et chargement | `nyc-raw` | `nyc-clean` et `nyc_dw` | Terminé |
| 3 — SQL OLAP | Modélisation multidimensionnelle et référentiels | Dictionnaire TLC et zones | Schéma en flocon PostgreSQL | Terminé |
| 4 — Data Visualisation | Analyse décisionnelle | `nyc_dw` | Dashboard Streamlit | Terminé |
| 5 — Machine Learning | Entraînement et inférence du prix | `nyc-clean` | Modèle Joblib, CLI et Streamlit | Terminé |
| 6 — Orchestration | Planification et supervision des jobs | Jobs du pipeline | DAG Airflow, logs et métriques | Terminé — run manuel validé |

### 1 — Collecter les données

Le module [`exo1_data_retrieval/`](exo1_data_retrieval/) télécharge le fichier mensuel `yellow_tripdata_AAAA-MM.parquet` depuis NYC TLC.

- Mode classique : téléchargement dans `data/raw/`, puis envoi dans le bucket `nyc-raw`.
- Mode `--direct` : copie du flux HTTP vers RustFS, sans écriture dans `data/raw/`.
- Dans les deux cas, Spark relit l'objet et compte les courses pour contrôler la collecte.

### 2 — Contrôler et intégrer les données

Le module [`exo2_data_ingestion/`](exo2_data_ingestion/) lit les données brutes via S3A. `Contrat.scala` vérifie les colonnes, leurs types, les valeurs nulles, les domaines autorisés, les dates, les distances et les montants selon le contrat documenté. Les lignes conformes sont conservées et les motifs de rejet sont agrégés dans les logs.

`Main.scala` écrit ensuite les courses conformes dans `nyc-clean`, relit le résultat et vérifie le comptage. `Entrepot.scala` transforme les mêmes courses pour PostgreSQL, calcule notamment la durée en minutes, complète `dim_date` puis charge `fait_course` par JDBC. Les faits du mois sont remplacés lors d'une réexécution réussie.

Le Parquet propre produit par Spark est un **préfixe/dossier contenant des fichiers `part-*.parquet`**, et non nécessairement un seul objet, même si son nom se termine par `.parquet`. Le lecteur Python du ML lit le dataset complet.

Voir le [contrat de données](docs/contrat-donnees.md) pour les règles et leurs justifications. Des valeurs extrêmes peuvent rester conformes au contrat : le module ML applique son propre périmètre, sans modifier le Data Lake ni le Data Warehouse.

### 3 — Modéliser l'entrepôt analytique

PostgreSQL stocke une table de faits et sept dimensions organisées en **flocon**. Le grain est une course conforme. Les dimensions géographiques sont normalisées ; `dim_zone` est utilisée à la fois pour le lieu de départ et celui d'arrivée.

```mermaid
erDiagram
    dim_date ||--o{ fait_course : "date_id"
    dim_vendeur ||--o{ fait_course : "vendor_id"
    dim_code_tarif ||--o{ fait_course : "rate_code_id"
    dim_type_paiement ||--o{ fait_course : "payment_type_id"
    dim_zone ||--o{ fait_course : "pu_location_id"
    dim_zone ||--o{ fait_course : "do_location_id"
    dim_arrondissement ||--o{ dim_zone : "arrondissement_id"
    dim_zone_service ||--o{ dim_zone : "zone_service_id"

    fait_course {
        bigint course_id PK
        int date_id FK
        smallint vendor_id FK
        smallint pu_location_id FK
        smallint do_location_id FK
        smallint rate_code_id FK
        smallint payment_type_id FK
        timestamp pickup_datetime
        timestamp dropoff_datetime
        numeric trip_distance
        numeric duree_minutes
        numeric total_amount
    }
    dim_date {
        int date_id PK
        date date_complete
        smallint annee
        smallint trimestre
        smallint mois
        smallint jour
        smallint jour_semaine
        boolean est_weekend
    }
    dim_zone {
        smallint location_id PK
        varchar nom
        smallint arrondissement_id FK
        smallint zone_service_id FK
    }
    dim_arrondissement {
        smallint arrondissement_id PK
        varchar nom
    }
    dim_zone_service {
        smallint zone_service_id PK
        varchar nom
    }
    dim_vendeur {
        smallint vendor_id PK
        varchar nom
    }
    dim_code_tarif {
        smallint rate_code_id PK
        varchar libelle
    }
    dim_type_paiement {
        smallint payment_type_id PK
        varchar libelle
    }
```

Le diagramme présente les clés et les mesures principales, sans reproduire toutes les colonnes monétaires de `fait_course`. Le DDL complet, les contraintes et les index sont dans [`creation.sql`](exo3_sql_olap/creation.sql). [`insertion.sql`](exo3_sql_olap/insertion.sql) peuple les six dimensions de référence. La dimension temporelle et la table de faits sont alimentées par l'exercice 2. Voir aussi la [justification du modèle](docs/modele.md).

### 4 — Visualiser les données

Le dashboard [`exo4_dashboard/`](exo4_dashboard/) est une application Streamlit exécutée sur l'hôte. Il interroge PostgreSQL avec Psycopg et utilise Plotly pour présenter les agrégats. Les requêtes sont centralisées dans `queries.sql`, puis converties en requêtes paramétrées par `queries.py` ; les millions de lignes de faits ne sont pas chargés dans Python.

Quatre KPI : nombre de courses, montant total facturé, prix moyen et distance moyenne. Deux filtres communs : dates de prise en charge (bornes inclusives) et arrondissement de départ. Le cache expire après cinq minutes et peut être vidé manuellement.

La finalisation (PR #81) centralise les sept requêtes SQL, dont quatre agrégats métier, et les paramètres communs. Les résultats sont présentés en grille 2 × 2 ; le détail des moyens de paiement est disponible sous le diagramme en anneau. Les sélections sans données sont signalées sans produire de graphique trompeur.

```mermaid
flowchart LR
    UI["Streamlit : filtres de dates et arrondissement"] --> PARAM["queries.py : paramètres Psycopg"]
    SQL["queries.sql : source commune"] --> PARAM
    PARAM --> DB["PostgreSQL : jointures et agrégations"]
    DB --> CACHE["Agrégats mis en cache 300 s"]
    CACHE --> KPI["4 KPI"]
    CACHE --> PLOT["4 graphiques Plotly"]
    CACHE --> DETAIL["Détail des paiements"]
```

**KPI observés pour janvier 2024 :** 2 724 055 courses, 74 662 123,40 USD facturés, prix moyen de 27,41 USD et distance moyenne de 3,30 miles. Le graphique horaire montre un pic vers 18 h et un creux vers 4 h.

| Question métier | Visualisation |
|---|---|
| À quelles heures la demande est-elle la plus forte ? | [Courses par heure](docs/dashboard/01-frequentation-horaire.png) |
| Quels arrondissements concentrent les prises en charge ? | [Courses par arrondissement](docs/dashboard/02-arrondissements.png) |
| Comment évoluent les montants facturés ? | [Montants quotidiens](docs/dashboard/03-montants-quotidiens.png) |
| Quels moyens de paiement sont utilisés ? | [Répartition des paiements](docs/dashboard/04-moyens-paiement.png) |

<details>
<summary>Voir les quatre captures du dashboard</summary>

![Fréquentation horaire](docs/dashboard/01-frequentation-horaire.png)

![Courses par arrondissement](docs/dashboard/02-arrondissements.png)

![Montants quotidiens](docs/dashboard/03-montants-quotidiens.png)

![Moyens de paiement](docs/dashboard/04-moyens-paiement.png)

</details>

Le montant total facturé est la somme de `total_amount` des courses conformes. Il ne correspond pas au revenu net des chauffeurs ni à l'ensemble des courses NYC TLC. La [conception du dashboard](docs/conception-dashboard.md) décrit les choix métier et techniques.

### 5 — Prédire le prix

Le module [`exo5_ml_prediction_service/`](exo5_ml_prediction_service/) lit les Parquets conformes de RustFS avec PyArrow et prédit `total_amount` (USD). Les entrées sont la distance estimée (distance historique utilisée comme proxy à l'entraînement), le nombre de passagers, les zones TLC de départ et d'arrivée, et la date/heure locale de prise en charge. Les composantes du prix et l'heure réelle d'arrivée sont exclues pour éviter les fuites de cible. Les zones sont catégorielles ; l'heure est représentée de façon cyclique.

```mermaid
flowchart TD
    S3[("nyc-clean / Parquet")] --> L["PyArrow : data_loader.py"] --> F["Contrôles ML : preprocessing.py"]
    F --> SPLIT["Split chronologique"]
    SPLIT --> TR["Train : 1–24 janvier"]
    SPLIT --> TE["Test final : 25–31 janvier"]
    TR --> INNER["Train interne : 1–19 janvier"]
    TR --> VAL["Validation : 20–24 janvier"]
    INNER --> FIT["Ridge et HistGradientBoosting"]
    FIT --> SEL["Choix par RMSE de validation"]
    VAL --> SEL
    SEL --> REFIT["Réentraînement sur tout le train"]
    TR --> REFIT
    TR --> BASE["Baseline : moyenne du train"]
    BASE --> EVAL["RMSE et MAE sur test final"]
    REFIT --> EVAL
    TE --> EVAL
    REFIT --> SAVE["model.joblib"]
    EVAL --> MET["metrics.json"]
    SAVE --> INF["predict.py"]
    X["Nouvelle course"] --> INF
    INF --> UI["CLI / Streamlit :8502"]
```

Le périmètre ML impose une distance strictement positive, au plus 100 miles et de 1 à 8 passagers. Ces bornes sont des hypothèses métier, non des limites officielles TLC. Les 36 exclusions sur 2 724 055 courses propres sont comptabilisées ; aucune exclusion fondée sur le prix ou l'erreur de prédiction. La sélection du modèle est faite sur validation chronologique, sans utiliser le test final.

| Mesure (janvier 2024) | Résultat observé |
|---|---:|
| Fichiers Parquet lus | 3 |
| Courses propres lues | 2 724 055 |
| Courses exclues du périmètre ML | 36 |
| Courses retenues | 2 724 019 |
| Train interne (1–19 janvier) | 1 628 011 |
| Validation (20–24 janvier) | 443 071 |
| Train final / test | 2 071 082 / 652 937 |
| RMSE baseline (test) | 20,8190 USD |
| RMSE Ridge (validation) | 6,3781 USD |
| RMSE Histogram Gradient Boosting (validation) | 5,8150 USD |
| RMSE du modèle retenu (test) | **5,8689 USD** |
| MAE (test) | 2,7994 USD |
| Réduction relative de RMSE | 71,81 % |

Le seuil de 10 USD est atteint sur ce jeu de test. L'artefact Joblib a été rechargé avec succès. Une course de référence (27 janvier 2024 à 18 h 30, 5,2 miles, deux passagers, zones 161 et 236) donne **38,77 USD**. Ces mesures reposent sur la distance réelle historique ; elles ne prouvent ni la précision avec une distance estimée imparfaite, ni la généralisation à d'autres mois. L'inférence ne nécessite aucune connexion active aux services Docker. L'interface utilise le référentiel des 265 zones issu du SQL versionné.

La PR #82 intègre les scripts de lecture, validation, baseline, entraînement et inférence, le référentiel des zones, les tests et la démonstration Streamlit. Le modèle sélectionné est **Histogram Gradient Boosting** ; le modèle Ridge sert de comparateur. Les encodeurs des zones sont appris sur le train ; la cible et ses composantes ne sont pas fournies au modèle.

![Interface de prédiction Streamlit](docs/ml/01-prediction.png)

Voir le [README ML](exo5_ml_prediction_service/README.md), les [résultats détaillés](docs/ml/README.md) et les [métriques JSON de l’entraînement](docs/ml/metrics-2024-01.json).

### 6 — Orchestrer automatiquement les traitements (facultatif)

Le module [`exo6_orchestration/`](exo6_orchestration/) ajoute Airflow 3.4.1 en mode standalone via un overlay Compose. Il réutilise le script de soumission des jobs Scala ; Spark conserve le calcul distribué. Le DAG est planifié le 15 de chaque mois à 03:00 UTC, avec un décalage de trois mois pour laisser le temps à la source TLC de publier le dataset. Un mois peut aussi être choisi manuellement. Un seul run est actif à la fois, sans rattrapage automatique.

```mermaid
flowchart LR
    A["Mois manuel ou calendrier"] --> B["choisir_mois"]
    B --> C["collecte_spark — exo 1"]
    C --> D["ingestion_spark — exo 2"]
    D --> E["verifier_sorties — SQL"]
    E --> F["Logs, XCom, compteurs et durées"]
```

Après compilation des JAR et initialisation du pipeline, depuis la racine :

```console
docker compose -f docker-compose.yml -f docker-compose.airflow.yml up -d --build
```

Ouvrir http://localhost:8083 et déclencher `nyc_taxi_integration` avec le mois `2024-01`. La collecte utilise `--direct` et l'ingestion réutilise le job Spark de l'exercice 2. La dernière tâche vérifie les compteurs du job, la relecture du Parquet propre et le comptage PostgreSQL indépendant via psql. Elle publie les résultats dans les journaux et XCom.

**Recette réelle du 14 décembre 2026 :** les quatre tâches ont réussi. Les métriques XCom observées sont les suivantes :

| Indicateur | Valeur observée |
|---|---:|
| Mois | 2024-01 |
| Courses brutes | 2 964 624 |
| Courses conformes | 2 724 055 |
| Courses rejetées | 240 569 |
| Taux de rejet | 8,1147 % |
| Parquet propre relu | 2 724 055 |
| Data Warehouse / contrôle SQL | 2 724 055 |
| Jours actifs | 31 |
| Collecte | 14,87 s |
| Ingestion | 105,49 s |
| Vérification | 0,87 s |
| Temps cumulé des commandes mesurées | **121,23 s** |

Le temps cumulé ne représente pas la durée totale du DAG : il exclut notamment la sélection du mois et l'ordonnancement. Ces mesures concernent un seul run sur le poste du groupe, pas un benchmark. Les comptages concordent après réexécution de janvier 2024 ; cela ne garantit pas une atomicité entre les deux destinations.

<details>
<summary>Voir les trois preuves de validation Airflow</summary>

![Quatre tâches réussies](docs/orchestration/01-dag-success.png)

![Métriques XCom](docs/orchestration/02-metriques.webp)

![Planification mensuelle](docs/orchestration/03-planification.webp)

</details>

La planification `0 3 15 * *` est active : le prochain créneau affiché lors de la recette était le 15 décembre 2026 à 04 h 00 (heure de Paris, soit 03 h 00 UTC). Le succès manuel et la configuration du calendrier sont prouvés ; le premier run automatique n'a pas encore été observé. Le décalage de trois mois ne garantit pas que le fichier TLC soit publié. Airflow ne réentraîne pas le modèle ML.

Consulter le [guide Airflow](exo6_orchestration/README.md) et les [preuves de validation](docs/orchestration/README.md). L'interface est limitée à localhost car le socket Docker est monté dans le conteneur Airflow. Cette configuration est réservée à un environnement pédagogique de confiance. DataHub reste hors périmètre.

## Stack technique

| Composant | Technologie | Rôle |
|---|---|---|
| Infrastructure | Docker Compose | Réseau et services reproductibles |
| Collecte / ETL | Scala 2.13.18, sbt 1.12.12 | Code, compilation et packaging |
| Calcul distribué | Apache Spark 4.2.0 | DataFrames, validation et chargement |
| Stockage objet | RustFS (`rustfs/rustfs:latest`), S3A | Data Lake brut et propre |
| Format de données | Apache Parquet | Stockage colonnaire |
| Entrepôt | PostgreSQL 16, JDBC | Tables de faits et dimensions |
| Dashboard | Python ≥ 3.12, uv, Streamlit, Plotly | Interface et visualisations |
| Accès SQL | Psycopg, pandas | Exécution SQL et agrégats |
| Machine Learning | PyArrow, NumPy, pandas, scikit-learn, Joblib | Lecture Parquet, entraînement, sauvegarde et inférence |
| Qualité Python ML | pytest, Flake8, Pyment | Tests et documentation NumpyDoc |
| Orchestration facultative | Apache Airflow 3.4.1, Docker CLI | Planification, logs, vérification des jobs |
| Configuration | `.env`, `Config.scala`, python-dotenv | Paramètres partagés |
| Tests | ScalaTest, pytest, psql | Tests unitaires et intégration |

Les versions Scala/Spark et les images Docker sont définies dans [`.env`](.env). Les dépendances Python sont verrouillées séparément dans les fichiers `uv.lock` des modules [dashboard](exo4_dashboard/uv.lock) et [ML](exo5_ml_prediction_service/uv.lock). Le tag `latest` de RustFS est flottant : ce composant n'est pas figé à un digest dans la configuration actuelle.

## Organisation du dépôt

```text
.
├── .env                              # Configuration commune
├── docker-compose.yml                 # RustFS, PostgreSQL, Spark Master et workers
├── docker-compose.airflow.yml          # Extension facultative Airflow
├── config/
│   └── Config.scala                   # Configuration Scala partagée
├── scripts/
│   └── submit-spark.sh                # Soumission Spark distribuée
├── exo1_data_retrieval/
│   ├── build.sbt
│   └── src/main/scala/Main.scala
├── exo2_data_ingestion/
│   ├── build.sbt
│   ├── src/main/scala/
│   │   ├── Main.scala
│   │   ├── Contrat.scala
│   │   └── Entrepot.scala
│   └── src/test/scala/MainSpec.scala
├── exo3_sql_olap/
│   ├── creation.sql
│   └── insertion.sql
├── exo4_dashboard/
│   ├── app.py
│   ├── database.py
│   ├── queries.py
│   ├── queries.sql
│   ├── pyproject.toml
│   ├── uv.lock
│   └── tests/test_queries.py
├── exo5_ml_prediction_service/        # Prédiction du prix
│   ├── config.py / data_loader.py
│   ├── preprocessing.py / baseline.py
│   ├── model.py / train.py / predict.py
│   ├── app.py / zones.py
│   ├── pyproject.toml / uv.lock
│   ├── tests/
│   └── models/                       # Artefacts locaux générés, ignorés par Git
├── exo6_orchestration/                # DAG Airflow, tests et guide
├── docs/                             # Contrat, modèle, validations et captures
├── data/raw/                         # Données locales, générées et ignorées par Git
├── AGENTS.md                         # Conventions de développement
└── README.md
```

Le fichier historique `spark-defaults.conf` est conservé dans le dépôt, mais n'est pas utilisé par la recette de lancement actuelle. La configuration Spark/S3A est construite par `Config.scala` et le script de soumission.

## Installation et configuration

### 1. Prérequis

- Git et Docker avec Docker Compose v2 (Docker Desktop sous Windows/macOS).
- JDK 17 ou 21 ; sbt disponible dans le terminal. Ne pas supprimer les options JVM `--add-opens` des projets Scala.
- [uv](https://docs.astral.sh/uv/) pour les modules Python ; une version de Python compatible avec `requires-python` du projet dashboard (≥ 3.12). uv peut gérer l'installation de Python si nécessaire.
- Accès Internet aux dépôts d'images, aux dépendances Maven/Python et à la source NYC TLC.
- Espace disque pour les images, les volumes, les dépendances et les datasets. Prévoir davantage de mémoire Docker que les 4 GiB déclarés par les workers, afin de laisser de la place au driver, à PostgreSQL et à RustFS (par exemple 8 GiB si le poste le permet).

Sous Windows, Docker Desktop utilise généralement WSL 2. Si WSL n'est pas installé, ouvrir un PowerShell administrateur et exécuter `wsl --install --no-distribution`, puis redémarrer si demandé. Utiliser **CMD ou PowerShell** pour sbt, pas Git Bash si sbt n'y est pas accessible.

Vérifier les outils :

```console
git --version
docker --version
docker compose version
java -version
uv --version
```

La compilation des modules ci-dessous vérifie également sbt et le JDK. En cas de besoin, `uv python install 3.12` installe un interpréteur compatible.

### 2. Récupérer le dépôt

Sur un nouveau poste :

```console
git clone https://github.com/EmineOA/projet_big_data_cytech_26.git
cd projet_big_data_cytech_26
```

Sur un dépôt existant, vérifier d'abord que le travail local est enregistré :

```console
git status
git switch main
git pull --ff-only origin main
```

Toutes les commandes Docker suivantes se lancent depuis la racine du dépôt. Les commandes sbt et uv se lancent depuis le module concerné.

### 3. Configuration centralisée

Le fichier [`.env`](.env) est déjà fourni avec des valeurs de développement local. Il est lu par Docker Compose, les modules Scala et les modules Python (dashboard et entraînement ML). Il ne faut pas recopier les identifiants dans le code ou ajouter de vrais secrets dans Git.

| Paramètre | Valeur par défaut / rôle |
|---|---|
| `NYC_DEFAULT_MONTH` | `2024-01` |
| `NYC_FILE_PREFIX` | `yellow_tripdata_` |
| `DATA_RAW_DIR` | `./data/raw` |
| `PROJECT_CONTAINER_ROOT` | `/workspace` |
| `CONTAINER_RAW_DIR` | `/data/raw` |
| `RAW_BUCKET`, `CLEAN_BUCKET` | `nyc-raw`, `nyc-clean` |
| `HOST_ADDRESS` | `localhost` (accès depuis l'hôte) |
| `POSTGRES_DB` | `nyc_dw` |
| `SPARK_WORKER_CORES`, `SPARK_WORKER_MEMORY` | `2`, `2g` par worker |
| `SPARK_EXECUTOR_CORES`, `SPARK_EXECUTOR_MEMORY` | `2`, `1g` par executor |

Les identifiants de développement sont dans les clés `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `POSTGRES_USER` et `POSTGRES_PASSWORD`. Le compte RustFS de démonstration utilise `rustfsadmin` / `rustfsadmin` ; PostgreSQL utilise `postgres` / `postgres` par défaut. Ne pas exposer cette configuration sur un réseau public.

#### Adresses des services

| Service | Depuis le poste hôte | Depuis `spark-net` |
|---|---|---|
| RustFS API S3 | `http://localhost:9000` | `http://rustfs:9000` |
| RustFS console | [localhost:9001](http://localhost:9001) | `http://rustfs:9001` |
| PostgreSQL | `localhost:5432` | `postgres:5432` |
| Spark Master | `spark://localhost:7077` (port publié) | `spark://spark-master:7077` |
| Spark Master UI | [localhost:8080](http://localhost:8080) | `http://spark-master:8080` |
| Spark Worker 1 UI | [localhost:8081](http://localhost:8081) | `http://spark-worker-1:8081` |
| Spark Worker 2 UI | [localhost:8082](http://localhost:8082) | `http://spark-worker-2:8081` |
| Streamlit Analytics (sur l'hôte) | [localhost:8501](http://localhost:8501) | Non déployé dans Compose |
| Streamlit ML (sur l'hôte) | [localhost:8502](http://localhost:8502) | Non déployé dans Compose |

Les adresses sont celles des valeurs par défaut. En cas de conflit, modifier le port **publié** correspondant dans `.env` (par exemple `POSTGRES_HOST_PORT=5433`) puis relancer Compose. Les ports internes et publiés n'ont pas besoin d'être identiques. Dans un conteneur, `localhost` désigne ce conteneur et non le PC.

## Tutoriel : lancer le pipeline

Les exemples utilisent janvier 2024 et les valeurs par défaut de `.env`. Pour une autre période, remplacer `2024-01` par le mois voulu, puis adapter les dates des requêtes de vérification. Pour des identifiants ou des chemins personnalisés, adapter également les commandes qui mentionnent explicitement leurs valeurs par défaut.

### Étape 1 — Démarrer l'infrastructure

Depuis la racine, créer le dossier de données s'il n'existe pas.

Windows CMD :

```cmd
if not exist data\raw mkdir data\raw
```

PowerShell ou Linux/macOS, respectivement : `New-Item -ItemType Directory -Force data/raw` ou `mkdir -p data/raw`.

```console
docker compose config --quiet
docker compose up -d
docker compose ps
```

Les cinq services doivent être actifs : `rustfs`, `postgres`, `spark-master`, `spark-worker-1`, `spark-worker-2`. La commande `config --quiet` vérifie la configuration ; elle ne teste pas la disponibilité des services.

Ouvrir [Spark Master](http://localhost:8080) : les deux workers doivent être `ALIVE`, avec 4 cœurs et 4 GiB déclarés au total. Tester PostgreSQL :

```console
docker compose exec postgres psql -U postgres -d nyc_dw -c "SELECT 1;"
```

Attendu : `1`. Si le service vient juste de démarrer et n'est pas prêt, vérifier ses logs puis réessayer.

### Étape 2 — Créer le bucket brut

Ouvrir [la console RustFS](http://localhost:9001), se connecter avec les identifiants du `.env` et créer le bucket `nyc-raw` s'il n'existe pas déjà. Le nom `nyc_raw` du sujet n'est pas accepté par le stockage S3. Ne pas recréer ni supprimer les buckets existants.

Le bucket `nyc-clean` est créé par l'exercice 2 s'il manque.

### Étape 3 — Préparer le Data Warehouse (exo 3)

Cette étape précède l'ingestion, même si elle correspond au troisième exercice. Sur un volume PostgreSQL neuf, `creation.sql` puis `insertion.sql` sont exécutés automatiquement par le conteneur.

Vérifier :

```console
docker compose exec postgres psql -U postgres -d nyc_dw -c "\dt"
docker compose exec postgres psql -U postgres -d nyc_dw -c "SELECT COUNT(*) FROM dim_zone;"
```

Attendu : **8 tables** et **265 zones**. Sur un volume déjà initialisé auquel il manque les tables ou les référentiels, exécuter explicitement les scripts (ils sont rejouables pour le schéma actuel) :

```console
docker compose exec postgres psql -U postgres -d nyc_dw -v ON_ERROR_STOP=1 -f /docker-entrypoint-initdb.d/creation.sql
docker compose exec postgres psql -U postgres -d nyc_dw -v ON_ERROR_STOP=1 -f /docker-entrypoint-initdb.d/insertion.sql
```

`dim_date` et `fait_course` restent vides tant que le job d'ingestion n'a pas chargé de données.

### Étape 4 — Collecter les données (exo 1)

Compiler depuis le module Scala, puis revenir à la racine :

```console
cd exo1_data_retrieval
sbt clean package
cd ..
```

Soumettre au cluster :

```console
docker compose exec spark-master bash /workspace/scripts/submit-spark.sh exo1 2024-01
```

Le script trouve le JAR sous `target/scala-2.13/` et résout les dépendances Spark/S3A nécessaires. Le premier lancement nécessite un accès aux dépôts Maven depuis le conteneur.

Sorties attendues pour janvier 2024 :

```text
Spark Master : spark://spark-master:7077
Téléchargé en local : /data/raw/yellow_tripdata_2024-01.parquet
OK : s3a://nyc-raw/yellow_tripdata_2024-01.parquet contient 2964624 courses
```

Vérifier également la présence du fichier dans `data/raw/` sur le PC et de l'objet dans `nyc-raw`. Sur Spark Master, retrouver l'application `Exo1 - NYC Data Retrieval` et contrôler ses executors pendant le job ou son état terminé.

Pour tester le mode direct :

```console
docker compose exec spark-master bash /workspace/scripts/submit-spark.sh exo1 2024-01 --direct
```

Il écrase l'objet du même mois dans RustFS sans réécrire le fichier local. Comparer, si nécessaire, la date de modification ou le hash du fichier local avant et après le test.

### Étape 5 — Nettoyer et alimenter les deux destinations (exo 2)

S'assurer que le parquet brut du mois est présent et que les tables SQL existent. Lancer les tests et compiler :

```console
cd exo2_data_ingestion
sbt clean test package
cd ..
```

Attendu : **34 tests ScalaTest réussis**. Soumettre ensuite le job unique :

```console
docker compose exec spark-master bash /workspace/scripts/submit-spark.sh exo2 2024-01
```

Contrôler dans les logs :

```text
Spark Master : spark://spark-master:7077
Lignes lues : 2964624
Lignes valides : 2724055
Lignes rejetées : 240569 (8,1 %)
```

Le séparateur décimal de la proportion peut varier selon la locale JVM. Les lignes `Branche 1 OK` et `Branche 2 OK` doivent annoncer chacune 2 724 055 courses pour janvier 2024. La console RustFS doit montrer le dataset `nyc-clean/yellow_tripdata_2024-01.parquet/` et ses fichiers de partition. Le job compte les lignes du dataset propre après écriture.

Vérifier la base analytique :

```console
docker compose exec postgres psql -U postgres -d nyc_dw -c "SELECT COUNT(*) FROM fait_course WHERE date_id BETWEEN 20240101 AND 20240131;"
docker compose exec postgres psql -U postgres -d nyc_dw -c "SELECT COUNT(*) FROM dim_date WHERE annee = 2024 AND mois = 1;"
```

Attendu : `2724055` faits et `31` dates. Le nombre de dates ajoutées dans le log peut être nul si elles existent déjà.

### Étape 6 — Démarrer le dashboard (exo 4)

Une fois PostgreSQL alimenté :

```console
cd exo4_dashboard
uv sync --locked
uv run pytest
uv run streamlit run app.py --server.port 8501
```

Ouvrir [http://localhost:8501](http://localhost:8501). Le navigateur doit afficher les KPI, les deux filtres et les quatre graphiques. Sélectionner la période du 01/01/2024 au 31/01/2024 et tous les arrondissements pour reproduire les résultats de référence. Le dashboard est lancé localement, pas dans un sixième conteneur Docker.

Pour tester les filtres, sélectionner une seule date puis un arrondissement, vérifier la cohérence de tous les KPI et graphiques, rétablir les filtres et cliquer sur Actualiser les données.

Arrêter Streamlit avec `Ctrl+C` dans le terminal, puis `cd ..` pour revenir à la racine. Pour garder Analytics ouvert pendant la démo ML, ouvrir plutôt un second terminal à la racine.

### Étape 7 — Entraîner et utiliser le modèle (exo 5)

Après l'étape 5, le dataset `nyc-clean` doit être disponible. Depuis la racine :

```console
cd exo5_ml_prediction_service
uv sync --locked
uv run pytest -q
uv run flake8
uv run python data_loader.py --month 2024-01 --expect-count 2724055
uv run python baseline.py --month 2024-01
uv run python train.py --month 2024-01 --threads 4
uv run python predict.py --pickup 2024-01-27T18:30:00 --distance 5.2 --passengers 2 --pu 161 --do 236
uv run streamlit run app.py --server.port 8502
```

Ouvrir [http://localhost:8502](http://localhost:8502) et soumettre le formulaire. Le modèle et les métriques sont générés dans `models/` (ignoré par Git). Un nouveau poste doit entraîner le modèle une fois ; ensuite le CLI et Streamlit le rechargent sans réentraînement. Utiliser uniquement des artefacts Joblib de confiance. Pour les vérifications Pyment et les cas invalides, suivre le [README ML](exo5_ml_prediction_service/README.md). Arrêter Streamlit avec `Ctrl+C`, puis `cd ..`.

### Étape 8 — Planifier et superviser le pipeline (exo 6)

Airflow est facultatif pour lancer les exercices précédents. Depuis la racine, avec Docker Desktop actif, `nyc-raw` créé, PostgreSQL initialisé et les JAR des deux modules Scala compilés :

```console
docker compose -f docker-compose.yml -f docker-compose.airflow.yml config --quiet
docker compose -f docker-compose.yml -f docker-compose.airflow.yml up -d --build
docker compose -f docker-compose.yml -f docker-compose.airflow.yml ps
docker compose -f docker-compose.yml -f docker-compose.airflow.yml exec airflow docker version
docker compose -f docker-compose.yml -f docker-compose.airflow.yml exec airflow airflow dags list-import-errors
docker compose -f docker-compose.yml -f docker-compose.airflow.yml exec airflow airflow dags list
```

Six conteneurs sont attendus. Pour récupérer le mot de passe de démonstration :

```console
docker compose -f docker-compose.yml -f docker-compose.airflow.yml exec airflow cat /opt/airflow/simple_auth_manager_passwords.json.generated
```

Ouvrir http://localhost:8083, se connecter avec `admin` et le mot de passe généré (ne pas le versionner ni le montrer sur une capture). Sélectionner `nyc_taxi_integration`, l'activer, puis cliquer sur **Déclencher** et choisir `month = 2024-01`. Ne pas lancer un autre job d'ingestion simultanément. Dans la vue du run, les quatre tâches doivent passer à `success`. Cliquer sur `verifier_sorties`, puis **Journaux** ou **XCom → return_value** pour contrôler les métriques. La vue liste des DAGs affiche la prochaine exécution. Laisser le DAG en pause après démonstration si aucune ingestion planifiée n'est souhaitée.

### Ordre d'exécution récapitulatif

```mermaid
flowchart TD
    A["Cloner le dépôt et vérifier les outils"] --> B["docker compose up -d"]
    B --> C["Vérifier les 2 workers et PostgreSQL"]
    C --> D["Créer nyc-raw si absent"]
    D --> E["Vérifier / initialiser le schéma SQL"]
    E --> F["Compiler et soumettre exo 1"]
    F --> G["Vérifier le Parquet brut"]
    G --> H["Tester, compiler et soumettre exo 2"]
    H --> I["Vérifier nyc-clean et fait_course"]
    I --> J["uv sync + pytest"]
    J --> K["Lancer Streamlit Analytics et tester les filtres"]
    I --> L["ML : uv sync + tests + lecture RustFS"]
    L --> M["Baseline puis entraînement et sauvegarde"]
    M --> N["Inférence CLI et Streamlit ML"]
    I --> O["Option : démarrer Airflow"]
    O --> P["Déclencher un run et vérifier XCom"]
```

### Alternative — exécuter Scala en mode local

Pour le développement et le diagnostic, `sbt run` reste possible. Lancer RustFS et PostgreSQL depuis la racine, puis exécuter depuis le module approprié :

```console
docker compose up -d rustfs postgres
cd exo1_data_retrieval
sbt "run 2024-01"
sbt "run 2024-01 --direct"
cd ..
cd exo2_data_ingestion
sbt "run 2024-01"
cd ..
```

Les deux modes utilisent `.env`. Le mode local se connecte aux ports de l'hôte et utilise `local[*]` par défaut ; il ne valide pas l'utilisation des workers Docker. Pour la démonstration du calcul distribué, privilégier la recette `spark-submit`.

## Tests et vérifications

### 1. Tests unitaires

| Module | Commande (depuis le module) | Résultat de référence | Périmètre |
|---|---|---|---|
| Exo 1 | `sbt clean package` | Compilation réussie | Pas de suite de tests dédiée actuellement ; test d'intégration par collecte et relecture |
| Exo 2 | `sbt clean test package` | 34 tests réussis | Contrat, contrôles et transformations du pipeline |
| Exo 4 | `uv sync --locked` puis `uv run pytest` | 12 tests réussis | Chargement des requêtes, paramètres, dates et filtres |
| Exo 5 | `uv sync --locked`, `uv run pytest -q`, `uv run flake8` | 65 tests observés avant la démo ; recette finale (68 attendus) confirmée par le membre | Lecture, validation, split, modèles, inférence et référentiel TLC |
| Exo 6 (depuis la racine) | `uv run --project exo5_ml_prediction_service python -m unittest discover -s exo6_orchestration/tests -v` | 18 tests réussis en préparation ; run réel attesté par les captures | Calendrier, commandes, compteurs, erreurs |

Les tests Python du dashboard sont des tests unitaires des requêtes et paramètres ; ils ne prouvent pas à eux seuls la connexion PostgreSQL ou le rendu du navigateur. Les étapes suivantes complètent cette validation.

### 2. Requêtes SQL de contrôle

Depuis la racine :

```console
docker compose exec postgres psql -U postgres -d nyc_dw -c "\dt"
docker compose exec postgres psql -U postgres -d nyc_dw -c "SELECT COUNT(*) FROM dim_zone;"
docker compose exec postgres psql -U postgres -d nyc_dw -c "SELECT COUNT(*) FROM fait_course WHERE date_id BETWEEN 20240101 AND 20240131;"
docker compose exec postgres psql -U postgres -d nyc_dw -c "SELECT COUNT(*) FROM dim_date WHERE annee = 2024 AND mois = 1;"
```

Contrôle des KPI (janvier 2024) :

```console
docker compose exec postgres psql -U postgres -d nyc_dw -c "SELECT COUNT(*) AS courses, ROUND(SUM(total_amount), 2) AS montant_total, ROUND(AVG(total_amount), 2) AS prix_moyen, ROUND(AVG(trip_distance), 2) AS distance_moyenne FROM fait_course WHERE date_id BETWEEN 20240101 AND 20240131;"
```

Tester ensuite **les requêtes réellement utilisées par l'application**. La variable `arrondissement_id=0` signifie tous les arrondissements.

Windows CMD :

```cmd
docker compose exec -T postgres psql -U postgres -d nyc_dw -v ON_ERROR_STOP=1 -v date_debut=20240101 -v date_fin=20240131 -v arrondissement_id=0 -f - < exo4_dashboard\queries.sql
```

PowerShell :

```powershell
Get-Content -Raw -Encoding UTF8 exo4_dashboard/queries.sql | docker compose exec -T postgres psql -U postgres -d nyc_dw -v ON_ERROR_STOP=1 -v date_debut=20240101 -v date_fin=20240131 -v arrondissement_id=0 -f -
```

Linux/macOS :

```bash
docker compose exec -T postgres psql -U postgres -d nyc_dw -v ON_ERROR_STOP=1 -v date_debut=20240101 -v date_fin=20240131 -v arrondissement_id=0 -f - < exo4_dashboard/queries.sql
```

Attendu : aucune erreur SQL ; les sept requêtes retournent les bornes, les arrondissements, les KPI et les quatre agrégats métier. Avec un autre identifiant d'arrondissement ou une période plus courte, les résultats doivent porter sur le même périmètre pour tous les indicateurs.

### 3. Résultats de référence — janvier 2024

| Indicateur | Valeur de référence |
|---|---:|
| Courses brutes | 2 964 624 |
| Courses conformes | 2 724 055 (91,9 %) |
| Courses rejetées | 240 569 (8,1 %) |
| Lignes du dataset `nyc-clean` | 2 724 055 |
| Faits PostgreSQL pour le mois | 2 724 055 |
| Dates du mois | 31 |
| Zones de référence | 265 |
| Montant total facturé | 74 662 123,40 $ |
| Prix moyen | 27,41 $ |
| Distance moyenne | 3,30 miles |

Ces chiffres sont les références documentées pour ce mois et cette version du contrat. Les comptages d’ingestion ont été confirmés par le run Airflow manuel du 14 décembre 2026 ; les KPI sont ceux observés sur la première version du dashboard. Ils ne constituent pas un benchmark de performance. Si NYC TLC révise le fichier source ou si les règles de validation évoluent, les résultats peuvent changer. Voir [validation-tests.md](docs/validation-tests.md) et [le README du dashboard](exo4_dashboard/README.md) pour la provenance et le niveau de preuve.

### 4. Vérifications fonctionnelles et distribuées

À cocher après exécution sur le poste utilisé :

- [ ] Les cinq conteneurs sont démarrés et les deux workers Spark sont `ALIVE`.
- [ ] L'application Spark est soumise à `spark://spark-master:7077` et des executors sont alloués sur les workers (preuve dans l'UI Spark ou les logs).
- [ ] L'exo 1 écrit le Parquet local puis l'objet S3A ; le mode `--direct` ne modifie pas le fichier local.
- [ ] Les 34 tests ScalaTest et les 12 tests pytest réussissent.
- [ ] Le total des conformes et rejetés correspond au nombre de lignes brutes.
- [ ] Les deux branches de l'exo 2 annoncent le même nombre de courses conformes.
- [ ] Les huit tables PostgreSQL sont présentes et les référentiels sont alimentés.
- [ ] Les requêtes `queries.sql` passent sans erreur.
- [ ] Les quatre KPI et quatre graphiques s'affichent dans Streamlit.
- [ ] Les filtres de dates et d'arrondissement modifient de façon cohérente tous les résultats ; un périmètre vide est géré sans erreur.
- [ ] Les nombres de courses agrégés par heure, arrondissement, jour et paiement totalisent chacun le nombre de courses sélectionné. Les pourcentages de paiement peuvent présenter un écart minime à 100 % dû aux arrondis.
- [ ] Le bouton d'actualisation recharge les données sans erreur de widgets ni de cache.
- [ ] Le lecteur ML compte 2 724 055 lignes ; la baseline et l’entraînement produisent leurs métriques.
- [ ] La RMSE test est inférieure à 10 USD et le rechargement est vérifié.
- [ ] Le CLI rejette une distance négative ; la démo Streamlit reproduit le résultat CLI sur le même artefact.
- [ ] Les tests ML, Flake8 et la recette Pyment passent.
- [ ] (Option) Le DAG Airflow passe les quatre tâches et affiche des compteurs cohérents dans XCom ; vérifier la prochaine exécution.
- [ ] (Option, si souhaité) Observer un run déclenché automatiquement par le calendrier, distinct d’un run manuel.

### 5. Vérifier la réexécution sans doublons

Lorsque aucun autre job n'est en cours, relancer **l'exo 2** pour le même mois et contrôler les comptes :

```console
docker compose exec spark-master bash /workspace/scripts/submit-spark.sh exo2 2024-01
docker compose exec postgres psql -U postgres -d nyc_dw -c "SELECT COUNT(*) FROM fait_course WHERE date_id BETWEEN 20240101 AND 20240131;"
docker compose exec postgres psql -U postgres -d nyc_dw -c "SELECT COUNT(*) FROM dim_date WHERE annee = 2024 AND mois = 1;"
```

Attendu après un rerun réussi : toujours 2 724 055 faits, 31 dates, et le même nombre de lignes nettoyées dans RustFS. Les faits du mois sont supprimés puis réinsérés ; la dimension temporelle ajoute uniquement les dates manquantes. Ce contrôle confirme l'absence de duplication du volume lors d'une réexécution réussie, pas une garantie d'unicité métier absolue.

> **Attention :** la suppression puis l'insertion JDBC ne constituent pas une transaction atomique de bout en bout. Un échec intermédiaire peut laisser le mois incomplet ; ne pas exécuter deux ingestions concurrentes pour la même période. Le run Airflow du 14 décembre 2026 a retraité janvier 2024 et retrouvé les mêmes comptages dans les deux destinations (2 724 055) ainsi que 31 jours actifs. Les [preuves Airflow](docs/orchestration/README.md) documentent cette réexécution réussie.

## Dépannage

| Symptôme | Vérification / solution |
|---|---|
| Docker inaccessible | Ouvrir Docker Desktop, vérifier `docker info` et WSL 2 sous Windows. |
| Port déjà occupé | Modifier le port hôte correspondant dans `.env`, puis `docker compose up -d`. Pour Streamlit, choisir un port libre (8501 pour Analytics et 8502 pour ML par convention). |
| `NoSuchBucketException` (exo 1) | Créer `nyc-raw` dans RustFS, vérifier le nom et les identifiants. |
| `InvalidBucketName` | Employer `nyc-raw`, pas `nyc_raw`. |
| `JAR absent` | Exécuter `sbt clean package` dans le bon module ; vérifier le montage `/workspace`. |
| Erreur de dépendances Ivy/Maven | Vérifier le réseau et la résolution DNS depuis `spark-master`. Le répertoire Ivy temporaire est défini dans `.env`. |
| `IllegalAccessError` / JVM incompatible | Utiliser Java 17 ou 21, conserver les `--add-opens`. |
| Workers absents / job qui attend | Vérifier les logs Spark et la mémoire Docker ; aucun autre job ne doit monopoliser les ressources. |
| Erreur S3A ou JDBC en mode distribué | Vérifier l'adresse interne (`rustfs` ou `postgres`), pas `localhost`, et les services sur `spark-net`. |
| Écriture impossible dans `/data/raw` | Vérifier l'existence et les droits du dossier hôte `data/raw` monté en écriture. |
| `relation ... does not exist` | Vérifier `\dt` et rejouer les scripts SQL d'initialisation si les tables manquent. |
| Airflow : DAG absent / erreur d’import | Exécuter `airflow dags list-import-errors` dans le conteneur Airflow ; consulter ses journaux. |
| Airflow : accès au socket Docker refusé | Voir le guide Airflow pour `AIRFLOW_DOCKER_GID`, sans modifier les permissions globales du socket. |
| Airflow : mois source indisponible | Vérifier la publication du fichier TLC ; choisir un mois disponible, puis relancer après avoir vérifié l’absence de jobs actifs. |
| Tableau de bord vide | Vérifier le mois dans `fait_course`, les filtres, puis exécuter l'exo 2 si nécessaire. |
| `Paramètre manquant : HOST_ADDRESS` | Le module ML doit se trouver à la racine, à côté de `exo4_dashboard/`, et non dedans ; vérifier `.env`. |
| Modèle Joblib absent / incompatible | Générer le modèle avec `train.py` dans l’environnement UV verrouillé ; ne charger aucun fichier Joblib externe. |
| uv / import Python introuvable | Se placer dans le module Python concerné, exécuter `uv sync --locked`, lancer via `uv run`. |

Commandes de diagnostic depuis la racine :

```console
docker compose ps -a
docker compose logs --tail=100 rustfs postgres
docker compose logs --tail=100 spark-master spark-worker-1 spark-worker-2
docker compose exec spark-master ls /workspace
```

## Arrêt et reprise

Arrêter Streamlit (`Ctrl+C`). Si Airflow a été démarré, attendre la fin des jobs puis arrêter les services avec `docker compose -f docker-compose.yml -f docker-compose.airflow.yml stop`. Sans Airflow, depuis la racine, arrêter les services sans supprimer les données :

```console
docker compose stop
```

Ou supprimer les conteneurs et le réseau tout en conservant les volumes nommés :

```console
docker compose down
```

Pour reprendre : `docker compose up -d`, vérifier les services et relancer Streamlit. Les données existantes dans RustFS et PostgreSQL restent disponibles, à condition de conserver les volumes du même projet Compose. Il n'est pas nécessaire de réingérer un mois déjà chargé pour utiliser le dashboard.

**Ne pas exécuter `docker compose down -v` pour un arrêt normal :** cette commande détruit les volumes de stockage RustFS et PostgreSQL. Une modification de `POSTGRES_USER`, `POSTGRES_PASSWORD` ou `POSTGRES_DB` dans `.env` ne reconfigure pas automatiquement une base déjà initialisée.

## Documentation et suivi

| Document | Contenu |
|---|---|
| [AGENTS.md](AGENTS.md) | Conventions et organisation du travail |
| [docs/avancement.md](docs/avancement.md) | Suivi des exercices, tickets et procédures |
| [docs/deploiement-spark.md](docs/deploiement-spark.md) | Configuration et soumission distribuée détaillées |
| [docs/contrat-donnees.md](docs/contrat-donnees.md) | Contrat de données et règles de validation |
| [docs/modele.md](docs/modele.md) | Modélisation OLAP et justification du flocon |
| [docs/validation-tests.md](docs/validation-tests.md) | Résultats des tests et limites des preuves |
| [docs/conception-dashboard.md](docs/conception-dashboard.md) | Questions métier et choix de visualisation |
| [exo4_dashboard/README.md](exo4_dashboard/README.md) | Recette du dashboard et tests SQL |
| [docs/dashboard/](docs/dashboard/) | Captures du dashboard pour le rapport |
| [exo5_ml_prediction_service/README.md](exo5_ml_prediction_service/README.md) | Recette ML complète |
| [docs/ml/](docs/ml/) | Résultats et preuves ML |
| [exo6_orchestration/README.md](exo6_orchestration/README.md) | Orchestration Airflow facultative et recette |
| [docs/orchestration/](docs/orchestration/) | Captures et mesures réelles de la recette Airflow |

Suivi : [GitHub Issues](https://github.com/EmineOA/projet_big_data_cytech_26/issues) et [Pull Requests](https://github.com/EmineOA/projet_big_data_cytech_26/pulls). Les exercices 1 à 4 sont clôturés après les PR #73, #74, #75 et les PR du dashboard jusqu'à #81. La PR #82 a clôturé les tickets #55 à #64 et #18 ; la PR #83 a clôturé [#65](https://github.com/EmineOA/projet_big_data_cytech_26/issues/65). Les six exercices sont intégrés ; seule l’issue [rapport final (#13)](https://github.com/EmineOA/projet_big_data_cytech_26/issues/13) reste ouverte. Le compteur de 49/50 exclut les tickets parents et ne mesure pas la charge du rapport restant.

Conventions : travailler sur une branche dédiée, tester avant fusion et documenter les résultats réellement observés. Conserver les fichiers de verrouillage uv ; ne pas committer les datasets, environnements virtuels, caches Python, classes compilées ou véritables secrets. Si une exploration en notebook est nécessaire, utiliser Marimo, pas Jupyter. Les scripts d'entraînement et d'inférence sont des scripts Python.

### Rendu

Échéance annoncée dans le dépôt : **lundi 21 décembre 2026 à 06:00**. Prévoir les Pull Requests vers `main`, le mini-rapport décrivant les cinq exercices avec captures du dashboard et justification du modèle ML, ainsi que les livrables demandés (code et rapport zippés sur Teams, rapport dans `docs/` et envoi par mail selon le suivi du projet). Le README ne remplace pas le rapport final.
