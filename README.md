# Projet Big Data — CY Tech 2026 · NYC Yellow Taxi

*Data Engineering pour l'Intelligence Artificielle* (R. Sheikh). Brief: [`references/Projet-BD.pdf`](references/Projet-BD.pdf) · Template: [Noobzik/projet_big_data_cytech_26](https://github.com/Noobzik/projet_big_data_cytech_26)
🇬🇧 Code and docs in English · 🇫🇷 [Résumé en français](#-résumé-en-français)

## Modalités de rendu / Submission

1. Pull Request vers la branche `main` (fill in [`.github/pull_request_template.md`](.github/pull_request_template.md))
2. Report + zipped source code uploaded to **Teams**

**Date limite : lundi 21 décembre 2026 à 6h00m00s** — −5 points per started hour late.

## Template rules

- Python (exo4, exo5) **must be a uv project** → each has its own `pyproject.toml` + `uv.lock`.
- Exploratory notebooks with **Marimo, not Jupyter**.
- exo5: training and inference as **Python scripts**, NumpyDoc (`pyment`), PEP 8 (`flake8`), unit tests on input data.

## Structure

```
├── .github/pull_request_template.md
├── docker-compose.yml            RustFS (+ Spark cluster, Postgres, pgAdmin)
├── spark-defaults.conf           S3A settings for the Spark cluster
├── exo1_data_retrieval/          Ex1 · Scala/Spark · NYC TLC → data/raw → RustFS
├── exo2_data_ingestion/          Ex2 · Scala/Spark · branch 1 → RustFS, branch 2 → Postgres
├── exo3_sql_olap/                Ex3 · creation.sql, insertion.sql (snowflake schema)
├── exo4_dashboard/               Ex4 · uv project · dashboard + Marimo EDA
├── exo5_ml_prediction_service/   Ex5 · uv project · train / predict / tests
├── exo6_orchestration/           Ex6 (optional) · Airflow or Argo
├── data/{raw,interim,processed,external}   local data (git-ignored)
├── notebooks/                    Marimo notebooks: 1.0-<initials>-<description>.py
├── references/                   brief, TLC data dictionary, taxi zone lookup
├── reports/figures/              dashboard screenshots
└── docs/                         final report
```

## Exercises

```
NYC TLC ──(exo1)──> RustFS  s3a://nyc-raw/nyc_raw/
                        │
                 one Spark job (exo2)
             ┌──────────┴──────────┐
   branch 1: validated parquet   branch 2: in-memory transforms
   → s3a://nyc-clean (ML)        → PostgreSQL DWH (snowflake, exo3)
             │                          │
   exo5: fare prediction        exo4: dashboard
```

| Exo | Goal | Tech |
|-----|------|------|
| 1 | Download a monthly parquet → `data/raw` → upload to RustFS `nyc_raw/` → then download straight into RustFS | Scala + Spark |
| 2 | **Branch 1**: validate against the TLC data dictionary → clean parquet in RustFS. **Branch 2**: transform → load Postgres. *Do exo3 first.* | Scala + Spark + JDBC |
| 3 | OLAP model (star / snowflake / constellation, justify in the report): `creation.sql` + `insertion.sql` | SQL (PostgreSQL) |
| 4 | Dashboard connected to the DWH (Power BI / Tableau / Streamlit) | uv · Marimo · Streamlit |
| 5 | Predict the amount paid, RMSE < 10 | uv · scikit-learn |
| 6 *(opt.)* | Orchestrate the integration jobs; bonus DataHub lineage | Airflow / Argo |

## Code minimal Spark ↔ RustFS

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

S3 bucket names can't contain `_`, so the brief's `nyc_raw` "folder" is the prefix `s3a://nyc-raw/nyc_raw/`.

## Setup

### 1. Install

| Tool | Version | Windows (`winget install …`) | macOS (`brew install …`) |
|------|---------|------------------------------|--------------------------|
| Git | any | `Git.Git` | `git` |
| Docker Desktop | recent | `Docker.DockerDesktop` (+ `wsl --install` as admin, reboot) | `--cask docker` |
| **JDK 17** | **17** | `EclipseAdoptium.Temurin.17.JDK` | `--cask temurin@17` |
| sbt | 1.10+ | `sbt.sbt` | `sbt` |
| uv | any | `astral-sh.uv` | `uv` |
| IntelliJ IDEA + Scala plugin | any | `JetBrains.IntelliJIDEA.Community` | `--cask intellij-idea-ce` |

Spark 4.x needs Java 17+, and the brief allows only 8/11/17, so **use 17** (not 21+). uv installs Python 3.12 by itself.

> **Windows only:** Spark needs `winutils.exe` + `hadoop.dll` (Hadoop 3.4, e.g. from `kontext-tech/winutils`) in `C:\hadoop\bin`, with `HADOOP_HOME=C:\hadoop` and `%HADOOP_HOME%\bin` in `PATH`.

### 2. Start the infrastructure

```bash
git clone https://github.com/damonwatts11/big-data.git && cd big-data
cp .env.example .env
docker compose up -d                       # RustFS + Postgres, creates buckets nyc-raw / nyc-clean
docker compose --profile cluster up -d     # + Spark master/workers from the template (optional)
```

| Service | URL | Credentials |
|---------|-----|-------------|
| RustFS console | http://localhost:9001/rustfs/console/ | `rustfsadmin` / `rustfsadmin` |
| RustFS S3 API | http://localhost:9000 | same |
| PostgreSQL | `localhost:5432`, db `nyc_dwh` | `postgres` / `postgres` |
| Spark master UI *(cluster)* | http://localhost:8080 | — |
| pgAdmin *(tools)* | http://localhost:5050 | `admin@example.com` / `admin` |

`creation.sql` / `insertion.sql` only run on Postgres' first start. To re-run them: `docker compose down -v && docker compose up -d` (⚠️ also wipes RustFS).

### 3. Scala (exo1, exo2)

```bash
cd exo1_data_retrieval        # or exo2_data_ingestion
sbt run
sbt test
```

`build.sbt` already sets `fork := true`, the Java 17 `--add-exports/--add-opens` flags and the `provided` classpath. **In IntelliJ**: Run Configuration → *Modify options* → *Add VM options* `--add-exports java.base/sun.nio.ch=ALL-UNNAMED` and tick *Add dependencies with "provided" scope to classpath*; SDK = JDK 17.

### 4. Python (exo4, exo5)

```bash
cd exo5_ml_prediction_service   # or exo4_dashboard
uv sync                         # creates .venv from pyproject.toml + uv.lock
uv run pytest                   # see each folder's README for commands
```

## Team conventions

- Code, identifiers and commits in **English**; the report may be in French.
- One branch per exercise, merged to `main` via pull request.
- Never commit data (`*.parquet`) or `.env`.

---

## 🇫🇷 Résumé en français

Déployer une mini-architecture Big Data sur les données des taxis jaunes de New York :

1. **exo1** : télécharger un parquet → `data/raw` → RustFS (`nyc_raw/`), puis téléchargement direct dans RustFS (Scala/Spark).
2. **exo2** : un seul job Spark : **branche 1** = validation selon le dictionnaire TLC → parquet propre dans RustFS ; **branche 2** = transformations → Data Warehouse PostgreSQL. *Faire l'exo3 avant.*
3. **exo3** : modèle OLAP en flocon : `creation.sql` + `insertion.sql`.
4. **exo4** : tableau de bord connecté à la base ; EDA sous **Marimo** (pas Jupyter).
5. **exo5** : prédire le montant payé (RMSE < 10), **scripts Python** sous **uv**, NumpyDoc, flake8, tests unitaires.
6. **exo6 (option)** : orchestration Airflow / Argo, bonus DataHub.

**Rendu** : Pull Request vers `main` + rapport et code zippé sur Teams, **lundi 21 décembre 2026 à 6h00**, −5 points par heure de retard entamée.
