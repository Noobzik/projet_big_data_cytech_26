# Taxis jaunes de New York : de la collecte à la prédiction du prix

Ce dépôt contient un pipeline de données complet sur les courses des taxis
jaunes de New York, publiées chaque mois par la TLC (environ 3,5 millions de
courses par mois). Les fichiers sont collectés dans un data lake (RustFS),
validés et nettoyés par un job Spark, puis chargés dans un entrepôt
PostgreSQL en flocon. Un dashboard Streamlit lit l'entrepôt, et un modèle de
machine learning donne le prix d'une course avant le départ, servi par une
API.

## 1. Architecture

```
Site TLC ─► Exo 1 (collecte) ─► RustFS  s3a://datalake/nyc_raw/
                                   │ Exo 2 : un seul job Spark, lecture unique
                                   ├─► validation ─► nyc_clean/   (courses valides)
                                   │             └─► quarantine/  (courses rejetées + motifs)
                                   └─► PostgreSQL nyc_dw (exo 3 : entrepôt en flocon)
                                                     │
                       Exo 4 : dashboard Streamlit ◄─┘
                       Exo 5 : modèle entraîné sur nyc_clean ─► MLflow ─► API /predict
```

Tous les services tournent dans Docker (`docker-compose.yml`) : RustFS,
PostgreSQL, un cluster Spark (1 master, 2 workers), MLflow et le dashboard.
Le détail de l'infrastructure est dans
[docs/rapport-p1-infra-ingestion.md](docs/rapport-p1-infra-ingestion.md).

## 2. Prérequis

- Docker, avec Docker Compose ;
- Java 17 et sbt (exos 1 et 2) ;
- uv (exos 4 et 5) ; l'exo 5 demande Python 3.11.1 ou plus récent, que uv
  installe au besoin ;
- make.

Sous Windows, passer par WSL2 (Ubuntu) et activer dans Docker Desktop
*Settings → Resources → WSL Integration*.

## 3. Démarrage rapide

Depuis la racine du dépôt :

```bash
cp .env.example .env                    # puis remplacer les mots de passe change_me_*
make up                                 # démarre toute la stack (construit les images au premier lancement)
make ingest FROM=2024-10 TO=2025-03     # exos 1 et 2 sur le cluster Spark, bornes incluses
make train                              # exo 5 : entraîne le modèle
make api                                # exo 5 : API sur http://localhost:8000
```

`make api` est à lancer dans un deuxième terminal (il reste au premier plan).

Le dashboard démarre avec `make up` : ouvrir http://localhost:8501. Pour le
reconstruire après une modification : `make dashboard`. `make` seul liste
toutes les commandes.

`make ingest` prend environ 1 min 30 par mois sur le cluster, téléchargement
compris, soit 10 à 15 minutes pour les 6 mois. `make train` entraîne sur
octobre 2024 → février 2025 et évalue sur mars 2025 : il a besoin de ces six
mois. D'autres mois peuvent être choisis en options (`make train ARGS="--help"`).

| Service | Adresse |
|---|---|
| Dashboard (exo 4) | http://localhost:8501 |
| API de prédiction (exo 5, `make api`) | http://localhost:8000/docs |
| MLflow | http://localhost:5001 (`MLFLOW_PORT` du `.env`) |
| Console RustFS | http://localhost:9001 (API S3 sur le port 9000) |
| Spark master | http://localhost:8080 (workers : 8081 et 8082) |
| PostgreSQL | `localhost:5432` (`POSTGRES_PORT` du `.env`), base `nyc_dw` |

Pour que `make train` et l'API utilisent le serveur MLflow plutôt qu'un
stockage local (`mlruns/`), décommenter la ligne `MLFLOW_TRACKING_URI` du
`.env`.

Les scripts SQL de l'exo 3 ne s'exécutent qu'au **premier** démarrage de
PostgreSQL. Pour repartir d'une base neuve : `docker compose down -v` puis
`make up` (efface les données de la base et du data lake).

## 4. Les exercices

### Exo 1 : collecte

`exo1_data_retrieval/` (Scala) télécharge les fichiers mensuels de la TLC et
les dépose dans `s3a://datalake/nyc_raw/`. Trois modes : `local` (vers
`data/raw/`), `upload` (de `data/raw/` vers RustFS) et `direct` (du site TLC
vers RustFS, sans passer par le disque). Le fichier est écrit en `.part`,
puis renommé une fois complet ; un mois en échec n'arrête pas les suivants.

```bash
cd exo1_data_retrieval && set -a && source ../.env && set +a
sbt "run direct 2025-01"
sbt "run direct --from 2024-10 --to 2025-03"
```

`make ingest` lance ce programme sur le cluster. Rapport :
[P1, section 3](docs/rapport-p1-infra-ingestion.md) et
[P2, section 8](docs/rapport-p2-contrat-validation.md).

### Exo 2 : validation et chargement

`exo2_data_ingestion/` (Scala, Spark) lit le fichier brut du mois une seule
fois. La validation suit un contrat de données YAML
(`src/main/resources/contract/yellow_tripdata.yaml`, 14 règles). Les courses
valides vont dans `nyc_clean/`, les autres dans `quarantine/` avec les règles
violées, puis les courses valides sont chargées dans `fact_trip`. Relancer un
mois le remplace, sans doublon.

```bash
make ingest MONTH=2025-01          # sur le cluster Spark
make ingest-local MONTH=2025-01    # même chose avec sbt run sur la machine
```

Rapport : [P2, contrat et validation](docs/rapport-p2-contrat-validation.md)
et [P1, section 4](docs/rapport-p1-infra-ingestion.md).

### Exo 3 : entrepôt en flocon

`exo3_sql_olap/` crée l'entrepôt `nyc_dw` : la table de faits `fact_trip`,
les dimensions (fournisseur, code tarifaire, paiement, date, heure, zone
reliée à l'arrondissement et à la catégorie de service) et le schéma `ops`
(journal des ingestions et rejets par règle). Les scripts sont exécutés
automatiquement par PostgreSQL à son premier démarrage. Pour vérifier le
schéma, puis lancer les benchmarks :

```bash
docker compose exec -T postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f /docker-entrypoint-initdb.d/verification.sql'
docker compose exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f /docker-entrypoint-initdb.d/outils/benchmarks.sql'
```

Rapport : [P3, exos 3 et 4](docs/rapport-p3-olap-dashboard.md).

### Exo 4 : dashboard

`exo4_dashboard/` (Streamlit) lit l'entrepôt avec un compte en lecture
seule : vue générale, effet du péage urbain, qualité des données, carte des
zones, et formulaire de devis qui appelle l'API de l'exo 5 (lancer
`make api` d'abord).

```bash
make dashboard    # http://localhost:8501
```

Rapport : [P3, exos 3 et 4](docs/rapport-p3-olap-dashboard.md).

### Exo 5 : prédiction du prix

`exo5_ml_prediction_service/` (Python, uv) entraîne un modèle qui estime le
prix d'une course hors pourboire, avant le départ (zones, date, distance…,
sans la durée). Les entraînements sont suivis dans MLflow, et le modèle est
servi par une API FastAPI. Le dossier contient aussi un rapport de dérive
(Evidently) et une étude de l'effet du péage urbain.

```bash
make train
make api    # à lancer dans un deuxième terminal (il reste au premier plan)
cd exo5_ml_prediction_service
uv run python predict.py --pickup "2025-03-14 18:30" --pu 161 --do 132 --distance 17.5
uv run python drift.py          # rapport de dérive dans reports/
uv run python toll_effect.py    # effet du péage sur le modèle
```

Rapport : [P4, ML et MLOps](docs/rapport-p4-ml-mlops.md). Le détail des
commandes est dans [exo5_ml_prediction_service/README.md](exo5_ml_prediction_service/README.md).

## 5. Tests et CI

```bash
make test    # sbt test (exos 1 et 2), puis flake8 et pytest (exos 4 et 5)
```

La CI GitHub Actions (`.github/workflows/ci.yml`) se lance sur chaque pull
request et à chaque push sur `main`. Elle compte 5 jobs :

- `sbt test` de l'exo 1 et de l'exo 2 (dont le job Spark complet sur des
  fichiers locaux) ;
- `uv sync --locked`, flake8 et pytest pour l'exo 4 et l'exo 5 ;
- les scripts de l'exo 3 sur une base PostgreSQL neuve, puis
  `verification.sql`.

Aucun secret n'est utilisé : la CI crée son `.env` à partir de
`.env.example`.

## 6. Arborescence

```
docker-compose.yml           services : RustFS, PostgreSQL, Spark, MLflow, dashboard
.env.example                 modèle du .env (le .env n'est jamais commité)
Makefile                     raccourcis : up, ingest, train, api, dashboard, test
spark-defaults.conf          configuration S3A du cluster Spark
spark_cluster/               image Spark avec le connecteur S3A
mlflow_server/               image du serveur MLflow
exo1_data_retrieval/         exo 1 : collecte des fichiers TLC (Scala)
exo2_data_ingestion/         exo 2 : contrat, validation, nyc_clean, quarantine, fact_trip (Scala, Spark)
exo3_sql_olap/               exo 3 : création et chargement de l'entrepôt, benchmarks (SQL)
exo4_dashboard/              exo 4 : dashboard Streamlit
exo5_ml_prediction_service/  exo 5 : modèle, API, dérive (Python)
notebooks/                   notebooks Marimo de l'exo 5
references/                  dictionnaire TLC et table des zones
reports/                     rapports générés (dérive, effet du péage) et captures du dashboard
docs/                        rapport du projet
data/                        données locales (non versionnées)
```

## 7. Rapport

| Partie | Contenu |
|---|---|
| [P1](docs/rapport-p1-infra-ingestion.md) | infrastructure, exo 1, branche 2 de l'exo 2 (entrepôt), MLflow, cluster, Makefile |
| [P2](docs/rapport-p2-contrat-validation.md) | contrat de données, validation (exo 2), robustesse de l'exo 1, CI |
| [P3](docs/rapport-p3-olap-dashboard.md) | entrepôt en flocon (exo 3) et dashboard (exo 4) |
| [P4](docs/rapport-p4-ml-mlops.md) | prédiction du prix (exo 5), MLflow, API, dérive |

## 8. Équipe

| Membre | Rôle |
|---|---|
| MASMOUDI Aziz (P1) | infrastructure, collecte (exo 1), chargement de l'entrepôt (exo 2), MLflow, cluster Spark, Makefile |
| JERBI Adem (P2) | contrat de données et validation (exo 2), robustesse de l'exo 1, CI |
| KAHLAOUI Rayane (P3) | entrepôt en flocon (exo 3), dashboard (exo 4) |
| HARIZI Jawad (P4) | machine learning et MLOps (exo 5) |

## Consignes du dépôt d'origine

Le code minimal pour faire fonctionner un code avec RustFS :
```scala
import org.apache.spark.sql.{SparkSession, DataFrame}

object SparkApp extends App {
  val spark = SparkSession.builder()
    .appName("SparkApp")
    .master("local")
    .config("fs.s3a.access.key", sys.env("S3_ACCESS_KEY"))
    .config("fs.s3a.secret.key", sys.env("S3_SECRET_KEY"))
    .config("fs.s3a.endpoint", sys.env("S3_ENDPOINT")) // http://localhost:9000 depuis l'hôte, http://rustfs:9000 depuis les conteneurs
    .config("fs.s3a.path.style.access", "true")
    .config("fs.s3a.connection.ssl.enabled", "false") // « enabled » : avec « enable », le paramètre est ignoré sans erreur
    .config("fs.s3a.attempts.maximum", "1")
    .config("fs.s3a.connection.establish.timeout", "6000")
    .config("fs.s3a.connection.timeout", "5000")
    .getOrCreate()
  spark.sparkContext.setLogLevel("WARN")

}
```

En cas de développement de composants en langage Python pour l'exercice 4 et ex exercice 5, l'utilisation de UV est obligatoire.

Si vous faites un notebook exploratoire de données, je vous demande de le faire via Marimo et non via Jupyter.

### Modalités de rendu

1. Pull Request vers la branch `main`
2. Dépot du rapport et du code source zippé dans Teams (ouverture prochaine des accès)

Date limite de rendu : Lundi 21 Décembre 2026 à 6h00m00s
