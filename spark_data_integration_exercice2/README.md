# Exercice 2 : Validation des données via Spark

L'objectif de cet exercice est de valider les données extraites du parquet du DataLake.
C'est un premier nettoyage des données.

# Quickstart

Il faut d'abord s'assurer que le conteneur docker RustFS est lancé avec les parquets validés. Ensuite, il faut lancer la
commande suivante :

Explication de la commande complète (si le fichier est compilé en JAR) :
```bash
cd spark_data_integration_exercice2
sbt "run --config <nom de la config dans ressources> --env <Chemin vers le .env> --verbose <N,M,F> --branch <1,2,3>"
```

Avec:

- `--config` (raccourci `-c`) : le nom de la configuration. Par défaut, se redirige vers `default_config.yaml` dans le
  fichier `spark_data_integration_exercice2/src/main/ressources`
- `--env` <Obligatoire> (raccourci `-e`) : si vous avez copié le ``.env`` dans le dossier
  ``spark_data_integration_exercice2``. Sinon fournir le chemin absolu depuis la racine du disque.
- `--verbose` <optionel> (raccourci `-v`) : active les logs de débogage (et affiche toutes les erreurs quel que soit le
  mode).
    - `N` : Seulement le début et la fin du programme seront affichés
    - `M` : Affiche les logs d'étapes (normalisation, validation, lecture...)
    - `F` : Affiche tous les logs possibles.
- `--branch` <Optionel> (raccourci `-b`) : choix de la branche à exécuter
    - `1` : Exécute la validation des données (RustFS Seulement)
    - `2` : Exécute l'intégration des données vers PostgresSQL (RustFS et PostgresSQL)
    - `3` : Exécute les deux branches, l'une après l'autre (RustFS et PostgresSQL)

#### Intégration à la base de données PostgresSQL

L'intégration des données sert à transformer les fichiers `.parquet` créés plus tôt et stockés sur le DataLake RustFS,
pour les intégrer à la base de données PostgresSQL.

Avant l'exécution du script, vérifier que :

- Les scripts de l'exercice 3 ont été lancés avant (`creation.sql` et `insertion.sql`,
  voir [Data Warehouse PostgreSQL (Modèle en flocon) - _Exercice
  3_](###data-warehouse-postgresql-modèle-en-flocon---exercice-3)))
- RustFS est en cours d'exécution
- PostgresSQL est en cours d'exécution

Sur Docker Desktop, vous devriez voir les deux conteneurs en cours d'exécution.
![Docker Desktop Exemple](./reports/images/docker_desktop_exemple.png)


# Pipeline de traitement

|                      | Données brutes                                             | Normalisation                                                     | Validation                                                                                                                                             | Sauvegarde                                              |
|----------------------|------------------------------------------------------------|-------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------|---------------------------------------------------------|
| Type de données      | Parquet                                                    | DataFrame                                                         | DataFrame                                                                                                                                              | Parquet                                                 |
| Action               | Chargement des données depuis le bucket RustFS             | Transformation des données (Null en codes). Altération du dataset | Validation des données selon le contrat donnés. En deux étapes: 1) Filtre par rapport au contrat. 2) Filtre de cohérence (valeurs abbérantes, dates..) | sauvegarde des données prêtes à l'emploi dans le bucket |
| Chemin de sauvegarde | "s3a://nyc-bucket/nyc_raw/yellow_tripdata_2026-07.parquet" | data/interim/quarantine                                           | data/interim/quarantine                                                                                                                                | data/processed                                          |

# TODO
## Liste Branche 1 : traitement des données

- [x] Créer la couche de filtrage de normalisation des données et ses tests associés
- [x] Créer la couche de filtrage de validation des données #1, filtrage par rapport au contrat et ses tests associés
- [x] Créer le script de validation du fichier de configuration et des valeurs de fallbacks
- [x] Créer la couche de filtrage de validation des données #2, filtrage de cohérence (valeurs abbérantes, dates..) et
  ses tests associés
- [x] Ajout d'un "verbose_mode" pour afficher les données altérées et retirées
- [x] Ajout de la "quarantine" pour sauvegarder les données altérées et retirées
- [x] Script de création d'un bucket RustFS "nyc_processed"
- [x] Data exploration pour déterminer le seuil d'acceptabilité des données

## Liste branche 2 : intégration dans la bdd SQL

- [x] vérifier si la bd existe, si elle n'existe pas, la créer via le script de création (appel simple)
- [x] Ajout des données des parquets traités dans la bdd SQL

# Lecture des données

```text
# Table exacte avec les types

|-- VendorID: integer (nullable = true)
|-- tpep_pickup_datetime: timestamp_ntz (nullable = true)
|-- tpep_dropoff_datetime: timestamp_ntz (nullable = true)
|-- passenger_count: long (nullable = true)
|-- trip_distance: double (nullable = true)
|-- RatecodeID: long (nullable = true)
|-- store_and_fwd_flag: string (nullable = true)
|-- PULocationID: integer (nullable = true)
|-- DOLocationID: integer (nullable = true)
|-- payment_type: long (nullable = true)
|-- fare_amount: double (nullable = true)
|-- extra: double (nullable = true)
|-- mta_tax: double (nullable = true)
|-- tip_amount: double (nullable = true)
|-- tolls_amount: double (nullable = true)
|-- improvement_surcharge: double (nullable = true)
|-- total_amount: double (nullable = true)
|-- congestion_surcharge: double (nullable = true)
|-- Airport_fee: double (nullable = true)
|-- cbd_congestion_fee: double (nullable = true)
|-- request_source: string (nullable = true)


+-------+-----------------+------------------+
|summary| trip_distance   |   total_amount   |
+-------+-----------------+------------------+
| count |     3530109     |     3530109      |
| mean  |5.547543863375621|30.043324313784044|  
| stddev|576.2019217068215|23.157295991691058|
| min   |        0.0      |       -981.0     |
| max   |     318129.1    |      6471.35     |
+-------+-----------------+------------------+
```
# Précision des fonctions

## Le mot clé "Implicit"

On se sert de "implicit" dans ce type de code :

```scala
// Création de la session spark
  implicit val spark: SparkSession = SparkSession.builder()
    .appName("FilterTest")
    .master("local[*]")
    .getOrCreate()

  import spark.implicits._
  spark.sparkContext.setLogLevel("ERROR")

  override def afterAll(): Unit = {
    spark.stop()
    super.afterAll()
  }
```

Une valeur de type "implicit" est une valeur qui peut être utilisée sans avoir besoin de la déclarer explicitement. Elle
est automatiquement disponible dans le contexte courant. Dans le code ci-dessus, "spark" est une valeur de type
"implicit" qui est utilisée dans le code sans avoir besoin de la déclarer explicitement. Ainsi, toute fonction
"Inconnue" se soumet directement à la variable implicite.
Exemple :
La fonction "toDF" n'existe pas directement sur le type "Seq", mais elle est disponible grâce à l'import implicite de
"spark.implicits._".

# Partie 2 : connexion Postgres


## Initialisation de PostgresSQL
Pour lancer postgreSQL:

```bash
docker compose up -d postgres
```

Ensuite:

```bash
while (-not (docker compose exec postgres pg_isready -U postgres -d nyc_taxi)) { Start-Sleep -Seconds 2 }
```

## Réccupéré et ajouter des BDD manuellement

> [!WARNING] les commandes suivantes sont sous windows Powershell

Extrait la BDD complète nyc_taxi et la télécharge sous forme comprsé .dump (prêt à être envoyé)
```bash
docker compose exec -T postgres pg_dump -U postgres -d nyc_taxi -Fc -Z 6 > nyc_taxi.dump
```

Restore la base de donnée avec un fichier .dump
> [!IMPORTANT] Le fichier .dump doit correspondre, dans sa signature des colonnes, exactement a la forme de la BDD
> actuel

```bash
Get-Content nyc_taxi.dump -AsByteStream | docker compose exec -T postgres pg_restore -U postgres -d nyc_taxi --clean --if-exists --no-owner -j 4
```

```bash
docker compose exec -T postgres pg_restore -U postgres -d nyc_taxi --clean --if-exists --no-owner -j 4 < nyc_taxi.dump
```
# Sources

- [écrire des tests scala](https://docs.scala-lang.org/toolkit/testing-suite.html)
- [Spark SQL](https://spark.apache.org/docs/latest/sql-programming-guide.html)
