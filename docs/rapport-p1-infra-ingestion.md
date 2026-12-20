# Infrastructure, collecte (exo 1) et alimentation de l'entrepôt (exo 2, branche 2)

*Partie rédigée par MASMOUDI Aziz (P1). Code : `docker-compose.yml`,
`.env.example`, `exo1_data_retrieval/`, `exo2_data_ingestion/`
(`FactTrip.scala`, `WarehouseWriter.scala`, `WarehouseConfig.scala`),
`mlflow_server/`, `spark_cluster/`, `Makefile`.
PR : [#1](https://github.com/amasmoudi-tech/projet-big-data-groupe/pull/1),
[#4](https://github.com/amasmoudi-tech/projet-big-data-groupe/pull/4),
[#11](https://github.com/amasmoudi-tech/projet-big-data-groupe/pull/11),
[#12](https://github.com/amasmoudi-tech/projet-big-data-groupe/pull/12).*

## 1. Rôle et périmètre

P1 a pris en charge le socle technique sur lequel les trois autres parties
s'appuient, puis la dernière étape de l'exercice 2 : l'écriture des courses
validées dans l'entrepôt PostgreSQL.

| Sujet | Contenu | PR |
|---|---|---|
| Socle | dépôt du groupe, arborescence, `.env`, PostgreSQL, bucket RustFS | #1 |
| Exo 1 | collecte des fichiers TLC : modes `local`, `upload` et `direct` | #1 |
| Exo 2, branche 2 | courses validées → `fact_trip`, journaux `ops.ingestion_log` et `ops.dq_metrics` | #4 |
| MLflow | serveur partagé pour l'exo 5 : métadonnées dans PostgreSQL, modèles dans RustFS | #11 |
| Cluster | `sbt assembly`, image Spark avec le connecteur S3A, `spark-submit` sur le cluster | #12 |
| Makefile | une commande par étape : `make up`, `make ingest`, `make train`, `make test`… | #12 |
| Validation | test complet sur un clone neuf du dépôt (section 8) | — |

P1 a aussi relu et testé les PR de la branche 1 (#2), de l'entrepôt (#3), de
la robustesse de l'exo 1 (#9) et du dashboard final (#15).

## 2. Architecture de l'infrastructure

```
 TLC (CloudFront)                                         Navigateur
       │ HTTPS                                                 ▲
       ▼                                                       │
 ┌───────────┐  exo 1   ┌──────────────────────────┐   ┌──────────────┐
 │  Cluster  │ ───────▶ │ RustFS (S3)  datalake/   │   │  Dashboard   │
 │  Spark    │          │   nyc_raw/   nyc_clean/  │   │  Streamlit   │
 │ 1 master  │ ◀─────── │   quarantine/  mlflow/   │   │  (exo 4)     │
 │ 2 workers │  exo 2   └──────────────────────────┘   └──────┬───────┘
 └─────┬─────┘                    ▲                           │ lecture seule
       │ JDBC (branche 2)         │ modèles                    │
       ▼                          │                           ▼
 ┌─────────────────────────────┐  │  ┌────────┐    ┌──────────────────┐
 │ PostgreSQL 16               │◀─┼──│ MLflow │◀───│ exo 5 : train.py │
 │  nyc_dw : fact_trip, dims,  │  │  │ 3.18.1 │    │ et API /predict  │
 │           ops.*             │  └──└────────┘    └──────────────────┘
 │  mlflow : runs, registre    │
 └─────────────────────────────┘
```

Tous les services sont décrits dans `docker-compose.yml` et partagent le
réseau `spark-net`. Entre conteneurs, ils se joignent par leur nom (`rustfs`,
`postgres`, `spark-master`) ; depuis la machine, par `localhost`.

| Service | Rôle | Accès depuis la machine |
|---|---|---|
| `rustfs` | Data Lake compatible S3 (volume `rustfs-data`) | API 9000, console 9001 |
| `rustfs-init` | crée le bucket `datalake` et ses préfixes, puis s'arrête | — |
| `postgres` | entrepôt `nyc_dw` (volume `pg-data`) ; exécute les scripts de l'exo 3 au premier démarrage | `POSTGRES_PORT`, 5432 par défaut |
| `mlflow-db-init` | crée la base `mlflow` si elle manque, puis s'arrête | — |
| `mlflow` | suivi des entraînements et registre des modèles | 5001 |
| `spark-master`, `spark-worker-1`, `spark-worker-2` | cluster Spark 4.2.0 (2 cœurs et 2 Go par worker) | 8080 (interface), 7077 |
| `dashboard` | exo 4 | 8501 |

**Choix et justifications**

- **Secrets hors du code.** Tous les identifiants sont dans `.env`, ignoré par
  git ; `.env.example` sert de modèle avec des valeurs `change_me_*`. Les
  identifiants présents en dur dans le dépôt de départ
  (`spark-defaults.conf`) ont été retirés. Le code Scala et Python lit
  uniquement les variables d'environnement.
- **Initialisation automatique.** Un `docker compose up` sur une machine vierge
  suffit : `rustfs-init` crée le bucket, PostgreSQL exécute
  `exo3_sql_olap/*.sql`, `mlflow-db-init` crée la base de MLflow. Les services
  qui en dépendent attendent leur fin (`depends_on` avec
  `condition: service_completed_successfully` ou `service_healthy`).
- **Un bucket, trois préfixes.** `nyc_raw/`, `nyc_clean/` et `quarantine/`
  sont des préfixes du bucket `datalake`, et non trois buckets : S3 refuse le
  caractère « _ » dans un nom de bucket.
- **Port PostgreSQL configurable.** Le port exposé suit `POSTGRES_PORT`. Sur une
  machine où un autre PostgreSQL occupe déjà 5432, il suffit de changer cette
  variable ; les jobs lancés depuis la machine lisent la même valeur.

## 3. Exercice 1 : collecte des données

Le programme `exo1_data_retrieval` récupère les fichiers mensuels des taxis
jaunes publiés par la TLC (`yellow_tripdata_AAAA-MM.parquet`) et les dépose
dans `s3a://datalake/nyc_raw/`. Il répond aux trois questions de l'énoncé avec
trois modes :

| Mode | Question | Ce qu'il fait |
|---|---|---|
| `local` | 1 | télécharge le mois dans `data/raw/` |
| `upload` | 2 | envoie le fichier de `data/raw/` vers RustFS |
| `direct` | 3 | copie le flux HTTP directement dans RustFS, sans écrire sur le disque |

```bash
sbt "run direct 2025-01"
sbt "run direct --from 2024-10 --to 2025-03"   # plage de mois, bornes incluses
```

L'écriture dans RustFS passe par l'API `FileSystem` de Hadoop (connecteur
S3A), la même que celle de Spark : le programme n'a pas besoin d'un autre
client S3, et la configuration (`fs.s3a.*`) est commune aux exos 1 et 2.
Le mode `direct` est celui utilisé par le pipeline : il évite de stocker
deux fois chaque fichier et fonctionne aussi depuis un conteneur du cluster.

La première version (PR #1) contenait les trois modes et 7 tests. Adem (P2) l'a
ensuite rendue robuste (PR #9, relue et testée par P1) : plages de mois, un
fichier temporaire `.part` renommé une fois complet (un fichier tronqué n'est
jamais visible), délais d'attente HTTP, message clair pour un mois pas encore
publié, et codes de sortie 0, 1 et 2. L'exo 1 compte aujourd'hui 27 tests.

Pendant la mise en place, une coquille du README du professeur a été corrigée :
`fs.s3a.connection.ssl.enable` est ignoré sans erreur, le nom correct est
`fs.s3a.connection.ssl.enabled`.

## 4. Exercice 2, branche 2 : alimentation de l'entrepôt

### 4.1 Place dans le job

Le job de l'exo 2 lit le fichier brut du mois **une seule fois**, le valide
selon le contrat de données de la branche 1 (P2), puis garde le résultat en
mémoire (`persist(MEMORY_AND_DISK)`) pour l'écrire vers trois sorties :

1. `nyc_clean/` : courses valides, en parquet (branche 1) ;
2. `quarantine/` : courses rejetées, avec la règle enfreinte (branche 1) ;
3. **`fact_trip` dans PostgreSQL (branche 2)**.

Pour que les deux branches puissent avancer en parallèle sans conflit, les
sorties partagent une interface commune (`ValidatedSink`). La branche 2 est la
classe `WarehouseWriter`, branchée dans `Main.scala` à côté des sorties de la
branche 1.

### 4.2 Transformation des courses en faits (`FactTrip.scala`)

`FactTrip.build` est une transformation pure, sans écriture, ce qui permet de
la tester sur des DataFrames construits à la main.

- **Clés des dimensions.** Les identifiants TLC (fournisseur, code tarifaire,
  type de paiement, zones de départ et d'arrivée) sont remplacés par les clés
  techniques du modèle en flocon de l'exo 3, lues dans PostgreSQL. Les
  dimensions ont au plus 265 lignes : elles sont diffusées à chaque exécuteur
  (`broadcast`), ce qui évite de redistribuer les millions de courses.
- **Jointures externes et contrôle.** Les jointures sont `left` : une course
  dont l'identifiant n'existe pas dans une dimension garde une clé nulle au
  lieu de disparaître. `FactTrip.unresolved` les compte, et le job **s'arrête
  avec un message explicite** s'il en trouve. Une telle course violerait une
  clé étrangère, et surtout le signal indique que le contrat YAML de P2 et
  `insertion.sql` de P3 ne sont plus alignés : mieux vaut arrêter que perdre
  des courses en silence.
- **Colonnes calculées.** Date et heure de prise en charge (clés de
  `dim_date` et `dim_time`), durée en minutes, mois source, et
  `is_congestion_zone_trip` (vrai si un péage urbain de Manhattan a été
  facturé, en vigueur depuis le 5 janvier 2025).
- **Types.** Les montants sont convertis en `DECIMAL(12,2)`, comme dans la
  table : aucun arrondi flottant n'arrive dans l'entrepôt. Un péage urbain
  absent vaut 0, car la colonne est `NOT NULL`.

### 4.3 Écriture (`WarehouseWriter.scala`)

Pour chaque mois, l'écriture suit cet ordre :

1. `ops.ingestion_log` passe à `started` ;
2. les jours du mois manquants sont ajoutés à `dim_date` (`insertion.sql` ne
   charge que d'octobre 2024 à mars 2025 ; on peut ainsi ingérer n'importe
   quel mois) ;
3. les dimensions sont lues, les faits construits et contrôlés (4.2) ;
4. les lignes du mois déjà présentes dans `fact_trip` sont supprimées ;
5. les nouvelles lignes sont ajoutées par JDBC ;
6. `ops.ingestion_log` passe à `success` avec les comptages, et
   `ops.dq_metrics` reçoit le nombre de rejets par règle.

En cas d'erreur, le mois passe à `failed`. Le dashboard (exo 4) lit ces deux
tables pour sa page Qualité des données.

**Relance sans doublon.** Relancer un mois le remplace : l'étape 4 supprime ses
lignes avant d'écrire, et les tables `ops` sont mises à jour avec
`INSERT … ON CONFLICT DO UPDATE`. On peut donc relancer un mois après une
correction, ou relancer tout un backfill, sans jamais doubler les courses.
Vérifié : après deux exécutions de janvier, `fact_trip` contient toujours
3 252 954 courses pour ce mois.

**Performance.** Écriture par lots de 10 000 lignes sur 8 connexions en
parallèle, avec l'option `reWriteBatchedInserts=true` du driver PostgreSQL,
qui regroupe les `INSERT` d'un lot en une seule requête. Sur le cluster, le
job complet d'un mois (lecture, validation, trois écritures) prend environ
1 minute.

**Limite assumée.** La suppression (étape 4) et l'écriture Spark (étape 5,
plusieurs connexions) ne sont pas dans une même transaction. Si le job
s'arrête entre les deux, le mois est incomplet, mais `ops.ingestion_log`
l'indique (`failed`) et il suffit de relancer le mois. Une transaction unique
obligerait à écrire depuis une seule connexion, beaucoup plus lentement.

**Configuration.** `WarehouseConfig` lit `POSTGRES_HOST`, `POSTGRES_PORT`,
`POSTGRES_DB`, `POSTGRES_USER` et `POSTGRES_PASSWORD` ; le mot de passe
n'apparaît jamais dans les journaux.

### 4.4 Résultats sur le premier trimestre 2025

| Mois | Lignes lues | Valides | Rejetées | Taux de rejet |
|---|---:|---:|---:|---:|
| janvier 2025 | 3 475 226 | 3 252 954 | 222 272 | 6,40 % |
| février 2025 | 3 577 543 | 3 306 752 | 270 791 | 7,57 % |
| mars 2025 | 4 145 257 | 3 827 504 | 317 753 | 7,67 % |
| **Total** | **11 198 026** | **10 387 210** | **810 816** | **7,24 %** |

`fact_trip` contient exactement les 10 387 210 courses valides (2,9 Go avec
ses index), dont 7 432 741 (71,6 %) facturées du péage urbain.

Rejets par règle, tels qu'enregistrés dans `ops.dq_metrics` (règles du
contrat de P2) :

| Règle | Courses rejetées |
|---|---:|
| `montants_positifs` | 537 234 |
| `distance_positive` | 294 386 |
| `depose_apres_prise_en_charge` | 29 495 |
| `airport_fee_tarif` | 830 |
| `mta_tax_tarif` | 201 |
| `cbd_congestion_fee_tarif` | 139 |
| `prise_en_charge_dans_le_mois` | 86 |
| `congestion_surcharge_tarif` | 1 |
| 6 autres règles (zones, fournisseur, paiement…) | 0 |

Une course peut enfreindre plusieurs règles : la somme (862 372) dépasse donc
le nombre de courses rejetées (810 816).

## 5. Serveur MLflow

L'exo 5 (P4) enregistrait au départ ses entraînements dans un dossier local
`mlruns/`, propre à chaque machine. P1 a ajouté un serveur MLflow partagé dans
`docker-compose.yml` :

- **Métadonnées** (runs, paramètres, métriques, versions du registre) dans une
  base PostgreSQL `mlflow`, séparée de `nyc_dw` pour ne pas mélanger l'entrepôt
  et l'outillage. Le service `mlflow-db-init` la crée au démarrage si elle
  manque. Un script d'initialisation de PostgreSQL n'aurait pas suffi : il ne
  s'exécute que sur un volume vide, donc pas chez les membres dont la base
  existait déjà.
- **Modèles et fichiers** dans RustFS, sous `s3://datalake/mlflow/`. Le serveur
  les sert lui-même (`--serve-artifacts`) : `train.py` et l'API n'ont besoin
  que de l'adresse du serveur, pas des clés S3.
- **Image** `mlflow_server/Dockerfile` : l'image officielle MLflow 3.18.1 (même
  version que l'exo 5), plus le driver PostgreSQL et `boto3`.
- **Port 5001** sur la machine : le port 5000 est pris par le récepteur AirPlay
  de macOS.

Pour l'utiliser : `MLFLOW_TRACKING_URI=http://localhost:5001` (ligne prête dans
`.env.example`). Testé : `train.py` enregistre le run et le modèle
`taxi-fare`, et l'API de l'exo 5 charge `models:/taxi-fare/latest` depuis le
serveur.

## 6. Exécution sur le cluster Spark

Au départ, les jobs ne tournaient qu'en local (`sbt run`). La PR #12 les fait
tourner sur le cluster du `docker-compose.yml`.

**Jars légers (`sbt assembly`).** Spark est déclaré `provided` dans les deux
`build.sbt` : il est déjà présent sur le cluster et n'est pas copié dans les
jars. Ceux-ci ne contiennent que notre code, le driver PostgreSQL et le lecteur
YAML du contrat : **49 Ko** pour l'exo 1 et **1,7 Mo** pour l'exo 2. `sbt run`
garde tout le classpath, donc le travail en local et les tests ne changent pas.

**Connecteur S3A dans l'image du cluster.** L'image `apache/spark:4.2.0`
contient le client Hadoop mais pas `hadoop-aws` ni le SDK AWS, nécessaires pour
lire et écrire dans RustFS. Le SDK pèse à lui seul 654 Mo : l'embarquer dans
chaque jar aurait produit des jars de plus de 700 Mo. Il est donc ajouté une
fois pour toutes à l'image du cluster par `spark_cluster/Dockerfile`, avec les
mêmes versions que celles utilisées en local (hadoop-aws 3.5.0, SDK AWS
2.35.4). Docker vérifie chaque fichier téléchargé avec sa somme SHA-256.

**Lancement.** `spark-submit --master spark://spark-master:7077` en mode
client, depuis le conteneur `spark-master` où le dossier `jobs/` est monté.
Driver 2 Go, un exécuteur par worker (2 cœurs, 1,5 Go). Dans le réseau Docker,
les jobs utilisent `rustfs:9000` et `postgres:5432` : le Makefile passe ces
adresses aux conteneurs, à la place de celles du `.env` prévues pour la
machine.

| Mesure sur le cluster | Résultat |
|---|---|
| exo 2, février 2025 | 1 min 06, 3 306 752 courses réécrites, aucun doublon |
| `make ingest MONTH=2025-03` (exos 1 et 2) | 1 min 31, téléchargement compris |
| `make ingest FROM=2025-01 TO=2025-02` sur un clone neuf | 3 min 31, construction des jars comprise |

## 7. Makefile

Le `Makefile` évite de retenir les commandes de chaque exercice. `make` seul
affiche l'aide.

| Commande | Effet |
|---|---|
| `make up` / `make down` | démarre (et construit au premier lancement) ou arrête la stack |
| `make ingest MONTH=2025-01` | exos 1 et 2 sur le cluster pour un mois |
| `make ingest FROM=2024-10 TO=2025-03` | backfill d'une plage de mois |
| `make ingest-local` | mêmes jobs avec `sbt run`, sans le cluster |
| `make train ARGS="…"` | entraînement de l'exo 5 |
| `make dashboard` / `make api` | dashboard (8501) / API de prédiction (8000) |
| `make test` | `sbt test`, flake8 et pytest, comme la CI |

`make ingest` reconstruit les jars uniquement si le code Scala a changé, et
s'arrête au premier mois en échec.

## 8. Validation

**Test sur machine propre (19 décembre).** Clone neuf de `main`, `.env` créé
depuis `.env.example`, puis uniquement les commandes du README :

| Étape | Durée | Résultat |
|---|---|---|
| `make up` | 3 min 56 | 7 services démarrés, base `mlflow` et bucket créés |
| `make ingest FROM=2025-01 TO=2025-02` | 3 min 31 | mêmes chiffres qu'en 4.4 pour janvier et février |
| `make train` (ridge, 5 %, vers MLflow) | ≈ 1 min | RMSE 4,58 $ (référence tarifaire : 6,77 $), MAE 2,63 $ ; modèle enregistré dans le registre |
| `make api` | — | modèle chargé depuis MLflow, devis de 79,36 $ pour Midtown → JFK |
| dashboard | — | 6 559 706 courses ; page Qualité : 493 063 rejets (somme exacte des deux mois) |
| `make test` | — | 27 + 67 tests Scala, 113 tests Python, flake8 sans erreur |

Limite du test : Docker, Java, sbt et uv étaient déjà installés sur la machine.

**Tests automatiques.** La branche 2 est couverte par `FactTripSpec` (clés des
dimensions, clé inconnue détectée avant l'écriture, colonnes et types identiques à la table, durée, péage, fichiers antérieurs au péage) et
`WarehouseConfigSpec` (variables obligatoires, port invalide, mot de passe
absent des journaux). La CI du groupe (PR #8, Adem) lance tous les tests à
chaque PR.

## 9. Difficultés rencontrées

| Problème | Solution |
|---|---|
| Spark 4.2.0 dépend de `scala-library` 2.13.18, plus récente que le Scala 2.13.17 imposé par le dépôt du professeur : sbt bloque la mise à jour | option `allowUnsafeScalaLibUpgrade` dans les `build.sbt`, pour garder la version imposée |
| Tests Spark en échec sur Java 17 (`IllegalAccessException` sur `sun.util.calendar`) en convertissant des dates | option JVM `--add-opens=java.base/sun.util.calendar=ALL-UNNAMED` |
| Port 5432 déjà occupé par un autre PostgreSQL sur une machine du groupe | port exposé configurable (`POSTGRES_PORT`) |
| Base `mlflow` absente sur les volumes PostgreSQL déjà créés | conteneur `mlflow-db-init` exécuté à chaque démarrage |
| Jars de plus de 700 Mo avec le connecteur S3A | Spark `provided`, S3A dans l'image du cluster (section 6) |
| Port 5000 pris par AirPlay sur macOS | MLflow exposé sur 5001 |

## 10. Limites et pistes

- La suppression et la réécriture d'un mois ne sont pas atomiques (4.3) ; une
  table de transit suivie d'un échange en une transaction lèverait cette limite.
- Les jobs sont lancés à la main ou par `make`. Un orchestrateur (Airflow, par
  exemple) pourrait lancer chaque mois automatiquement à sa publication.
- Le cluster local (2 workers de 2 Go) suffit pour un mois à la fois ; un
  backfill de plusieurs années demanderait plus de mémoire, ou des fichiers
  découpés.
- Le test sur machine propre n'a pas été refait sur un poste sans Java ni sbt :
  le premier lancement y est plus long, à cause des 654 Mo du connecteur S3A.
