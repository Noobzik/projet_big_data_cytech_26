# Exercice 2 : nettoyage des données et ingestion multi-branche

Lit les fichiers parquet bruts déposés par l'exo 1 dans RustFS (`nyc-raw`), les valide selon le dictionnaire de données de la TLC, puis :
- **branche 1** : écrit un parquet propre dans RustFS, pour le Machine Learning (exo 5) ;
- **branche 2** : charge les courses dans le Data Warehouse PostgreSQL (tables de l'exo 3).

Comme le demande le sujet, c'est **un seul job Spark par mois, avec des branches** :

```
parquet brut du mois (nyc-raw)
   │  nettoyage (Cleaner) : rejet des lignes invalides, correction des codes manquants
   │  (gardé en mémoire pour les deux branches)
   ├──► branche 1 : parquet propre (nyc-clean), pour l'exo 5
   └──► branche 2 : ajout des clés de l'entrepôt en mémoire → PostgreSQL (fact_trip, agg_trip_daily, etl_load)
```

## Prérequis

- Java 17 ou 21, sbt, Docker
- RustFS lancé et rempli par l'exo 1 (`docker compose up -d` à la racine, puis `sbt "run ingest <année> <mois>"` dans `exo1_data_retrieval/`)
- Bucket **`nyc-clean`** créé dans la console RustFS (http://localhost:9001, `rustfsadmin` / `rustfsadmin`), pour la branche 1
- PostgreSQL lancé (`docker compose up -d`) avec les tables de l'exo 3 (créées automatiquement au premier démarrage, voir `exo3_sql_olap/README.md`), pour la branche 2
- Pour lire un fichier local plutôt que RustFS : un fichier téléchargé dans `data/raw/` par l'exo 1 (`sbt "run download 2024 3"`)

## Lancement

Depuis `exo2_data_ingestion/` :

```
sbt "run ingest 2024 3"                             # job mensuel : nettoyage + branches 1 et 2 (lit nyc-raw)
sbt "run ingest 2024 3 ../data/raw/yellow_tripdata_2024-03.parquet"    # idem en lisant un fichier local
sbt "run profile 2024 3"                            # profil qualité du mois 2024-03 dans RustFS
sbt "run profile 2024 3 ../data/raw/yellow_tripdata_2024-03.parquet"   # idem sur un fichier local
sbt "run explore"                                   # schéma, nombre de lignes et extrait de nyc-raw/yellow/
sbt "run explore <chemin>"                          # idem sur un autre chemin (dossier ou fichier parquet)
sbt test                                            # tests unitaires (nettoyage et branche 2)
```

Sous Windows, lancer `sbt` depuis PowerShell ou cmd (Git Bash transmet mal les guillemets à `sbt.bat`). L'avertissement Spark sur `winutils.exe` / `HADOOP_HOME` est sans effet.

`ingest` peut être relancé pour le même mois : il remplace le dossier du mois dans `nyc-clean` et les courses du mois dans PostgreSQL, sans doublons. Il vérifie d'abord que PostgreSQL répond et que son calendrier (`dim_date`, 2020-2030) couvre le mois, pour échouer tout de suite avec un message clair plutôt qu'après plusieurs minutes.

## Organisation du code

`src/main/scala/fr/cytech/ingestion/` :

| Fichier | Rôle |
|---|---|
| `Main.scala` | point d'entrée, lecture des arguments |
| `SparkConfig.scala` | session Spark locale configurée pour RustFS (S3) et en UTC, noms des buckets et chemins d'un mois |
| `WarehouseConfig.scala` | connexion à PostgreSQL (`localhost:5432`, base `nyc_taxi_dw`, `postgres` / `postgres`) |
| `TlcDictionary.scala` | codes autorisés par le dictionnaire de la TLC (vendeurs, tarifs, paiements, zones). **Doit rester identique aux données de référence de `exo3_sql_olap/insertion.sql`**, sinon l'insertion échoue sur les clés étrangères |
| `Cleaner.scala` | règles de nettoyage, communes aux deux branches (voir « Règles de nettoyage ») |
| `Ingestion.scala` | job mensuel : lecture, nettoyage, écriture des deux branches, résumé des lignes rejetées |
| `Warehouse.scala` | branche 2 : clés de l'entrepôt et chargement dans PostgreSQL |
| `Profiler.scala` | profil qualité d'un mois (lecture seule) |

`src/test/scala/fr/cytech/ingestion/` : 25 tests unitaires sur de petites tables construites en mémoire (pas besoin de RustFS ni de PostgreSQL) :
- `CleanerSpec.scala` (20 tests) : au moins un par règle de nettoyage ;
- `WarehouseSpec.scala` (5 tests) : colonnes envoyées à `fact_trip`, clé de date, `load_id` ;
- `TestSpark.scala` : session Spark locale partagée par les tests.

## Sortie de la branche 1 (`nyc-clean`)

Même rangement que les données brutes : `nyc-clean/yellow/year=2024/month=03/` (fichiers `part-*.parquet`). Spark ajoute les colonnes `year` et `month` en lisant tout le dossier `yellow/`.

Les colonnes ont les noms de la table `fact_trip` de l'exo 3 et le même type quel que soit le mois :

| Colonne | Type | Colonne brute |
|---|---|---|
| `vendor_id`, `rate_code_id`, `payment_type_id`, `pickup_location_id`, `dropoff_location_id`, `passenger_count` | int | `VendorID`, `RatecodeID`, `payment_type`, `PULocationID`, `DOLocationID`, `passenger_count` |
| `pickup_datetime`, `dropoff_datetime` | timestamp (sans fuseau horaire) | `tpep_pickup_datetime`, `tpep_dropoff_datetime` |
| `store_and_fwd_flag` | string | même nom |
| `trip_distance` et tous les montants (`fare_amount`, ..., `total_amount`, `airport_fee`, `cbd_congestion_fee`) | double | mêmes noms (`Airport_fee` renommé) ; `cbd_congestion_fee` est NULL avant 2025 |

Pour l'exo 5 : `passenger_count` peut être NULL (inconnu), `rate_code_id` vaut 99 quand il est inconnu, et les annulations (montants négatifs) sont présentes. Voir « Règles de nettoyage » pour filtrer le jeu d'entraînement.

## Le profil qualité (`profile`)

Pour un mois donné, sans rien écrire, il affiche :
- le nombre de valeurs NULL par colonne ;
- les problèmes de dates : prise en charge hors du mois du fichier, dépose avant la prise en charge, durée nulle ou supérieure à 24 h ;
- les codes absents du dictionnaire de la TLC (vendeur, tarif, paiement, zones hors 1-265, indicateur Y/N) ;
- les valeurs suspectes : 0 passager, plus de 6 passagers, distance nulle ou > 100 miles, montants négatifs, prix > 500 $ ;
- la cohérence de `total_amount` avec la somme de ses composantes ;
- pour les montants négatifs : combien sont l'annulation d'une autre ligne (même course, montant opposé) ;
- des tableaux par vendeur et par type de paiement, la répartition des codes, et les quantiles (min, 1 %, médiane, 99 %, max) des distances, durées et montants.

Les seuils (100 miles, 500 $, 24 h, 6 passagers) servent seulement à signaler des valeurs ; ce ne sont pas encore des règles de rejet.

## Résultats sur mars 2024 (3 582 628 courses)

**Les codes sont propres.** Aucun vendeur, tarif, paiement ou zone hors du dictionnaire. Seuls les vendeurs 1, 2 et 6 apparaissent.

**Les courses « Flex Fare » (paiement 0) expliquent toutes les valeurs NULL.** 426 190 courses (11,9 %) ont `payment_type = 0` ; ce sont exactement celles qui n'ont ni `passenger_count`, ni `RatecodeID`, ni `store_and_fwd_flag`, ni `congestion_surcharge`, ni `Airport_fee`. Ce n'est pas une donnée manquante au hasard, mais un autre type de course (prix fixé à la réservation). Les 460 courses du vendeur 6 sont toutes de ce type.

**Les montants négatifs sont des annulations, pas des erreurs de saisie.** 1,6 % des courses ont un montant négatif. Ils sont concentrés sur les paiements « no charge » (30 % de ces courses) et « dispute » (46 %), quasi absents en espèces (2 %) et absents en carte bancaire.

**Une annulation est une deuxième ligne, pas une deuxième course.** Sur les 44 311 lignes dont `total_amount` est négatif, 38 899 (88 %) ont une « jumelle » positive : même vendeur, mêmes heures, mêmes zones, et dans 38 391 cas exactement le montant opposé. La course est donc enregistrée une fois, puis annulée par une ligne de signe contraire. Garder les deux lignes donne le bon chiffre d'affaires net (elles s'annulent), mais compter chaque ligne comme une course compterait ces courses deux fois. 5 412 lignes négatives n'ont pas de jumelle dans le mois.

**`passenger_count = 0` vient presque uniquement du vendeur 1** (4,6 % de ses courses, contre 0,01 % pour le vendeur 2) : le chauffeur ne remplit pas le champ. 0 veut donc dire « inconnu », pas « aucun passager ».

**`total_amount` n'est pas toujours la somme de ses composantes** (30,6 % des courses). Pour le vendeur 1, c'est le cas de 91,7 % des courses, dont 75,5 % parce que le supplément congestion (2,50 $) est **déjà compris dans `extra`** et compté une deuxième fois dans `congestion_surcharge`. Le reste des écarts (vendeur 1 et 11 % des courses du vendeur 2) n'est pas encore expliqué. Conséquences : `total_amount` est la valeur de référence (elle vient du taximètre), il ne faut pas additionner `extra` et `congestion_surcharge` dans le dashboard, et les composantes ne doivent pas servir de variables pour prédire le prix (exo 5).

**Peu de problèmes de dates.** 23 courses hors du mois (19 le 29/02, 2 le 01/04, 2 le 31/12/2002), 117 déposes avant la prise en charge, 1 011 durées nulles, 20 durées de plus de 24 h.

**Piège du fuseau horaire.** Les heures des courses n'ont pas de fuseau horaire (heure locale de New York). Une première version du profil, qui calculait les durées avec `timestampdiff` dans le fuseau de l'ordinateur (Europe/Paris), trouvait 637 déposes avant la prise en charge au lieu de 117 : la nuit du 31 mars 2024, la France passe à l'heure d'été et l'heure 02:00-02:59 n'existe pas, Spark décale donc ces heures d'une heure. Le même piège est apparu dans la branche 2 : l'écriture JDBC de Spark convertit les heures avec le fuseau de la JVM (et non celui de Spark SQL), et une course du 31/03 à 02:53 arrivait dans PostgreSQL à 03:53, après sa dépose, ce que la contrainte `chk_trip_chronology` refusait. Le job fixe maintenant **les deux** fuseaux à UTC (pas d'heure d'été) : celui de Spark SQL et celui de la JVM (`SparkConfig`). La règle des 24 h et la clé de date sont en plus calculées sans fuseau ; des tests unitaires vérifient ces cas. Vérification dans PostgreSQL : les 3 127 courses du 31/03 entre 02:00 et 02:59 ont gardé leur heure de New York.

**Distances et montants extrêmes.** 2,4 % de distances nulles, 122 courses de plus de 100 miles (maximum 176 836 miles), 30 prix au-delà de 500 $. La médiane est de 1,75 mile, 12,5 minutes et 20,52 $ au total ; 99 % des courses font moins de 19,9 miles et de 103,36 $.

## Règles de nettoyage (décidées)

**Principe : l'exo 2 rejette seulement ce qui est invalide ; l'exo 5 choisit lui-même ses données d'entraînement.**

- *Invalide* : la ligne viole le dictionnaire de la TLC, une contrainte de la base, ou la physique (dépose avant la prise en charge, course de 176 836 miles). Elle est fausse pour tout usage : l'exo 2 la retire, de la même façon pour les deux branches.
- *Atypique mais réelle* : une annulation, une course à distance nulle, un prix négocié à 600 $. Ces lignes décrivent l'activité réelle : l'entrepôt les garde. Savoir si elles aident ou gênent le modèle est une question de ML, traitée dans l'exo 5 (en Python, mesurée par la RMSE).

Le parquet de la branche 1 contient donc des données **valides**, pas des données déjà filtrées pour un modèle précis.

| Cas | Proportion (mars 2024) | Exo 2 (les deux branches) | Exo 5 (pistes) |
|---|---|---|---|
| Prise en charge hors du mois du fichier | 0,001 % | **rejet** (nécessaire au rechargement idempotent de l'exo 3) | — |
| Dépose avant la prise en charge | 0,003 % | **rejet** (contrainte `chk_trip_chronology`) | — |
| Code hors dictionnaire | 0 % | **rejet** (clés étrangères) | — |
| Durée > 24 h | 0,001 % | **rejet** (taximètre resté allumé) | — |
| Distance > 500 miles | < 0,001 % | **rejet** (impossible) | — |
| `RatecodeID` NULL (Flex Fare) | 11,9 % | remplacé par 99 (« inconnu ») | — |
| `passenger_count = 0` ou > 6 | 1,1 % | remplacé par NULL (« inconnu ») | — |
| Montants négatifs (annulations) | 1,6 % | **gardés** : le chiffre d'affaires net en tient compte ; l'agrégat de l'exo 3 ne les compte pas comme des courses | à exclure |
| Distance ou durée nulle | 2,4 % / 0,03 % | gardées | à exclure |
| Prix > 500 $, distance entre 100 et 500 miles | < 0,01 % | gardés | à tester (par ex. retirer les 0,1 % extrêmes) |
| Paiements Flex Fare, no charge, dispute (0, 3, 4) | 14,4 % | gardés | entraîner sur carte et espèces (1, 2) seulement, à tester |

## Résultat du nettoyage sur mars 2024

`sbt "run ingest 2024 3"` :

| | Lignes | Part |
|---|---|---|
| Lues | 3 582 628 | 100 % |
| **Valides (écrites dans `nyc-clean`)** | **3 582 373** | 99,993 % |
| Rejetées | 255 | 0,007 % |
| dont dépose avant la prise en charge | 117 | 0,003 % |
| dont distance > 500 miles | 95 | 0,003 % |
| dont prise en charge hors du mois | 23 | 0,001 % |
| dont durée > 24 h | 20 | 0,001 % |

Presque tout est gardé : c'est voulu (seules les lignes invalides sont rejetées). Les corrections touchent davantage de lignes : environ 426 000 codes tarifaires manquants (courses Flex Fare) remplacés par 99, et environ 40 000 nombres de passagers (0 ou plus de 6) remplacés par NULL.

## Branche 2 : chargement dans PostgreSQL

Elle suit la procédure de chargement mensuel de l'exo 3 (voir `exo3_sql_olap/README.md`) :

| Étape | Quoi |
|---|---|
| 0 | vérifier que PostgreSQL répond et que `dim_date` couvre le mois (au début du job, avant tout calcul) |
| 1 | ouvrir le chargement : `INSERT INTO etl_load ... RETURNING load_id` (statut `running`) |
| 2 | `SELECT delete_month(année, mois)` : supprime les courses du mois déjà présentes, quel que soit le chargement qui les a insérées |
| 3 | en mémoire : ajouter `pickup_date_id` (`AAAAMMJJ`) et `load_id` aux courses nettoyées |
| 4 | écrire les courses dans `fact_trip` (Spark JDBC, 4 connexions en parallèle, insertions groupées par 10 000) |
| 5 | `SELECT refresh_agg_month(année, mois)` : recalcule `agg_trip_daily` pour ce mois |
| 6 | clôturer : statut `success`, lignes lues / chargées / rejetées, heure de fin |

En cas d'erreur, le chargement est marqué `failed` et l'erreur est relancée. **Relancer le mois suffit à réparer** : l'étape 2 supprime ce qu'un chargement raté a pu laisser. Les étapes 0, 1, 2, 5 et 6 sont de petites requêtes SQL envoyées par une connexion JDBC simple ; seule l'étape 4 passe par Spark. Les courses nettoyées sont gardées en mémoire (`persist`) entre les deux branches, pour ne pas relire et renettoyer le fichier brut.

Les heures de `etl_load` (`started_at`, `finished_at`) sont en UTC.

### Résultat sur mars 2024

| Vérification | Résultat |
|---|---|
| Durée | 4 min 21 s pour tout le job, dont 3 min 08 s pour la branche 2 |
| `etl_load` | statut `success`, 3 582 628 lues, 3 582 373 chargées, 255 rejetées |
| `fact_trip` | 3 582 373 lignes (1 Go avec ses index) |
| `agg_trip_daily` | 56 452 lignes (63 fois moins que `fact_trip`) : 3 538 064 courses et 44 309 lignes d'annulation, mêmes totaux que `fact_trip` (chiffre d'affaires net 97 154 428,29 $) |
| Rechargement | un deuxième chargement du mois a d'abord supprimé les 3 582 373 courses du précédent : une seule copie du mois |
| Index BRIN sur la date | 56 Ko (contre 154 Mo pour le B-tree de la clé primaire) |

Volume à prévoir : environ 1 Go par mois dans PostgreSQL, donc **20 à 30 Go pour deux ans**. Le disque de Docker doit être sur un lecteur qui a cette place (Docker Desktop → Settings → Resources → Advanced → Disk image location).

## Problèmes rencontrés sous Windows

- **Un autre PostgreSQL installé sur Windows** (service `postgresql-x64-*`) peut occuper le port 5432 : Spark se connecte alors à lui et non au conteneur (erreur d'authentification, en français). Solution : arrêter le service (`Stop-Service postgresql-x64-18` en administrateur, puis `Set-Service ... -StartupType Manual`).
- **Disque C: plein** : le disque virtuel de Docker est sur C: par défaut et grossit avec PostgreSQL. Le déplacer sur un autre lecteur (voir ci-dessus) : quitter Docker Desktop, `wsl --shutdown`, relancer Docker Desktop, puis changer l'emplacement du disque.
- Un chargement interrompu brutalement (machine ou Docker arrêtés) peut rester au statut `running` dans `etl_load` : le relancer suffit, l'ancienne ligne reste dans l'historique.

## État

- Fait : lecture des données brutes depuis RustFS (`explore`), profil qualité d'un mois (`profile`), règles de nettoyage implémentées et testées (`Cleaner`), branche 1 (parquet propre vers `nyc-clean`), branche 2 (chargement PostgreSQL idempotent avec suivi dans `etl_load`), 25 tests unitaires ; tout vérifié sur mars 2024
- Chargé : les 12 mois de 2024 et janvier 2025, dans `nyc-clean` et dans PostgreSQL
