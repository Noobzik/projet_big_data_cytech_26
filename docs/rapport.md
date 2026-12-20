# Rapport de projet : Data Engineering pour l'Intelligence Artificielle

**Auteur :** Pierre Guilleminot, ING3 Option IA (*classe à compléter*)
**Dépôt :** https://github.com/Mistydreamm/projet_big_data_cytech_26 (branche `dev`, PR vers `main`)
**Données :** NYC TLC Yellow Taxi Trip Records, janvier 2025 (février 2025 également téléchargé)

---

## 1. Introduction

L'objectif du projet est de construire une chaîne de traitement de données complète autour des courses de taxis jaunes de New York : récupération des fichiers mensuels, stockage dans un data lake, nettoyage avec Spark, alimentation d'un Data Warehouse, visualisation, puis entraînement d'un modèle de prédiction du prix d'une course.

### Architecture

```
Site NYC TLC (parquet mensuel)
        │  Exercice 1 (Scala)
        ▼
RustFS  s3://nyc-taxi/nyc_raw/                 ← data lake (données brutes)
        │  Exercice 2 (Spark / Scala) : un seul job, deux branches
        ├──► RustFS s3://nyc-taxi/nyc_clean/    ← branche 1 : parquet propre (ML)
        └──► PostgreSQL nyc_dwh (fact_trip)     ← branche 2 : Data Warehouse
                     │                 (modèle en flocon, Exercice 3)
                     ▼
               Grafana                         ← Exercice 4 : tableau de bord

RustFS nyc_clean ──► scikit-learn (Python / uv) ← Exercice 5 : prédiction du prix
```

Toute l'infrastructure tourne avec Docker Compose : RustFS, un cluster Spark (1 master, 2 workers), PostgreSQL 16 (ajouté au fichier fourni) et Grafana (ajouté pour l'exercice 4).

**Environnement :** Ubuntu, Java 17 (Temurin), Scala 2.13.18, Spark 4.2.0, sbt 1.13.1, IntelliJ IDEA, Python 3.13 avec uv.

---

## 2. Exercice 1 : récupération des données

Le programme `exo1_data_retrieval` télécharge le fichier parquet d'un mois donné et le dépose dans RustFS. Il prend en arguments l'année, le mois et un mode :

- **mode `local`** : téléchargement dans `data/raw/`, puis envoi vers RustFS (`copyFromLocalFile` du système de fichiers Hadoop) ;
- **mode `direct`** : le flux HTTP est copié directement dans RustFS, sans passer par le disque local.

```bash
sbt "run 2025 1 local"    # janvier, en passant par data/raw
sbt "run 2025 2 direct"   # février, directement dans le data lake
```

L'accès à RustFS se fait par le connecteur S3A de Hadoop. Le nom de bucket `nyc_taxi` a été refusé (les noms de bucket S3 n'acceptent pas le `_`), j'ai donc utilisé `nyc-taxi`, avec le préfixe `nyc_raw/`.

![Bucket nyc-taxi dans RustFS](images/exo1_rustfs_bucket.png)

![Les deux fichiers dans nyc_raw](images/exo1_rustfs_nyc_raw.png)

Les fonctions de construction du nom de fichier et de l'URL sont testées avec ScalaTest (4 tests).

![Tests de l'exercice 1](images/exo1_tests.png)

---

## 3. Exercice 2 : nettoyage et ingestion

Le programme `exo2_data_ingestion` est un **seul job Spark avec deux branches** : les données sont lues et nettoyées une seule fois (`cache()`), puis écrites vers deux destinations.

### 3.1 Branche 1 : validation des données

Avant d'écrire les règles, j'ai analysé le fichier de janvier 2025 (3 475 226 lignes) :

| Constat | Lignes |
|---|---|
| `passenger_count`, `RatecodeID`, `store_and_fwd_flag` vides (courses *Flex Fare*, `payment_type = 0`) | 540 149 |
| `fare_amount` négatif (remboursements, annulations) | 144 118 |
| `trip_distance` ≤ 0 | 90 893 |
| `total_amount` ≤ 0 | 63 596 |
| `passenger_count` = 0 | 24 656 |
| Arrivée avant le départ | 2 051 |
| Départ hors de janvier 2025 | 22 |

Règles appliquées, d'après le dictionnaire de données de la TLC :

| Colonne | Règle |
|---|---|
| Valeurs manquantes | suppression avec `na.drop` |
| `VendorID` | dans {1, 2, 6, 7} |
| `RatecodeID` | dans {1, 2, 3, 4, 5, 6, 99} |
| `payment_type` | dans {1, …, 6} |
| `store_and_fwd_flag` | `Y` ou `N` |
| `PULocationID`, `DOLocationID` | entre 1 et 265 |
| Horaires | départ dans le mois du fichier, arrivée après le départ |
| `passenger_count` | > 0 |
| `trip_distance` | entre 0 et 100 miles (exclus) |
| Montants | `fare_amount` ≥ 0 et `total_amount` > 0 |

Pour les valeurs manquantes, le cours présente deux stratégies : supprimer (`na.drop`) ou remplacer (`na.fill`). J'ai choisi la suppression : remplacer le nombre de passagers ou le type de tarif aurait introduit des valeurs inventées.

**Résultat : 2 815 844 lignes valides sur 3 475 226 (81 %).** Le parquet propre est écrit dans `s3://nyc-taxi/nyc_clean/`.

![Comptages avant et après nettoyage](images/exo2_comptages.png)

J'utilise l'API DataFrame plutôt que Dataset : le cours la recommande quand on cherche la meilleure performance (optimisations Catalyst et Tungsten), et la sécurité de type n'est pas nécessaire pour des filtres.

Les règles de validation sont couvertes par 14 tests unitaires sur de petits DataFrames construits en mémoire. Le nombre de lignes obtenu sur le vrai fichier a aussi été vérifié de manière indépendante avec DuckDB.

![Tests de l'exercice 2](images/exo2_tests.png)

### 3.2 Branche 2 : ingestion dans le Data Warehouse

Une fois les tables de l'exercice 3 créées, la branche 2 :

1. renomme et convertit les colonnes avec `createOrReplaceTempView` puis une requête `spark.sql` (par exemple `PULocationID` devient `pu_location_id`, et la clé `pickup_date_id` est calculée au format `AAAAMMJJ`) ;
2. supprime les lignes du mois déjà présentes dans `fact_trip` (connexion JDBC fermée automatiquement avec `Using`) ;
3. ajoute les nouvelles lignes avec `write.jdbc` en mode `append`.

L'étape 2 rend le programme **idempotent** : on peut le relancer sans créer de doublons. Je l'ai vérifié en le lançant plusieurs fois : `fact_trip` contient toujours 2 815 844 lignes. Les paramètres de connexion sont lus dans les variables d'environnement (`sys.env.getOrElse`) avec une valeur par défaut, pour pouvoir changer d'environnement sans recompiler.

![Spark UI pendant l'écriture JDBC](images/exo2_spark_ui.png)

![Chiffre d'affaires par arrondissement dans le Data Warehouse](images/exo2_branche2_postgres.png)

---

## 4. Exercice 3 : Data Warehouse en flocon

### 4.1 Démarche

Le parquet est une table « plate » de 20 colonnes, orientée OLTP. Pour la rendre adaptée à l'analyse (OLAP), j'ai suivi la démarche de modélisation dimensionnelle :

1. **Processus métier :** la course de taxi.
2. **Grain :** une ligne de la table de faits = une course.
3. **Dimensions (axes d'analyse) :** date, fournisseur, zone, type de tarif, moyen de paiement.
4. **Faits (mesures) :** les montants, la distance, le nombre de passagers.

| Colonne du parquet | Devient |
|---|---|
| `VendorID`, `RatecodeID`, `payment_type` | clés vers `dim_vendor`, `dim_rate_code`, `dim_payment_type` |
| `PULocationID`, `DOLocationID` | deux clés vers `dim_zone` (départ et arrivée) |
| `tpep_pickup_datetime` | clé vers `dim_date` + horodatage conservé |
| `store_and_fwd_flag` | reste dans les faits (dimension dégénérée, seulement Y/N) |
| distance, passagers, 10 colonnes de montants | mesures de `fact_trip` |

### 4.2 Pourquoi un flocon

Les 265 zones se regroupent en arrondissements (*boroughs*) et en types de zone. Plutôt que de répéter « Manhattan » 69 fois dans `dim_zone`, la dimension est découpée en sous-tables `dim_borough` et `dim_service_zone` : c'est ce qui fait du modèle un **flocon** et non une étoile. L'arrondissement devient aussi un niveau d'agrégation direct pour le tableau de bord. Le coût est une jointure supplémentaire, négligeable à cette échelle.

![Schéma du Data Warehouse (DBeaver)](images/exo3_schema_flocon.png)

### 4.3 Scripts

- **`creation.sql`** crée les 8 tables avec leurs contraintes : clés primaires et étrangères, `NOT NULL`, et des `CHECK` qui reprennent les règles de l'exercice 2 (double sécurité). Les montants sont en `NUMERIC(10, 2)` pour éviter les erreurs d'arrondi des nombres à virgule flottante.
- **`insertion.sql`** insère les données de référence : les libellés du dictionnaire de données (fournisseurs, tarifs, paiements), les 265 zones et un calendrier 2024–2026 généré avec `generate_series`.
- Le bloc des 265 zones a été généré à partir du CSV officiel de la TLC par le script `generate_zones.py`, plutôt que recopié à la main. On peut vérifier que sa sortie est identique au bloc présent dans `insertion.sql`.

![Vérification des zones par arrondissement](images/exo3_zones_par_borough.png)

---

## 5. Exercice 4 : tableau de bord

J'ai choisi **Grafana**, connecté directement au Data Warehouse PostgreSQL. Le sujet laisse libre le choix de l'outil de visualisation. Grafana est un outil de tableau de bord très utilisé en entreprise, et je l'avais déjà utilisé lors d'un précédent projet.

Pour que le tableau de bord soit **reproductible**, il est entièrement *provisionné* par fichiers versionnés dans `exo4_dashboard/` :

- `provisioning/datasources/postgres.yml` déclare la connexion à `nyc_dwh` (adresse `postgres:5432` sur le réseau Docker) ;
- `provisioning/dashboards/dashboards.yml` et `dashboards/nyc_taxi.json` chargent le tableau de bord au démarrage.

Après un `git clone` et un `docker compose up`, le tableau de bord apparaît donc sans aucune configuration manuelle.

![Tableau de bord Grafana](images/exo4_grafana_dashboard.png)

**Ce que montrent les données (janvier 2025) :**

- **Manhattan** concentre l'essentiel de l'activité (2,53 millions de courses et 57,8 M$), loin devant le Queens (18,8 M$), qui contient les aéroports JFK et LaGuardia.
- **Le jeudi** est le jour le plus chargé. Attention : janvier 2025 compte cinq mercredis, jeudis et vendredis, contre quatre pour les autres jours, ce qui avantage ces trois jours dans un simple comptage.
- **85 %** des courses sont payées par carte et 13 % en espèces.
- **Le pourboire moyen** est le plus élevé vers 5 h du matin (environ 5 $), et le plus bas vers 2 h et 8 h. Je ne prends que les paiements par carte : les pourboires en espèces ne sont pas enregistrés dans les données et vaudraient 0.

---

## 6. Exercice 5 : prédiction du prix d'une course

### 6.1 Démarche

Le projet Python est géré avec **uv** dans `exo5_ml_prediction_service/`. Les données sont lues directement depuis RustFS (`s3://nyc-taxi/nyc_clean/`) avec `pyarrow`.

- **Cible :** `total_amount`, le prix total payé.
- **Variables :** uniquement des informations connues **avant** la course : distance, zones de départ et d'arrivée, type de tarif, fournisseur, nombre de passagers, heure et jour de départ.
- **Fuite de données évitée :** `fare_amount`, `tip_amount`, `tolls_amount` et les surcharges sont des morceaux du prix final. Les donner au modèle lui soufflerait la réponse : la RMSE serait presque nulle, mais le modèle serait inutilisable en pratique.
- **Valeurs aberrantes :** les 36 courses à plus de 500 $ (dont une à 863 380 $) sont retirées avant l'entraînement.
- **Modèle :** `HistGradientBoostingRegressor` de scikit-learn, avec `RatecodeID` traité comme une catégorie. Séparation 80 % entraînement / 20 % test.

### 6.2 Résultats

| Modèle | RMSE (jeu de test) |
|---|---|
| Modèle naïf (prédit toujours la moyenne) | 21,25 |
| **Gradient Boosting** | **5,11** |

**L'objectif d'une RMSE inférieure à 10 est atteint.** Avec une autre graine aléatoire (`random_state=42` au lieu de 100), la RMSE vaut 5,20 : le résultat est stable et ne dépend pas d'un découpage favorable.

![Entraînement du modèle et RMSE](images/exo5_entrainement.png)

Exemples de prédictions :

![Course JFK → Times Square](images/exo5_prediction_jfk.png)

![Course de 2 miles dans l'Upper East Side](images/exo5_prediction_ues.png)

### 6.3 Qualité du code

- **Entraînement et prédiction sous forme de scripts** (`train.py`, `predict.py`), et non de notebooks, comme demandé.
- **Validation des entrées :** la fonction `validate_input` applique les mêmes règles que l'exercice 2. Elle est appelée **à l'entraînement et à la prédiction**, ainsi qu'une seule fonction `build_features`, ce qui garantit que le modèle reçoit toujours des données préparées de la même façon. Une course invalide (distance nulle, zone inconnue…) est refusée avec un message explicite.
- **19 tests unitaires** (pytest) portent sur les données d'entrée, à l'entraînement comme à la prédiction.
- **flake8** ne signale aucune erreur (PEP 8).
- **Docstrings au format NumpyDoc.** pyment (0.3.3) a été utilisé pour générer des squelettes NumpyDoc. Appliqué en écriture sur mes docstrings déjà complètes, il effaçait les sections `Returns` et `Raises` (limite connue de l'outil) : j'ai donc gardé les docstrings complétées à la main.

![Les 19 tests de l'exercice 5](images/exo5_tests.png)

---

## 7. Difficultés rencontrées

| Problème | Solution |
|---|---|
| Erreur d'import sbt : Spark 4.2.0 exige Scala 2.13.18 | passage de `scalaVersion` de 2.13.17 à 2.13.18 |
 |
| Nom de bucket `nyc_taxi` refusé par RustFS | `nyc-taxi` (pas de `_` dans les noms de bucket S3) |
| La configuration S3A n'était pas prise en compte | préfixe `spark.hadoop.` devant les clés `fs.s3a.*` |
| Fichier local introuvable lors de l'envoi vers RustFS | chemin converti en URI absolue (`toAbsolutePath.toUri`) |
| Spark plante sous Java 17 | option `--add-exports java.base/sun.nio.ch=ALL-UNNAMED`, ajoutée aussi dans `build.sbt` pour `sbt run` et `sbt test` |
| `NoClassDefFoundError` dans IntelliJ | rechargement du projet sbt |
| Doublons possibles si l'ingestion est relancée | suppression du mois avant insertion (idempotence) |
| pyment efface des sections de docstrings existantes | docstrings NumpyDoc complétées à la main |

---

## 8. Perspectives

- **Exercice 6 (orchestration), non réalisé faute de temps :** un DAG Airflow mensuel pourrait enchaîner l'exercice 1 puis l'exercice 2 (avec `spark-submit` sur le cluster), en passant l'année et le mois en paramètres. L'idempotence de la branche 2 permettrait de relancer un mois sans risque.
- Traiter plusieurs mois pour entraîner le modèle sur davantage de données et étudier la saisonnalité.
- Proposer une interface Streamlit pour le modèle (option de l'exercice 5).

---

## 9. Utilisation de l'IA

Claude Code a été utilisé comme **tuteur** tout au long du projet : explication des concepts (data lake, Parquet, modèle en flocon, fuite de données…), revue du code, aide au débogage et vérification des résultats.

Il a également rédigé certaines parties : les tests unitaires des exercices 1 et 2, le script `generate_zones.py`, `insertion.sql` et une partie de `creation.sql`, la configuration de Grafana, le module `data.py` et les tests de l'exercice 5, ainsi qu'une première version de ce rapport. Le code principal des exercices 1 et 2 (`Main.scala`), les scripts `train.py` et `predict.py` et le tableau de bord Grafana ont été écrits par moi-même, puis relus avec l'IA.

---

## 10. Relancer le projet

```bash
# 1. Infrastructure
docker compose up -d

# 2. Créer le bucket "nyc-taxi" dans RustFS : http://localhost:9001 (rustfsadmin / rustfsadmin)

# 3. Exercice 1 : télécharger janvier 2025 dans le data lake
cd exo1_data_retrieval && sbt "run 2025 1 direct" && cd ..

# 4. Exercice 3 : créer et remplir les tables de référence
docker exec -i postgres psql -U nyc -d nyc_dwh -v ON_ERROR_STOP=1 < exo3_sql_olap/creation.sql
docker exec -i postgres psql -U nyc -d nyc_dwh -v ON_ERROR_STOP=1 < exo3_sql_olap/insertion.sql

# 5. Exercice 2 : nettoyage, parquet propre et remplissage de fact_trip
cd exo2_data_ingestion && sbt "run 2025 1" && cd ..

# 6. Exercice 4 : http://localhost:3000 (admin / admin) → Dashboards → NYC Taxi

# 7. Exercice 5
cd exo5_ml_prediction_service
uv run pytest
uv run python -m taxi_model.train
uv run python -m taxi_model.predict --distance 17 --pickup-zone 132 --dropoff-zone 230 --rate-code 2
```
