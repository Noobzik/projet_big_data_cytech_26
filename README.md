# Big Data - NYC Yellow Taxi pipeline

CY Tech - *Data Engineering pour l'Intelligence Artificielle* (R. Sheikh). Full brief: [`references/Projet-BD.pdf`](references/Projet-BD.pdf).
🇫🇷 Version française plus bas → [Résumé en français](#-résumé-en-français)

## Project summary

Build a mini "CAC 40-style" Big Data architecture on the [NYC TLC yellow taxi trip data](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) (monthly parquet files):

```
NYC TLC website ──(Ex1)──> RustFS data lake (S3)  bucket nyc-raw / nyc_raw/
                                 │
                         Single Spark job (Ex2)
                    ┌────────────┴─────────────┐
           Branch 1: validated parquet   Branch 2: transformations
           -> RustFS nyc-clean (ML)      -> PostgreSQL DWH (snowflake schema, Ex3)
                    │                          │
          Ex5: ML model (Python)       Ex4: Dashboard (Power BI / Tableau / Streamlit)
```

| # | Exercise | Where | Tech |
|---|----------|-------|------|
| 1 | Download a monthly parquet → `data/raw` → upload to RustFS (`nyc_raw/`) → then download straight into RustFS | `spark_data_integration/` | Scala + Spark |
| 2 | **Branch 1**: validate data against the TLC data dictionary → clean parquet in RustFS. **Branch 2**: transform in memory → load into Postgres | `spark_data_integration_exercice2/` | Scala + Spark + JDBC |
| 3 | OLAP model (star / **snowflake** / constellation, justify the choice). `creation.sql` (tables + constraints) and `insertion.sql` (reference data). **Do this before Ex2 branch 2.** | `spark_data_integration_exercice3/` | SQL (PostgreSQL) |
| 4 | Dashboard connected to the DWH; optional EDA notebooks / Streamlit | `dataviz_exercice4/`, `notebooks/` | Power BI / Tableau / Streamlit |
| 5 | Predict the amount paid. **Python scripts, not notebooks.** Target RMSE < 10. NumpyDoc docstrings (`pyment`), PEP 8 (`flake8`), unit tests on input data (train + inference). Optional Streamlit front-end | `machine-learning_exercice5/` | scikit-learn |
| 6 *(optional)* | Orchestrate the integration jobs (Airflow or Argo Workflows); bonus: DataHub lineage | `orchestration_exercice6/` | - |

**Deliverables**: GitHub link + a short written report (in `docs/` and by email) describing everything done for the 5 exercises, with dashboard screenshots.
⚠️ Deadline at **06:00**, **−5 points per started hour** late.

## Repository layout

```
├── docker-compose.yml                  RustFS + PostgreSQL (+ optional pgAdmin)
├── .env.example                        credentials / endpoints (copy to .env)
├── pyproject.toml                      Python deps (Ex4, Ex5)
├── data/{raw,interim,processed,external}   local data (git-ignored)
├── notebooks/                          EDA, named 1.0-<initials>-<description>.ipynb
├── references/                         brief, TLC data dictionary...
├── reports/figures/                    dashboard screenshots, plots
├── docs/                               final report
├── spark_data_integration/             Ex1 (sbt project)
├── spark_data_integration_exercice2/   Ex2 (sbt project)
├── spark_data_integration_exercice3/   Ex3 creation.sql, insertion.sql
├── dataviz_exercice4/
├── machine-learning_exercice5/         src/ (train.py, predict.py), tests/, models/
└── orchestration_exercice6/
```

## Setup

### 1. Software to install

| Tool | Version | Why | Install (Windows: `winget`, macOS: `brew`) |
|------|---------|-----|------|
| Git | any | | `winget install Git.Git` / `brew install git` |
| Docker Desktop | recent | runs RustFS + Postgres | `winget install Docker.DockerDesktop` / `brew install --cask docker` |
| **JDK 17** (LTS) | **17** | Spark 4.x needs Java 17+. The brief says 8/11/17 work for Spark < 4, the course uses Spark 4.2 → **17 is the only version that fits both**. Don't use 21+. | `winget install EclipseAdoptium.Temurin.17.JDK` / `brew install --cask temurin@17` |
| sbt | 1.10+ | builds/runs the Scala projects | `winget install sbt.sbt` / `brew install sbt` |
| IntelliJ IDEA + Scala plugin | any | recommended Scala IDE | Community edition is fine |
| Python | **3.12** (3.11 OK) | Ex4, Ex5 | python.org or `winget install Python.Python.3.12` |
| uv *(optional)* | any | faster venv/installs | `winget install astral-sh.uv` / `brew install uv` |
| Power BI Desktop (Windows) or Tableau | | Ex4 dashboard | Microsoft Store / tableau.com (student licence) |

Check: `java -version` (must say 17), `sbt --version`, `docker --version`, `python --version`.

> **Windows only - Hadoop native binaries.** Spark on Windows needs `winutils.exe` + `hadoop.dll` for the Hadoop 3.4 line (e.g. from the `cdarlint/winutils` or `kontext-tech/winutils` GitHub repos). Put them in `C:\hadoop\bin`, then set `HADOOP_HOME=C:\hadoop` and add `%HADOOP_HOME%\bin` to `PATH`. Without this, writing files locally fails.

### 2. Clone and configure

```bash
git clone https://github.com/damonwatts11/big-data.git
cd big-data
cp .env.example .env          # Windows PowerShell: Copy-Item .env.example .env
```

### 3. Start the infrastructure

```bash
docker compose up -d                      # RustFS + Postgres, creates buckets nyc-raw / nyc-clean
docker compose --profile tools up -d      # + pgAdmin (optional)
```

| Service | URL | Credentials |
|---------|-----|-------------|
| RustFS console | http://localhost:9001 | `rustfsadmin` / `rustfsadmin` |
| RustFS S3 API | http://localhost:9000 | same |
| PostgreSQL | `localhost:5432`, db `nyc_dwh` | `postgres` / `postgres` |
| pgAdmin | http://localhost:5050 | `admin@example.com` / `admin` |

S3 bucket names can't contain `_`, so the brief's `nyc_raw` "folder" is the prefix `s3a://nyc-raw/nyc_raw/`.

**Reset the database** (e.g. after editing `creation.sql`/`insertion.sql`, which only run on the first start): `docker compose down -v && docker compose up -d` (⚠️ also wipes RustFS data).

### 4. Python environment

```bash
# with uv
uv venv --python 3.12 .venv
uv pip install -e ".[dev]"

# or with plain pip
python -m venv .venv
# activate: Windows  .venv\Scripts\activate   |  macOS/Linux  source .venv/bin/activate
pip install -e ".[dev]"
```

Quality checks for Ex5: `pytest`, `flake8 machine-learning_exercice5`, `pyment -o numpydoc -w <file.py>`.

### 5. Run the Spark jobs

```bash
cd spark_data_integration          # or spark_data_integration_exercice2
sbt run                            # first run downloads Spark (~few hundred MB)
sbt test
```

`build.sbt` already sets `fork := true`, the Java 17 `--add-exports/--add-opens` flags and puts `provided` deps on the run classpath. **In IntelliJ** (as the brief explains), in the Run Configuration:
1. *Modify options → Add VM options* → `--add-exports java.base/sun.nio.ch=ALL-UNNAMED`
2. *Modify options →* tick **Add dependencies with "provided" scope to classpath**
3. *Project Structure → SDK* → JDK **17**.

Spark reads the RustFS / Postgres settings from environment variables (`S3_ENDPOINT`, `S3_ACCESS_KEY`, `POSTGRES_HOST`, ...); the defaults already match `docker-compose.yml`.

### Team conventions

- Code, identifiers and commit messages in **English**; the final report may be in French (the class language).
- One branch per exercise/feature, merge to `main` via pull request.
- Never commit data files (`*.parquet`) or `.env`.

---

## 🇫🇷 Résumé en français

**Objectif** : déployer une mini-architecture Big Data sur les données des taxis jaunes de New York (fichiers parquet mensuels).

1. **Ex1 - Collecte** : télécharger un parquet → `data/raw` → l'uploader dans RustFS (`nyc_raw/`), puis le télécharger directement dans RustFS (Scala/Spark).
2. **Ex2 - Nettoyage et ingestion multi-branche** (un seul job Spark) : **branche 1** = validation selon le dictionnaire de données TLC → parquet propre dans RustFS (pour le ML) ; **branche 2** = transformations en mémoire → Data Warehouse PostgreSQL. *Faire l'Ex3 avant la branche 2.*
3. **Ex3 - Data Warehouse** : modèle OLAP (étoile / flocon / constellation, choix à justifier) en SQL : `creation.sql` (tables + contraintes) et `insertion.sql` (données de référence).
4. **Ex4 - Dataviz** : tableau de bord (Power BI / Tableau / Streamlit) connecté à la base ; EDA éventuelle dans `notebooks/`.
5. **Ex5 - ML** : prédire le montant payé à partir du parquet RustFS, **en scripts Python (pas de notebook)**, RMSE < 10, docstrings NumpyDoc (`pyment`), PEP 8 (`flake8`), tests unitaires sur les données d'entrée (entraînement et inférence). Front Streamlit en option.
6. **Ex6 (option)** : orchestration (Airflow ou Argo Workflows), bonus DataHub.

**Rendu** : lien GitHub + mini-rapport (dans `docs/` et par mail) avec captures du dashboard. Rendu à **6h00**, **−5 points par heure de retard entamée**.

**Installation** : voir la section *Setup* ci-dessus (JDK 17, sbt, Docker Desktop, Python 3.12, puis `docker compose up -d`, `pip install -e ".[dev]"`, `sbt run`). Sous Windows, installer `winutils.exe` / `hadoop.dll` et définir `HADOOP_HOME`.
