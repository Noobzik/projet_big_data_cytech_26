# NYC Taxi Data Engineering Project

## Présentation

Ce projet consiste à construire une chaîne de traitement de données autour des trajets des taxis jaunes de New York (*NYC Yellow Taxi Trip Data*).

L'architecture repose sur plusieurs technologies :
- **RustFS** : stockage des fichiers Parquet dans un Data Lake.
- **Apache Spark / Scala** : traitement, nettoyage et validation des données.
- **PostgreSQL** : stockage des données sources et du Data Warehouse.
- **SQL** : transformation des données vers un modèle dimensionnel en flocon.

Le projet est organisé en cinq exercices indépendants et complémentaires.

## Prérequis

Avant de commencer, installer ou disposer des éléments suivants :

- Docker et Docker Compose
- Java version 21
- Scala et SBT
- Apache Spark (géré par les dépendances du projet)
- uv
- PostgreSQL (via Docker Compose)

Les services Docker doivent être démarrés depuis la racine du projet.

```bash
sudo docker compose up -d
```

## Exercice 1 — Data Retrieval

### Objectif

Récupérer les données mensuelles des taxis jaunes de New York depuis le site officiel de la NYC Taxi and Limousine Commission (TLC), puis les stocker dans le Data Lake RustFS au format Parquet.

Source des données :

https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page

### Fonctionnement

Le programme Scala récupère les fichiers Parquet mensuels et les transfère vers le bucket `nyc-raw` de RustFS.

Les fichiers sont ensuite disponibles dans le Data Lake pour les traitements des exercices suivants.

Pour les essais réalisés, trois fichiers mensuels ont été récupérés :
- Juillet 2026
- Août 2026
- Septembre 2026

Les fichiers d'octobre et novembre 2026 n'étaient pas accessibles au moment de l'exécution en raison d'erreurs HTTP 403.

### Lancement

Depuis la racine du projet :

```bash
sudo docker compose up -d
```
Création du bucket pour pouvoir enregistrer les données dedans :
En ligne de commande :
```bash
export AWS_ACCESS_KEY_ID=rustfsadmin
export AWS_SECRET_ACCESS_KEY=rustfsadmin
aws s3api create-bucket --bucket nyc-raw \
  --endpoint-url http://localhost:9000 --region us-east-1
aws s3 ls --endpoint-url http://localhost:9000
```
Ou en passant par le navigateur :
- http://localhost:9001
ID : rustfsadmin
MDP : rustfsadmin
Et puis création d'un bucket avec le nom nyc-raw

```bash
cd exo1_data_retrieval
sbt "runMain Main"
```


### Stockage

Les fichiers Parquet sont stockés dans le bucket :

```text
nyc-raw/
```

## Exercice 2 — Data Ingestion et Processing

### Objectif

Lire les fichiers Parquet présents dans RustFS, nettoyer et valider les données avec Apache Spark, puis rendre les données exploitables pour les traitements suivants.

L'exercice est organisé en deux branches.

### Branche 1 — Nettoyage et validation

Le programme Spark lit les fichiers Parquet depuis RustFS et applique les règles de validation définies pour les données NYC Taxi.

Les données sont ensuite séparées en deux catégories :

- `cleaned/branch1/valid/` : enregistrements valides.
- `cleaned/branch1/rejected/` : enregistrements rejetés.

Les résultats sont stockés au format Parquet dans RustFS.

#### Lancement

Depuis la racine du projet :

```bash
cd .. (retour a la racine)
cd exo2 ....
sbt -batch "runMain Main"
```

#### Résultat obtenu

| Indicateur | Nombre de lignes |
|---|---:|
| Données initiales | 10 742 869 |
| Données valides | 10 742 865 |
| Données rejetées | 4 |

### Branche 2 — Ingestion PostgreSQL

Cette branche lit les données valides produites par la branche 1 et les importe dans la base PostgreSQL source.

Le programme utilise Scala, Spark et JDBC pour effectuer l'insertion.

#### Lancement

Depuis le dossier `exo2_data_ingestion` :

```bash
PGPASSWORD=admin sbt "runMain ImportPostgres"
```

#### Destination

- Base de données : `nyc_taxi_source`
- Schéma : `source`
- Table : `yellow_tripdata`

#### Résultat obtenu

**10 742 865 lignes** ont été importées avec succès dans PostgreSQL.

## Exercice 3 — Data Warehouse et OLAP

### Objectif

Transformer les données sources orientées transactionnel (OLTP) en un modèle dimensionnel adapté à l'analyse décisionnelle (OLAP).

Le modèle retenu est un **modèle en flocon (Snowflake Schema)**.

Ce choix permet de normaliser certaines dimensions et de limiter la redondance des informations. Par exemple, les localisations sont reliées à une dimension distincte représentant les boroughs.

### Architecture du Data Warehouse

La base décisionnelle est séparée de la base source.

| Base de données | Rôle |
|---|---|
| `nyc_taxi_source` | Stockage des données issues de l'ingestion de l'Exercice 2 |
| `nyc_taxi_dw` | Stockage du modèle dimensionnel et des données analytiques |

Le Data Warehouse contient les tables suivantes :

| Table | Description |
|---|---|
| `fact_trip` | Table de faits contenant les trajets et leurs mesures |
| `dim_date` | Dimension des dates |
| `dim_time` | Dimension des heures et minutes |
| `dim_vendor` | Dimension des transporteurs |
| `dim_payment_type` | Dimension des modes de paiement |
| `dim_ratecode` | Dimension des tarifs |
| `dim_location` | Dimension des zones de prise en charge et de dépose |
| `dim_borough` | Dimension des boroughs, reliée à `dim_location` |

### Scripts SQL

Les transformations sont réalisées en SQL dans PostgreSQL.

Les scripts sont situés dans :

```text
exo3_sql_olap/
└── sql/
    ├── creation.sql
    ├── insertion.sql
    └── transformation.sql
```

- `creation.sql` : création des tables et des contraintes du Data Warehouse.
- `insertion.sql` : insertion des données de référence dans les dimensions.
- `transformation.sql` : accès aux données sources avec `postgres_fdw`, jointures avec les dimensions et alimentation de `fact_trip`.

L'extension PostgreSQL `postgres_fdw` permet d'accéder à la base source depuis la base décisionnelle sans transférer les données dans un DataFrame Spark.

### Exécution

Les commandes suivantes sont à lancer depuis la racine du projet, après démarrage des services Docker et après l'ingestion de l'Exercice 2.

**1. Création des tables**

```bash
docker exec -i postgres-db psql -U admin -d nyc_taxi_dw < exo3_sql_olap/sql/creation.sql
```

Ajout du nom des quartiers dans la database :
```
docker cp taxi_zone_lookup.csv postgres-db:/tmp/zones.csv
docker exec -i postgres-db psql -U admin -d nyc_taxi_dw <<'EOF'
CREATE TEMP TABLE zones_tmp (locationid int, borough text, zone text, service_zone text);
COPY zones_tmp FROM '/tmp/zones.csv' WITH (FORMAT csv, HEADER true);
INSERT INTO dw.dim_location (location_key, source_location_id, zone_name, borough, service_zone)
SELECT locationid, locationid, zone, borough, service_zone FROM zones_tmp
ON CONFLICT (source_location_id) DO NOTHING;
EOF
```

**2. Insertion des données de référence**

```bash
docker exec -i postgres-db psql -U admin -d nyc_taxi_dw < exo3_sql_olap/sql/insertion.sql
```

**3. Transformation et chargement des données**

```bash
docker exec -i postgres-db psql -U admin -d nyc_taxi_dw -c "SELECT count(*) FROM dw.fact_trip;"
```

### Résultats obtenus

| Table | Nombre de lignes |
|---|---:|
| `dim_borough` | 8 |
| `dim_location` | 266 |
| `dim_date` | 6 491 |
| `dim_time` | 1 440 |
| `dim_vendor` | 4 |
| `dim_payment_type` | 7 |
| `dim_ratecode` | 7 |
| `fact_trip` | 10 742 865 |

Les contrôles effectués confirment :
- L'absence de doublons sur la clé primaire de `fact_trip`.
- La présence des clés primaires et étrangères attendues.
- L'association des trajets aux dimensions de dates, d'heures, de transporteurs et de localisations.
- L'absence de valeurs non associées pour les dimensions de paiement, de tarif et de transporteur.

## Exercice 4 — Dashboard

### Pre-requis

uv
et avec uv ajouter les librairies python suivantes :
- streamlit
- plotly
- sqlalchemy
- pandas

### Execution

uv sync
uv run streamlit run src/exo4_dashboard/dashboard.py

## Exercice 5 — Machine Learning Prediction Service

### Pré-requis
uv
À l'aide de uv, ajouter :
- joblib
- boto
- lightgbm
- pathlib
- pandas
- pyarrow
- pytest
- s3fs
- scikit-learn

### Exécution

uv sync
uv run python src/exo5_ml_prediction_service/main.py

Le modèle aux meilleures performances ainsi que le preprocessor sont sauvegardés dans le dossier `models`

---

## Ordre général d'exécution

1. **Exercice 1** : récupération des fichiers Parquet et stockage dans RustFS.
2. **Exercice 2 – Branche 1** : nettoyage et validation des données avec Spark.
3. **Exercice 2 – Branche 2** : ingestion des données valides dans PostgreSQL.
4. **Exercice 3** : création du Data Warehouse, insertion des dimensions et transformation SQL.
5. **Exercice 4** : Dashboard.
6. **Exercice 5** : Machine Learning Prediction Service.

## Modalités de rendu

- Création d'une Pull Request vers la branche `main`.
- Dépôt du rapport et du code source compressé sur Teams.

Date limite annoncée : lundi 21 décembre 2026 à 06h00.
