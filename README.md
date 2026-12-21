# Projet Data Engineering pour l'IA — NYC Yellow Taxi

Pipeline Big Data de bout en bout sur les courses des taxis jaunes de New York (NYC TLC) :

1. **Exercice 1 (`exo1_data_retrieval/`)** : création automatique du bucket `nyc-taxi` et téléchargement en streaming HTTP → Data Lake **RustFS** (`nyc_raw/`).
2. **Exercice 2 (`spark_data_integration_exercice2/`)** : nettoyage/validation Spark (Scala 2.13 / Spark 3.5.4) et ingestion multi-branche vers **RustFS** (`nyc_clean/` pour le ML) et **PostgreSQL 16** (`nyc_dw.public.fact_trip` pour l'analytique).
3. **Exercice 3 (`spark_data_integration_exercice3/`)** : modélisation OLAP en flocon (14 tables) dans PostgreSQL (`creation.sql`, `insertion.sql`).
4. **Exercice 4 (`exo4_dashboard/`)** : tableau de bord interactif **Streamlit + Plotly** connecté à PostgreSQL `nyc_dw` (complété par le notebook EDA marimo dans `notebooks/`).
5. **Exercice 5 (`machine-learning_exercice5/`)** : modèle de machine learning à partir de `nyc_clean/`.

---

## Architecture du dépôt

```text
.
├── docker-compose.yml                  # Services RustFS et PostgreSQL 16 (postgres_dw)
├── pyproject.toml / uv.lock            # Environnement Python géré par uv
├── references/
│   └── taxi_zone_lookup.csv            # Référentiel officiel des 265 zones NYC TLC
├── exo1_data_retrieval/                # Exercice 1 (Scala / Spark / S3A)
│   ├── build.sbt
│   └── src/
│       ├── main/scala/fr/cytech/integration/Main.scala
│       └── test/scala/fr/cytech/integration/MainSpec.scala
├── exo2_data_ingestion/   # Exercice 2 (Scala / Spark multi-branche)
│   ├── build.sbt
│   └── src/
│       ├── main/scala/fr/cytech/integration/Main.scala
│       └── test/scala/fr/cytech/integration/MainSpec.scala
├── exo3_sql_olap/   # Exercice 3 (SQL PostgreSQL)
│   ├── creation.sql
│   └── insertion.sql
├── exo4_dashboard/                  # Exercice 4 (Dashboard Streamlit)
│   ├── db.py
│   ├── queries.py
│   ├── app.py
│   └── tests/
│       ├── conftest.py
│       ├── test_db.py
│       ├── test_queries.py
│       └── test_app.py
└── exo4_dashboard/         # Exercice 5
```


## 1. Installation de l'environnement (WSL / Linux)

Toutes les commandes ci-dessous s'exécutent dans un terminal bash (Ubuntu sous WSL2 ou Linux natif).

### 1.1 Outils et versions système nécessaire

Spark 3.5.4
Java 17
Python 3.12
sbt
uv

### 1.2 Environnement Python

Depuis la racine du projet :

```bash
uv sync
```

### 1.4 Vérifier Docker et démarrer l'infrastructure

Depuis la racine du projet :

```bash
docker compose up -d
docker compose ps
```

Services attendus par défaut :
* RustFS (API S3)
* PostgreSQL 

---

## 2. Exercice 1 — Collecte vers RustFS (`exo1_data_retrieval/`)

Placez-vous dans le dossier de l'exercice 1 :

```bash
cd exo1_data_retrieval
```

### 2.1 Exécuter les tests unitaires

Les tests simulent HTTP, l'API S3 et un `FileSystem` Hadoop en mémoire : **Docker et Internet ne sont pas requis**.

```bash
sbt test
```

Résultat attendu : **7 tests réussis** (`main`, 3 tests `ensureBucketExists`, 3 tests `downloadToS3A`).

### 2.2 Exécuter `Main.scala`

Assurez-vous que RustFS est démarré (`docker compose ps`), puis lancez le téléchargement (le bucket `nyc-taxi` est créé automatiquement s'il n'existe pas) :

```bash
# Mois par défaut (2026-05, 2026-06, 2026-07, 2026-08)
sbt run
```

Revenez à la racine du projet :

```bash
cd ..
```

---

## 3. Initialiser la base PostgreSQL (prérequis Exercice 3 → Exercice 2)

Avant d'exécuter `Main.scala` de l'exercice 2 (branche 2), les 14 tables et les référentiels de l'exercice 3 doivent exister dans `nyc_dw` :

```bash
docker exec postgres_dw pg_isready -U postgres -d nyc_dw
```

---

## 4. Exercice 2 — Nettoyage & ingestion multi-branche (`spark_data_integration_exercice2/`)

Placez-vous dans le dossier de l'exercice 2 :

```bash
cd spark_data_integration_exercice2
```

### 4.1 Exécuter les tests unitaires

Les tests tournent en local sans Docker, RustFS ni PostgreSQL :

```bash
sbt test
```

Résultat attendu : **9 tests réussis** (validation des arguments, normalisation et règles de rejet de `cleanYellowTaxiData`, alignement des 25 colonnes / `Decimal(10, 2)` / `dim_date` de `prepareForDataWarehouse`).

### 4.2 Exécuter `Main.scala`

Assurez-vous que :
1. les fichiers mensuels sélectionnés existent déjà dans `s3a://nyc-taxi/nyc_raw/` (via l'exercice 1) ;
2. les tables de l'exercice 3 sont initialisées dans `nyc_dw`.

La branche 2 utilise `SaveMode.Append` sur `public.fact_trip`. Si vous relancez un mois déjà ingéré, videz d'abord la table pour éviter les doublons :

Lancez ensuite le job (le traitement s'effectue mois par mois avec `StorageLevel.DISK_ONLY` pour maîtriser la mémoire) :

```bash
# Fichiers par défaut (yellow_tripdata_2026-05 à 2026-08)
sbt run
```

Revenez à la racine du projet :

```bash
cd ..
```

## 5. Exercice 4 — Tableau de bord Streamlit (`exo4_dashboard/`)

Toutes les commandes suivantes s'exécutent depuis la **racine du projet**.

### 5.1 Exécuter les tests unitaires

La suite utilise SQLite en mémoire, des mocks et `streamlit.testing.v1.AppTest`
```bash
# Suite complète
uv run pytest exo4_dashboard/tests -v
```

Résultat attendu : **33 tests réussis** (`11` dans `test_db.py`, `8` dans `test_queries.py`, `14` dans `test_app.py`).

### 5.2 Lancer `app.py`

Assurez-vous que `postgres_dw` est démarré et que `public.fact_trip` contient des données, puis lancez Streamlit :

```bash
uv run streamlit run exo4_dashboard/app.py
```