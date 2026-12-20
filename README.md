# Projet Big Data : Data Engineering pour l'IA (CY Tech, ING3 IA)

Ce projet traite les courses des taxis jaunes de New York, que la
[NYC TLC](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) publie chaque mois en fichiers Parquet. Les
fichiers sont rangés dans un Data Lake, nettoyés avec Spark, puis chargés dans un Data Warehouse. Ils alimentent
ensuite un tableau de bord et un modèle qui prédit le prix d'une course.

Le rapport est dans [`docs/rapport.pdf`](docs/rapport.pdf).

## Architecture

```mermaid
flowchart LR
    TLC["Site de la NYC TLC<br/>Parquet mensuels"] -->|"Ex 1 · Scala"| RAW[("RustFS · Data Lake<br/>nyc-datalake/nyc_raw")]
    RAW -->|"Ex 2 · un job Spark"| VAL{"Validation<br/>16 règles"}
    VAL -->|"branche 1 · valides"| CLEAN[("RustFS<br/>nyc_clean")]
    VAL -->|"branche 1 · rejets"| REJ[("RustFS<br/>nyc_rejected")]
    VAL -->|"branche 2 · transformations"| DW[("PostgreSQL · Data Warehouse<br/>modèle en flocon de l'Ex 3")]
    DW -->|"Ex 4"| DASH["Tableau de bord<br/>Streamlit"]
    CLEAN -->|"Ex 5"| ML["Modèle de prix<br/>scikit-learn"]
    AF(["Airflow · Ex 6 (option)<br/>DAG mensuel"]) -.->|"lance l'Ex 1"| RAW
    AF -.->|"puis l'Ex 2"| VAL
```

Nous avons traité une année de données, de novembre 2025 à octobre 2026.

| Exercice | Dossier | Outils | Résultat |
|---|---|---|---|
| 1. Collecte | [`exo1_data_retrieval`](exo1_data_retrieval) | Scala, Spark | 12 fichiers mensuels dans le Data Lake |
| 2. Nettoyage et chargement | [`exo2_data_ingestion`](exo2_data_ingestion) | Scala, Spark | 45 176 992 courses valides sur 46 431 943 |
| 3. Data Warehouse | [`exo3_sql_olap`](exo3_sql_olap) | PostgreSQL, SQL | modèle en flocon |
| 4. Tableau de bord | [`exo4_dashboard`](exo4_dashboard) | Python, Streamlit | tableau de bord relié à PostgreSQL |
| 5. Prédiction du prix | [`exo5_ml_prediction_service`](exo5_ml_prediction_service) | Python, scikit-learn | erreur (RMSE) de 6,94 $ sur octobre 2026, pour un objectif sous 10 $ |
| 6. Orchestration (option) | [`exo6_orchestration`](exo6_orchestration) | Airflow, Docker | collecte et chargement lancés chaque mois |

Chaque dossier a son propre README.

`docker compose up -d` démarre les services suivants.

| Service | Rôle | Adresse |
|---|---|---|
| `rustfs` | Data Lake | `http://localhost:9000`, console `http://localhost:9001/rustfs/console/` (`rustfsadmin` / `rustfsadmin`) |
| `postgres` | Data Warehouse | `localhost:5432`, base `nyc_dw` (`nyc` / `nyc`) |
| `spark-master` et deux workers | cluster Spark du template | `http://localhost:8080` |
| `airflow` | orchestration, démarre seulement avec `--profile airflow` | `http://localhost:8090` |

## Installation

Il faut macOS, Linux, ou Windows avec WSL 2. Sous Ubuntu et sous WSL, installer d'abord quelques outils avec
`sudo apt update && sudo apt install -y curl zip unzip git`.

1. **Docker**. Docker Desktop sur Mac et sous Windows, Docker Engine avec `compose` sous Linux. Sous Linux, ajouter
   son utilisateur au groupe `docker`, puis se déconnecter et se reconnecter.
2. **SDKMAN et sbt** (sur Mac, installer d'abord `brew install bash`) :
   ```bash
   curl -s "https://get.sdkman.io" | bash      # puis ouvrir un nouveau terminal
   sdk install sbt 1.12.11
   ```
3. **Java 17**. Si SDKMAN propose d'en faire le Java par défaut, répondre `Y` :
   ```bash
   sdk install java "$(sdk list java | grep -o '17\.[0-9.+]*-tem' | head -n 1)"
   java -version                               # doit afficher 17
   ```
   Pour garder un autre Java par défaut, répondre `n`, puis taper `sdk use java <version>` dans chaque terminal.
4. **uv**, qui installe aussi Python :
   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   source "$HOME/.local/bin/env"               # ou ouvrir un nouveau terminal
   ```
5. **Le dépôt** :
   ```bash
   git clone https://github.com/ArnoGrl/projet_big_data_cytech_26.git
   cd projet_big_data_cytech_26
   ```
   Sous WSL, le cloner dans `~/` et non dans `/mnt/c`.

Il faut environ 9 Go de mémoire libre pendant le chargement, et 10 Go de disque pour l'essai sur deux mois. Sur Mac,
donner au moins 6 Go à Docker Desktop (9 Go avec Airflow). Sous Windows, WSL 2 n'utilise que la moitié de la mémoire
par défaut. Pour lui en donner plus, créer `%UserProfile%\.wslconfig` avec les lignes `[wsl2]` et `memory=10GB`, puis
lancer `wsl --shutdown`.

## Tester le projet

Ce parcours traite deux mois, depuis la racine du dépôt, sans autre manipulation.

```bash
# 0. Démarrer les services
docker compose up -d

# 1. Collecte de septembre et octobre 2026
(cd exo1_data_retrieval && sbt test "run 2026-09:2026-10")

# 2. Nettoyage, puis chargement dans le Data Lake et dans PostgreSQL
(cd exo2_data_ingestion && sbt test "run --all")

# 3. Bilan du chargement, mois par mois
docker compose exec postgres psql -U nyc -d nyc_dw -c \
  "SELECT source_month, rows_read, rows_valid, rows_rejected, rows_loaded FROM etl_load_log ORDER BY load_id"

# 4. Tests du tableau de bord
(cd exo4_dashboard && uv run pytest && uv run flake8)

# 5. Tests du modèle, entraînement sur septembre, puis prédiction sur octobre
(cd exo5_ml_prediction_service && uv run pytest && uv run flake8 \
  && uv run python train.py --metrics models/metrics_essai.json \
  && uv run python predict.py --month 2026-10 --limit 100000)

# 6. (option) Airflow, avec ses tests et un mois lancé à la main
docker compose --profile airflow up -d --build --wait
docker compose exec airflow pytest /opt/airflow/tests
docker compose exec airflow airflow dags trigger nyc_taxi_integration --conf '{"mois": "2026-10"}'
docker compose exec airflow airflow dags unpause nyc_taxi_integration
docker compose exec airflow airflow dags list-runs nyc_taxi_integration
```

Pour ouvrir les interfaces, dans un autre terminal :
- le tableau de bord, avec `cd exo4_dashboard && uv run streamlit run app.py`, sur http://localhost:8501 ;
- le formulaire de prédiction, avec `cd exo5_ml_prediction_service && uv run streamlit run front.py --server.port 8502`,
  sur http://localhost:8502.

Pour traiter toute l'année, lancer l'exercice 1 avec `sbt "run 2025-11:2026-10"`. Le chargement prend alors une
dizaine de minutes et la base occupe 7,2 Go.

`docker compose down -v` arrête tout et efface les données.

## Configuration

Les réglages (ports, identifiants, adresses du Data Lake et de la base) sont dans [`.env.example`](.env.example). Pour
les changer, copier ce fichier en `.env`, le modifier, puis le charger dans le terminal avec
`set -a; source .env; set +a`.

## Organisation du dépôt

```
.
├── docker-compose.yml          services (RustFS, PostgreSQL, Spark, Airflow)
├── .env.example                réglages par défaut
├── data/raw/                   téléchargements locaux de l'exercice 1
├── references/                 les 265 zones de taxi de New York
├── docs/                       rapport et captures d'écran
├── exo1_data_retrieval/        exercice 1, collecte
├── exo2_data_ingestion/        exercice 2, nettoyage et chargement
├── exo3_sql_olap/              exercice 3, création des tables
├── exo4_dashboard/             exercice 4, tableau de bord
├── exo5_ml_prediction_service/ exercice 5, modèle de prix
└── exo6_orchestration/         exercice 6 (option), Airflow
```
