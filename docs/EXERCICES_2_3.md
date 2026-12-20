# Exercices 2 (branche 2) et 3 — entrepôt PostgreSQL

## Correspondance avec l'énoncé

Le sujet `Projet-BD.pdf`, page 2, demande de créer le modèle multidimensionnel en SQL
avant d'implémenter l'ingestion Scala/Spark. Il décrit un même job Spark qui se
sépare en deux branches après validation du Parquet mensuel.

Les livrables sont :

- [`creation.sql`](../exo3_sql_olap/creation.sql) : schéma `taxi`, dimensions, faits,
  clés primaires et étrangères, contraintes, index et staging ;
- [`insertion.sql`](../exo3_sql_olap/insertion.sql) : codes métier et géographie TLC ;
- [`EntrepotPostgres.scala`](../exo2_data_ingestion/src/main/scala/EntrepotPostgres.scala) :
  transformations en mémoire, écriture JDBC et publication transactionnelle ;
- [`chargement.sql`](../exo2_data_ingestion/src/main/resources/chargement.sql) :
  alimentation du calendrier et remplacement des faits d'un mois ;
- [`requetes.sql`](../exo3_sql_olap/requetes.sql) : exemples d'analyse et rapprochement des chargements.
- [`VerifierTaxisPostgres.scala`](../exo2_data_ingestion/src/main/scala/VerifierTaxisPostgres.scala) :
  comparaison du Parquet nettoyé et des 26 colonnes métier chargées dans PostgreSQL.

## Choix du modèle et grain

Nous choisissons un **flocon**. Les dimensions géographiques sont normalisées en
zones, arrondissements et catégories de service. Le calendrier suit la hiérarchie
jour → mois → année. Cela matérialise les hiérarchies d'analyse et évite de répéter
leurs libellés dans chaque course. Les dimensions courtes de fournisseur, tarif,
paiement et transmission restent directement reliées aux faits.

La contrepartie est un nombre de jointures supérieur à un modèle en étoile. Les
dimensions sont petites, leurs clés sont indexées et les index des faits portent
sur les dates et zones utilisées pour l'analyse. Une seule table de faits suffit
car le processus métier étudié est la course de taxi.

```mermaid
flowchart LR
    F[fait_course] -->|fournisseur_id| V[dim_fournisseur]
    F -->|tarif_id| T[dim_tarif]
    F -->|paiement_id| P[dim_paiement]
    F -->|transmission| S[dim_transmission]
    F -->|zone_depart_id / zone_arrivee_id| Z[dim_zone]
    Z --> A[dim_arrondissement]
    Z --> C[dim_service]
    F -->|date_depart / date_arrivee| J[dim_jour]
    J --> M[dim_mois]
    M --> Y[dim_annee]
    F -->|mois_source| L[chargement_mensuel]
```

**Grain : une ligne du fichier source représente une course.** Aucune agrégation
n'est effectuée pendant l'ingestion. Deux lignes identiques du fichier restent
deux courses. `course_id` est une clé technique ; `(mois_source, ligne_source)`
identifie une ligne au sein du chargement publié. Ces identifiants techniques
peuvent changer après le remplacement d'un mois.

Les mesures comprennent la distance en miles, la durée en secondes, le nombre de
passagers et les composantes tarifaires en dollars. `montant_total` reprend
`total_amount` sans recalculer une somme susceptible de modifier la donnée source.
Les moyennes sont calculées lors des requêtes à partir des faits.

## Référentiels et transformations

Les codes et libellés proviennent du
[dictionnaire officiel TLC, version du 18 mars 2025](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf).
Les 265 zones et leurs rattachements proviennent du
[référentiel TLC](https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv).
Une [copie du CSV](../exo3_sql_olap/references/taxi_zone_lookup.csv) est versionnée ;
son empreinte SHA-256 est inscrite dans `insertion.sql`. L'initialisation de la base
ne dépend donc pas d'un téléchargement au démarrage.

| Donnée source | Transformation dans l'entrepôt |
|---|---|
| `RatecodeID IS NULL` | Membre technique `tarif_id = 0`, libellé « Non renseigné » |
| `RatecodeID = 99` | Code TLC 99 conservé distinctement |
| `payment_type = 0` | Code officiel « Flex Fare trip », conservé |
| Zone absente, non entière ou hors de 1–265 | Membre technique `zone_id = 0` ; valeur originale conservée dans le lac |
| Zones 264 et 265 | Codes officiels conservés avec leurs libellés |
| Passagers ou transmission absents | `NULL` conservé ; aucune imputation |
| Montants | `NUMERIC(18,2)`, arrondi au centime, signe conservé |
| Distance et durée | `NUMERIC(18,6)` ; durée calculée à la microseconde avant conversion en secondes |
| Suppléments et `request_source` absents du schéma | Colonnes SQL à `NULL` |
| Horaires | `TIMESTAMP WITHOUT TIME ZONE`, représentation locale du fichier TLC |
| Anomalies signalées | Tableau SQL `indicateurs_qualite TEXT[]` conservé |

Le SparkSession du job utilise `UTC` comme fuseau technique de lecture des
timestamps ; les colonnes destinées au JDBC sont explicitement de type
`timestamp_ntz`. Aucune conversion métier des horaires TLC vers UTC n'est ajoutée.

Le mois du fichier est enregistré séparément des dates de départ et d'arrivée.
Une course publiée en septembre peut commencer hors septembre ou se terminer en
octobre : elle reste dans le lot de septembre, avec ses dates réelles et les
indicateurs de qualité correspondants. Le calendrier est alimenté à partir des
dates réellement rencontrées, y compris les changements de mois et d'année.

La branche PostgreSQL conserve les anomalies non bloquantes documentées dans la
branche 1. Le tableau de bord pourra choisir ses filtres à partir des indicateurs.
Les types et contraintes SQL constituent une protection supplémentaire ; un
dépassement de capacité ou une clé inconnue fait échouer le chargement.

## Déroulement du job

```text
Parquet brut mensuel dans RustFS
    → validation commune et ajout des indicateurs de qualité
    → cache Spark MEMORY_AND_DISK
        ├── branche 1 : Parquet historique dans RustFS + bilan Markdown
        └── branche 2 : transformations Spark → staging JDBC → flocon PostgreSQL
```

L'option `--postgres` active les deux branches dans `NettoyerTaxisJaunes`. Sans
cette option, la commande existante de branche 1 reste disponible.

1. Le programme valide le schéma et toutes les règles bloquantes existantes.
2. La branche 1 publie et relit son Parquet historique.
3. La branche 2 crée un UUID de lot et un identifiant par ligne, puis matérialise
   les transformations dans un cache Spark. Le nombre de courses doit être conservé.
4. Spark écrit par lots JDBC dans `taxi.staging_course`, avec un maximum de
   connexions configuré. Les tables doivent déjà exister ; Spark ne crée pas le modèle.
5. Une transaction PostgreSQL prend un verrou applicatif, élimine les seules
   répétitions d'identifiants dues aux retries JDBC, vérifie les effectifs, alimente
   les dimensions du calendrier, remplace les faits du mois et actualise la traçabilité.
6. Le nombre de faits est vérifié avant le `COMMIT`. Le staging du lot est nettoyé.

Une relance remplace seulement le **mois source** traité. Les autres mois restent
présents. Une erreur avant le commit conserve les anciens faits, leur calendrier
et leur traçabilité. Deux publications sont sérialisées par le verrou transactionnel.
Les deux sorties RustFS et PostgreSQL ont des publications indépendantes : si
PostgreSQL échoue après la branche 1, le Parquet validé existe et le job peut être relancé.

Après un arrêt brutal, d'éventuels lots de staging orphelins ne sont pas visibles
dans les faits. Leur suppression doit cibler des lots identifiés comme arrêtés.

## Lancement local

Prérequis : Java 17, SBT correspondant au `project/build.properties` et Docker
Compose. Le job utilise Spark en mode local via `Main.creerSpark` ; RustFS et
PostgreSQL fonctionnent dans Docker.

Depuis la racine du dépôt, préparer la configuration si `.env` n'existe pas encore :

```bash
cp .env.example .env
set -a
. ./.env
set +a
docker compose up -d --wait rustfs postgres
```

Compose charge `.env` automatiquement. Les commandes `set -a` et `source` ci-dessus
exportent aussi ces variables pour SBT et sa JVM enfant. Le fichier `.env` est ignoré
par Git. `POSTGRES_JDBC_URL` permet de définir une URL complète si nécessaire.

Au **premier démarrage** d'un volume PostgreSQL vide, Docker exécute dans l'ordre
`creation.sql` et `insertion.sql`. Pour appliquer ces scripts sur un volume déjà
initialisé, depuis la racine :

```bash
docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" < exo3_sql_olap/creation.sql
docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" < exo3_sql_olap/insertion.sql
```

Les scripts sont réexécutables pour ce modèle. `CREATE TABLE IF NOT EXISTS` ne
constitue pas un outil de migration d'un ancien schéma différent.

Le fichier `nyc_raw/yellow_tripdata_2026-09.parquet` doit être présent dans le
compartiment `taxi-datalake`, comme pour la branche 1. Si nécessaire, le collecter
avec le code de l'exercice 1 réutilisé par le module de l'exercice 2, après création
du compartiment dans la console RustFS. Ce lancement utilise les options Java
configurées dans `exo2_data_ingestion/collecte.sbt`, comme lors de la validation réelle :

```bash
cd exo2_data_ingestion
sbt "runMain Main local 2026-09"
sbt "runMain NettoyerTaxisJaunes 2026-09 --postgres"
sbt "runMain VerifierTaxisPostgres 2026-09"
```

Si le fichier brut est déjà présent, lancer les commandes de nettoyage et de
vérification depuis `exo2_data_ingestion`. Le journal doit contenir `[RUSTFS_OK]`,
`[POSTGRES_OK]` puis `[CONTROLE_POSTGRES_OK]`.
Chaque mois supplémentaire est traité par une nouvelle exécution avec son mois.

Pour reproduire la configuration mémoire utilisée lors de l'exécution complète :

```bash
sbt 'set Compile / run / javaOptions ++= Seq("-Xmx3g", "-XX:ActiveProcessorCount=4")' \
  "runMain NettoyerTaxisJaunes 2026-09 --postgres" \
  "runMain VerifierTaxisPostgres 2026-09"
```

Le vérificateur relit tous les faits du mois. Il compare l'effectif, la somme des
empreintes XXH64 des 26 colonnes dans un même ordre et avec les mêmes types,
ainsi que les sommes du compteur, du total, des distances et des durées. Les
identifiants techniques sont exclus ; aucune course identique n'est supprimée.
Le rapport est écrit dans `docs/controle_postgres_AAAA-MM.md`. Les empreintes
constituent un contrôle agrégé non cryptographique.

Des contrôles SQL en lecture seule complètent ce rapprochement :

```bash
docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  -v mois_source=2026-09-01 < exo3_sql_olap/controle_chargement.sql
```

Pour exécuter les exemples d'analyse depuis la racine :

```bash
docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" < exo3_sql_olap/requetes.sql
```

## Tests reproductibles

Depuis `exo2_data_ingestion`, les tests de transformation ne demandent aucun service :

```bash
sbt "testOnly EntrepotPostgresSpec"
```

Le test d'intégration exige une base dédiée dont le nom se termine par `_test`.
Il initialise les scripts SQL deux fois et remplace les mois de fixture septembre
et octobre 2026 dans **cette base de test**. Il n'est pas exécuté si
`TAXI_TEST_JDBC_URL` n'est pas défini.

Pour créer la base dédiée, depuis la racine avec les variables `.env` exportées :

```bash
docker compose exec -T postgres createdb -U "$POSTGRES_USER" taxi_dw_test
export TAXI_TEST_JDBC_URL="jdbc:postgresql://localhost:${POSTGRES_PORT}/taxi_dw_test"
export TAXI_TEST_USER="$POSTGRES_USER"
export TAXI_TEST_PASSWORD="$POSTGRES_PASSWORD"
cd exo2_data_ingestion
sbt test
```

Les données de test sont synthétiques et passent réellement par un fichier
Parquet, Spark et une base PostgreSQL. Les assertions portent sur les valeurs
transformées, les référentiels, les horaires, la conservation des courses identiques,
l'historique de plusieurs mois, la relance, les retries JDBC et le rollback après
une violation de clé étrangère.

### Validation réalisée le 10 novembre 2026

- Compilation des sources Scala réussie.
- **7 tests réussis, 0 échec, 0 test ignoré** : 6 tests de transformation et
  1 scénario d'intégration avec une véritable base PostgreSQL.
- Environnement : Java 17, Scala 2.13.18, SBT 1.13.1, Spark 4.2.0,
  PostgreSQL 16.15, pilote JDBC 42.7.14. Le fuseau JVM des tests est Europe/Paris,
  différent du fuseau technique de la session Spark.
- `creation.sql` et `insertion.sql` exécutés puis réexécutés sans doublonner
  les référentiels : 265 zones TLC et le membre technique 0.
- `requetes.sql` exécuté : rapprochement conforme pour les deux mois de fixture,
  avec 3 et 1 courses respectivement.
- `docker compose config --quiet` et `git diff --check` réussis.

Une instance PostgreSQL temporaire sur `127.0.0.1:55432` a servi aux tests
synthétiques initiaux. La stack Docker a ensuite été démarrée par l'utilisateur,
puis les deux branches ont été exécutées sur les **3 876 044 courses réelles de
septembre 2026**. Le [contrôle sur les 26 colonnes métier](controle_postgres_2026-09.md)
concorde avec le Parquet nettoyé. Les journaux et résultats SQL se trouvent dans
[`preuves_2026-09`](preuves_2026-09/).

Une seconde exécution complète a conservé l'effectif, les sommes de mesures et
l'empreinte des colonnes métier, avec un nouvel identifiant de lot et un staging
vide. Le [bilan réel de septembre](bilan_postgres_2026-09.md) récapitule ces preuves,
les contrôles SQL et les durées mesurées.

Sources techniques : [Spark 4.2 — JDBC](https://spark.apache.org/docs/4.2.0/sql-data-sources-jdbc.html),
[PostgreSQL 16 — verrous applicatifs](https://www.postgresql.org/docs/16/explicit-locking.html#ADVISORY-LOCKS).
