# Projet Big Data — NYC Yellow Taxi (CY Tech ING3)

Projet *Data Engineering pour l'intelligence artificielle* : mise en place d'une
architecture Big Data complète sur les courses des taxis jaunes de New York
([données TLC](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page)),
validée sur le fichier réel de **septembre 2026 (3 876 044 courses)**.

```mermaid
flowchart LR
    NYC[Site NYC TLC<br/>parquet mensuel] -->|Exo 1 · Scala| RAW[(RustFS · Data Lake<br/>taxi-datalake/nyc_raw)]
    RAW -->|Exo 2 · Spark| JOB{Validation<br/>+ indicateurs qualité}
    JOB -->|Branche 1| CLEAN[(RustFS<br/>taxi-datalake/nyc_clean)]
    JOB -->|Branche 2| DWH[(PostgreSQL · Data Warehouse<br/>modèle en flocon · Exo 3)]
    DWH -->|Exo 4 · Marimo| VIZ[Notebook d'analyse<br/>+ visualisations]
    CLEAN -.->|Exo 5 · à venir| ML[Modèle de prédiction du prix]
```

## Sommaire

- [Équipe et avancement](#équipe-et-avancement)
- [Arborescence](#arborescence)
- [Prérequis](#prérequis)
- [Démarrer l'infrastructure](#démarrer-linfrastructure)
- [Exercice 1 — Collecte vers le Data Lake](#exercice-1--collecte-vers-le-data-lake-rustfs)
- [Exercice 2 — Nettoyage et ingestion multi-branche](#exercice-2--nettoyage-et-ingestion-multi-branche)
- [Exercice 3 — Data Warehouse en flocon](#exercice-3--data-warehouse-en-flocon)
- [Exercice 4 — Visualisation](#exercice-4--visualisation-notebook-marimo)
- [Exercice 5 — Machine learning](#exercice-5--machine-learning)
- [Exercice 6 — Orchestration (Airflow)](#exercice-6--orchestration-airflow)
- [Documentation](#documentation)
- [Modalités de rendu](#modalités-de-rendu)

## Équipe et avancement

| Exercice | Contenu | Réalisé par | Statut |
|---|---|---|---|
| 1 | Collecte du parquet NYC vers RustFS (local, upload, streaming direct) | Samuel Zerrouk (manuel), Charles Delpech (Scala) | ✅ |
| 2 — branche 1 | Validation selon le dictionnaire TLC, parquet nettoyé dans RustFS | Samuel Zerrouk | ✅ |
| 2 — branche 2 | Transformations Spark et ingestion transactionnelle dans PostgreSQL | Wendpêgré KABORE | ✅ |
| 3 | Modèle en flocon, référentiels, requêtes OLAP | Wendpêgré KABORE | ✅ |
| 4 | Notebook Marimo d'analyse connecté au Data Warehouse | Charles Delpech | ✅ |
| 5 | Prédiction du prix payé et démonstration Streamlit | Wendpêgré KABORE | ✅ |
| 6 (option) | Orchestration Airflow : intégration, planification et supervision | Charles Delpech, Samuel Zerrouk | ✅ |

Suivi détaillé : [`docs/SUIVI.md`](docs/SUIVI.md).

## Arborescence

```
├── docker-compose.yml          <- RustFS, PostgreSQL (+ cluster Spark optionnel)
├── .env.example                <- configuration locale (PostgreSQL, JDBC)
├── spark-defaults.conf         <- configuration S3A pour le cluster Spark Docker
├── exo1_data_retrieval/        <- Exo 1 : collecte NYC -> RustFS (Scala / Spark)
├── exo2_data_ingestion/        <- Exo 2 : nettoyage + ingestion RustFS / PostgreSQL (Scala / Spark)
├── exo3_sql_olap/              <- Exo 3 : creation.sql, insertion.sql, requêtes OLAP et contrôles
├── exo4_dashboard/             <- Exo 4 : projet UV + notebook Marimo
├── exo5_ml_prediction_service/ <- Exo 5 : prédiction du prix sous UV + Streamlit
├── exo6_orchestration/         <- Exo 6 : Airflow sous UV, DAG et lancement standalone
├── Rapport/                    <- captures (images/) et tableaux (Tableaux/) pour le rapport
└── docs/                       <- suivi, guides, passations, bilans et preuves d'exécution
```

## Prérequis

| Outil | Version utilisée |
|---|---|
| Java | 17 (Spark 4.x n'est pas compatible Java 21 en exécution locale depuis sbt) |
| sbt / Scala / Spark | 1.13.1 / 2.13.18 / 4.2.0 |
| Docker Desktop | avec Docker Compose |
| UV | gestionnaire de projet Python (exercices 4, 5 et 6) |
| Python | ≥ 3.13 (installé automatiquement par UV) |

## Démarrer l'infrastructure

Depuis la racine du dépôt :

```bash
cp .env.example .env              # une seule fois
set -a; . ./.env; set +a          # exporte aussi les variables pour sbt
docker compose up -d --wait rustfs postgres
```

| Service | Accès | Identifiants |
|---|---|---|
| RustFS — console web | http://localhost:9001 | `rustfsadmin` / `rustfsadmin` |
| RustFS — API S3 | http://localhost:9000 | idem |
| PostgreSQL | `localhost:5432`, base `taxi_dw` | `taxi` / `taxi_local` |

- Au premier démarrage, créer le bucket **`taxi-datalake`** dans la console RustFS.
- Au premier démarrage d'un volume PostgreSQL vide, `creation.sql` puis `insertion.sql`
  sont appliqués automatiquement.
- Les données restent dans les volumes Docker (`rustfs-data`, `postgres-data`) entre deux
  sessions. Arrêter avec `docker compose stop` ; **ne pas** utiliser `down -v`, qui supprime les volumes.
- Les jobs Spark tournent en mode `local[*]` ; les services `spark-master` et `spark-worker-*`
  du Compose sont optionnels.

## Exercice 1 — Collecte vers le Data Lake (RustFS)

Programme Scala/Spark qui récupère le parquet mensuel des taxis jaunes et le dépose dans
`s3a://taxi-datalake/nyc_raw/`.

| Mode | Question du sujet | Chemin des données |
|---|---|---|
| `local` | Q1 + Q2 | site NYC → `data/raw/nyc_raw/` → RustFS (fichier copié à l'identique) |
| `direct` | Q3 | site NYC → RustFS en streaming, sans fichier intermédiaire |

```bash
cd exo1_data_retrieval
sbt test                       # 5 tests unitaires (format du mois, URL, chemins)
sbt "run local 2026-09"        # Q1 + Q2
sbt "run direct 2026-08"       # Q3
```

Le mois est validé (format `AAAA-MM`) et le programme relit le fichier depuis RustFS
pour afficher son nombre de courses. Points techniques : clés `spark.hadoop.fs.s3a.*`
pour l'API `FileSystem` de Hadoop, driver Spark forcé sur `127.0.0.1`.

## Exercice 2 — Nettoyage et ingestion multi-branche

Un seul job Spark (`NettoyerTaxisJaunes`) valide le parquet brut puis se sépare en deux branches :

```text
Parquet brut (RustFS nyc_raw)
    → contrôles bloquants + indicateurs de qualité par course
        ├── branche 1 : parquet nettoyé dans RustFS (nyc_clean) — pour le ML
        └── branche 2 : transformations → staging JDBC → flocon PostgreSQL
```

- **Contrôles bloquants** (fournisseur, paiement, horaires, distance, montants…) : le job
  échoue si une seule course ne les respecte pas.
- **Indicateurs de qualité** (tarif absent, distance nulle, montant négatif…) : les courses
  sont **conservées** et l'anomalie est inscrite dans la colonne `indicateurs_qualite`.
- **Chargement PostgreSQL transactionnel** : une relance remplace uniquement le mois traité,
  sans doublon ; une erreur restaure le chargement précédent.

```bash
cd exo2_data_ingestion
sbt "runMain Main local 2026-09"     # si le fichier brut n'est pas encore dans RustFS (code de l'exo 1)
sbt 'set Compile / run / javaOptions ++= Seq("-Xmx3g", "-XX:ActiveProcessorCount=4")' \
  "runMain NettoyerTaxisJaunes 2026-09 --postgres" \
  "runMain VerifierTaxisPostgres 2026-09"
```

Les journaux doivent contenir `[RUSTFS_OK]`, `[POSTGRES_OK]` et `[CONTROLE_POSTGRES_OK]`.
Sans l'option `--postgres`, seule la branche 1 s'exécute.

**Résultats sur septembre 2026** : 3 876 044 courses dans RustFS et PostgreSQL, 26 colonnes
métier et 14 indicateurs concordants, relance complète sans doublon.
→ [Bilan RustFS](docs/bilan_rustfs_2026-09.md) · [Bilan PostgreSQL](docs/bilan_postgres_2026-09.md) ·
[Contrôle](docs/controle_postgres_2026-09.md) · [Preuves](docs/preuves_2026-09/)

Tests : `sbt "testOnly EntrepotPostgresSpec"` (sans service) ; le test d'intégration demande
une base dédiée `*_test` (voir le [guide](docs/EXERCICES_2_3.md#tests-reproductibles)).

## Exercice 3 — Data Warehouse en flocon

Modèle **en flocon** dans le schéma PostgreSQL `taxi` : une table de faits `fait_course`
(grain : une course) et des dimensions normalisées.

```mermaid
flowchart LR
    F[fait_course] --> V[dim_fournisseur]
    F --> T[dim_tarif]
    F --> P[dim_paiement]
    F --> S[dim_transmission]
    F -->|départ / arrivée| Z[dim_zone]
    Z --> A[dim_arrondissement]
    Z --> C[dim_service]
    F -->|départ / arrivée| J[dim_jour]
    J --> M[dim_mois]
    M --> Y[dim_annee]
    F --> L[chargement_mensuel]
```

Le flocon matérialise les hiérarchies d'analyse **zone → arrondissement / service** et
**jour → mois → année**, au prix de jointures supplémentaires sur des dimensions petites et indexées.

| Script | Rôle |
|---|---|
| [`creation.sql`](exo3_sql_olap/creation.sql) | schéma, tables, clés, contraintes, index, staging |
| [`insertion.sql`](exo3_sql_olap/insertion.sql) | référentiels TLC (codes, 265 zones, arrondissements) |
| [`requetes.sql`](exo3_sql_olap/requetes.sql) | exemples d'analyses OLAP |
| [`controle_chargement.sql`](exo3_sql_olap/controle_chargement.sql) | contrôles de cohérence d'un chargement |

```bash
docker compose exec -T postgres psql -U taxi -d taxi_dw < exo3_sql_olap/requetes.sql
```

Justification du modèle et règles de transformation : [`docs/EXERCICES_2_3.md`](docs/EXERCICES_2_3.md).

## Exercice 4 — Visualisation (notebook Marimo)

Analyse exploratoire dans un notebook **Marimo** (projet **UV**) **connecté directement au
Data Warehouse PostgreSQL**. Sur le modèle du TP Spark-SQL, chaque analyse est une requête SQL
dont le résultat est affiché sous forme de tableau et de graphique Plotly. Les agrégations sont
calculées par PostgreSQL : seuls les résultats sont chargés dans Python.

| Section | Contenu |
|---|---|
| 1. Vue d'ensemble | courses, chiffre d'affaires, prix, durée et distance moyens |
| 2. Activité dans le temps | courses par jour, par heure, carte de chaleur jour × heure |
| 3. Géographie | arrondissements, top 10 des zones, flux entre arrondissements, aéroports |
| 4. Prix et paiement | distribution des prix, composition du prix, paiements et pourboires, prix selon la distance, tarifs |
| 5. Qualité des données | indicateurs de l'exercice 2, origine des valeurs absentes, valeurs extrêmes |

```bash
docker compose up -d --wait postgres   # depuis la racine, base remplie par l'exercice 2
cd exo4_dashboard
uv run marimo edit notebooks/1.0-cd-eda-taxis-jaunes.py
```

Export sans installation : `uv run marimo export html notebooks/1.0-cd-eda-taxis-jaunes.py -o ../Rapport/exo4_analyse_taxis.html`.
Captures des graphiques : [`Rapport/images/`](Rapport/images/) · tableaux de résultats : [`Rapport/Tableaux/`](Rapport/Tableaux/).

## Exercice 5 — Machine learning

Le script Python sous UV estime le prix payé avec la distance parcourue
connue. Entraîné sur le Parquet nettoyé de RustFS, il obtient une RMSE de
**8,61 $** et une MAE de **4,23 $** sur 788 443 courses. Le bonus Streamlit
permet d’essayer le modèle avec un formulaire de saisie.

[Mini-rapport, difficultés rencontrées et commandes](docs/EXERCICE_5.md).

<!-- debut-exo6-airflow -->
## Exercice 6 — Orchestration (Airflow)

Le DAG `integration_taxis_jaunes` orchestre les programmes Scala des exercices 1 et 2,
après vérification de RustFS et PostgreSQL. Il termine par un contrôle du chargement
et un bilan des comptages. Charles a réalisé le projet UV et l'intégration initiale ;
Samuel a ajouté la planification, les reprises, l'alerte, les métriques et leur documentation.

Depuis la racine du dépôt, avec Docker, Java 17, sbt et UV disponibles, le bucket
`taxi-datalake` créé et le schéma PostgreSQL initialisé :

```bash
docker compose up -d --wait rustfs postgres
cd exo6_orchestration
uv sync
bash lancer_airflow.sh
```

Ouvrir [Airflow](http://localhost:8085), avec l'utilisateur `admin` et le mot de passe
affiché au démarrage (également enregistré localement dans
`~/airflow-taxis/simple_auth_manager_passwords.json.generated`).
Garder le terminal Airflow ouvert et Docker actif pendant les traitements.
Pour reproduire la validation, déclencher une exécution unique avec `mois = 2026-09`.

```mermaid
flowchart TD
    M["Déterminer le mois"] --> P["Vérifier PostgreSQL"]
    M --> R["Vérifier RustFS"]
    P --> C["Collecter vers RustFS"]
    R --> C
    C --> N["Nettoyer et charger"]
    N --> V["Contrôler PostgreSQL"]
    V --> B["Bilan des comptages"]
```

| Fonction | Configuration |
|---|---|
| Planification | `@monthly` : le premier de chaque mois à minuit, heure de Paris |
| Mois traité | Date planifiée, obtenue via `data_interval_end`, moins deux mois ; en manuel, paramètre `mois` |
| Calendrier initial | `start_date = 03/12/2026` ; premier passage automatique prévu le **01/01/2027**, pour **2026-11**, avec le calendrier Airflow 3.4 par défaut |
| Concurrence et rattrapage | Une seule exécution active (`max_active_runs=1`), `catchup=False` |
| Reprises | Deux reprises après le premier essai, espacées de cinq minutes ; délai maximal de trente minutes par tentative |
| Alerte | `on_failure_callback=alerter_echec` ; message `[ECHEC_INTEGRATION]` après épuisement des reprises |
| Métriques | Mois et nombre de courses dans XCom ; tâche `bilan` vérifiant le mois et l'égalité des comptages |
| Durées | Vues Grid, Graph et Gantt d'Airflow |

Validation manuelle du 03/12/2026 : **7 tâches réussies en 5 min 8 s**,
**3 876 044 courses** chargées et contrôlées, **écart nul**.
Le test PostgreSQL arrêté a confirmé **trois essais**, l'échec final en
**10 min 10 s**, le blocage des tâches suivantes et l'alerte dans le journal du troisième essai.
PostgreSQL a ensuite été redémarré et déclaré sain par Docker.

La planification est configurée ; aucun déclenchement mensuel automatique n'a encore
été observé au 03/12/2026. La machine, Airflow et les services Docker doivent rester disponibles
pour assurer une exécution à l'heure prévue.

[Mini-rapport, commandes de reproduction et captures](docs/EXERCICE_6.md).
<!-- fin-exo6-airflow -->

## Documentation

| Document | Contenu |
|---|---|
| [`docs/EXERCICE_6.md`](docs/EXERCICE_6.md) | Airflow, calendrier, reprises, métriques, durées et preuves |
| [`docs/SUIVI.md`](docs/SUIVI.md) | avancement, répartition, branches |
| [`docs/EXERCICES_2_3.md`](docs/EXERCICES_2_3.md) | modèle, transformations, lancement, tests |
| [`docs/PASSATION_SAMUEL.md`](docs/PASSATION_SAMUEL.md) · [`docs/PASSATION_WENDPEGRE.md`](docs/PASSATION_WENDPEGRE.md) | passations |
| [`docs/bilan_rustfs_2026-09.md`](docs/bilan_rustfs_2026-09.md) · [`docs/bilan_postgres_2026-09.md`](docs/bilan_postgres_2026-09.md) | bilans d'exécution réelle |

Sources : [dictionnaire des taxis jaunes (TLC)](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf) ·
[référentiel des zones](https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv).

## Modalités de rendu

- Composants Python (exercices 4 et 5) : projet **UV** obligatoire.
- Notebook exploratoire : **Marimo**, et non Jupyter.

1. Pull Request vers la branche `main`.
2. Dépôt du rapport et du code source zippé dans Teams.

**Date limite de rendu : lundi 21 décembre 2026 à 6h00m00s** (−5 points par heure de retard entamée).

## Annexe — connexion RustFS fournie par le cours

```scala
import org.apache.spark.sql.{SparkSession, DataFrame}

object SparkApp extends App {
  val spark = SparkSession.builder()
    .appName("SparkApp")
    .master("local")
    .config("fs.s3a.access.key", "rustfsadmin")
    .config("fs.s3a.secret.key", "rustfsadmin")
    .config("fs.s3a.endpoint", "http://localhost:9000/") // A changer lors du déploiement
    .config("fs.s3a.path.style.access", "true")
    .config("fs.s3a.connection.ssl.enable", "false")
    .config("fs.s3a.attempts.maximum", "1")
    .config("fs.s3a.connection.establish.timeout", "6000")
    .config("fs.s3a.connection.timeout", "5000")
    .getOrCreate()
  spark.sparkContext.setLogLevel("WARN")
}
```
