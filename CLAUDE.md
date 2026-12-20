# CLAUDE.md: rules of the Big Data project (CY Tech)

This file holds the rules decided by the human members of the group. Claude must follow them in every session.

## Start of each session (Claude)

In this order, before working:

1. **Check the remotes:** run `git remote -v` (see "ABSOLUTE RULE" below). If a remote points to `Noobzik`, insist until it is removed.
2. **Read the subject:** `Projet-BD.pdf` at the root of the repo, in full. Its appendix (the folder structure) is out of date: the structure of the repo is the reference. Also read the root `README.md` and the template `.github/pull_request_template.md`.
3. **Take stock of the project**, with read-only commands only:
   - `git status` and `git branch -a`: current branch, modified files, existing branches. If the remote branches seem missing or old, suggest that the user runs `git fetch origin`.
   - `git log --oneline --graph --all -n 30`: last commits on every branch, who did what, and what is merged into `main`.
   - Each `exo*/` folder and its `README.md`, especially its "Status" section.
   - `docs/report/`: the report.
4. **Sum up in a few lines** for the user: current branch, state of each exercise, what blocks, time left before the deadline. Then ask what they want to work on.

## The project

Big Data pipeline on the New York yellow taxi data (https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page). The root `README.md` has the architecture diagram, the services and a quick start on one month; each exercise README has the details. The report is `docs/report/report.tex` (compiled to `report.pdf`).

| Exercise | Folder | Content |
|---|---|---|
| Data collection | `exo1_data_retrieval/` | Scala/Spark: TLC parquet files to `data/raw`, then to the RustFS Data Lake (bucket `nyc-raw`) |
| Cleaning and ingestion | `exo2_data_ingestion/` | Scala/Spark, one job per month: cleaning (`Cleaner`), branch 1 to `nyc-clean` (for the ML), branch 2 to PostgreSQL |
| Data Warehouse | `exo3_sql_olap/` | `creation.sql` and `insertion.sql`: constellation on a snowflake (`fact_trip`, `agg_trip_daily`, dimensions, `dim_location` → `dim_borough`, `etl_load`) |
| Data visualization | `exo4_dashboard/` | Streamlit dashboard on the warehouse, 6 tabs |
| Price prediction | `exo5_ml_prediction_service/` | LightGBM predicting the price before the tip when getting in the cab, scripts + Streamlit web page with a map |
| Orchestration (optional) | — | not done |

In the report, exercises are called by their names, never by their numbers.

Dependencies: cleaning needs the warehouse tables, the dashboard needs the warehouse filled by the cleaning, the price model needs `nyc-clean` (branch 1 of the cleaning).

### Architecture

```
TLC website ──► data collection ──► RustFS nyc-raw ──► cleaning job (one per month)
                                                          ├─ branch 1 ──► RustFS nyc-clean ──► price model (exo5)
                                                          └─ branch 2 ──► PostgreSQL nyc_taxi_dw ──► dashboard (exo4)
```

- `docker compose up -d` at the root starts RustFS (S3 on `localhost:9000`, console on `localhost:9001`, `rustfsadmin` / `rustfsadmin`), a Spark master and two workers, and PostgreSQL 17 (`localhost:5432`, database `nyc_taxi_dw`, `postgres` / `postgres`). The Spark jobs run in local mode on the machine that starts them.
- The warehouse tables are created at the first start of PostgreSQL (empty volume). Never `docker compose down -v`: it also deletes the Data Lake.
- The buckets `nyc-raw` and `nyc-clean` are created by hand in the RustFS console.
- Loaded so far: the 12 months of 2024 and January 2025.

### How to

**Download and process a month** (here March 2024). On Windows, run `sbt` from PowerShell or cmd, not Git Bash.

```
cd exo1_data_retrieval
sbt "run ingest 2024 3"      # TLC website -> nyc-raw (or: download, then upload)
cd ../exo2_data_ingestion
sbt "run ingest 2024 3"      # cleaning -> nyc-clean + PostgreSQL (about 5 min)
sbt "run profile 2024 3"     # optional: quality profile of the raw month, read only
```

Running a month again replaces it everywhere, without duplicates. The load is tracked in `etl_load`.

**Change the warehouse schema:** edit `exo3_sql_olap/creation.sql`, then run both scripts by hand (see the warehouse README). They drop every table, ride data included: every month must be loaded again. `TlcDictionary.scala` must stay identical to the codes of `insertion.sql`.

**Run the dashboard:** `cd exo4_dashboard`, `uv sync`, `uv run streamlit run app.py` (http://localhost:8501).

**Train and compare price models**, from `exo5_ml_prediction_service/` after `uv sync`:

```
uv run python scripts/train.py --model lightgbm --months 2024-01 --sample-frac 0.05 --run-name quickstart   # quick try
uv run python scripts/train.py --model route_linear                    # baseline on the 12 months of 2024
uv run python scripts/compare.py                                       # table of every run (results/*.json)
uv run python scripts/experiments.py --list                            # experiments of the report; --only <name>
uv run python scripts/predict.py --model models/lightgbm_final.joblib --pickup-zone 132 --dropoff-zone 236 --pickup-datetime "2024-04-10 08:30" --rate-code 2
uv run streamlit run app.py --server.port 8502                         # web page (needs models/lightgbm_final.joblib, or -- --model <file>)
```

- Months are read from `nyc-clean` and cached in `data/processed/exo5/`.
- Split: random 70% / 15% / 15% inside each month of 2024; settings are chosen on the validation part, `--evaluate-test` only for final settings.
- Model A is `lightgbm_final` (zones, time, rate code, vendor; distance estimated per pair of zones), test RMSE 5.99. Model B is `lightgbm_actual_distance` (real distance), 3.81. The command of each run is in "Commands of the LightGBM runs" of the exercise README.
- A new model: a class in `src/taxi_fare/models/`, registered in `REGISTRY` (see "Adding a model").
- `results/*.json` are committed; `models/*.joblib` are not.

**Compile the report:** from `docs/report/`, `tectonic report.tex` (or Overleaf). Figure names use hyphens, not underscores.

**Tests:** `sbt test` in the Scala folders; `uv run pytest` and `uv run flake8 app.py src tests` (add `scripts` for exo5) in the Python folders. None needs RustFS or PostgreSQL.

Template versions: Spark 4.2.0, Scala 2.13.17, Java 17 or 21 (Java 8 and 11 do not work with Spark 4), Python 3.12. Do not change them without a group decision.

## The repo

- The group's fork is https://github.com/efe-tatar/projet_big_data_cytech_26. **Efe forked the repo: if there is a problem with the repo, contact Efe.**
- The professor's repo (`Noobzik/projet_big_data_cytech_26`) must **never** be touched.

## ABSOLUTE RULE: never touch the professor's repo

- No push, pull, fetch, PR or remote to `Noobzik/projet_big_data_cytech_26`, except for the final submission.
- The only allowed contact is **the final submission PR**, opened by Efe on the GitHub website (fork `main` to `Noobzik/main`).
- **Check at the start of each session (Claude):** run `git remote -v`. If a remote points to `Noobzik` (for example `upstream`), Claude insists that the user runs `git remote remove <remote_name>` **before anything else**. Only `origin` (Efe's fork) must exist.
- When opening a PR from the fork, GitHub suggests the professor's repo as the target by default. **Always check that the "base repository" is `efe-tatar/projet_big_data_cytech_26`**, except for the final submission PR.

## Claude and git

- **Claude does not run git commands that change anything** (commit, push, pull, fetch, merge, rebase, checkout, branch -d, reset, stash, remote add/remove, etc.). Claude explains the command and the programmer runs it.
- If asked to run such a command itself, Claude first reminds that **this rule was set by a human member of the group** and asks whether the person is sure. If they confirm, Claude can do it. Claude never pushes unless explicitly asked.
- **Read-only** commands are allowed without asking: `git status`, `git log`, `git diff`, `git show`, `git branch` (list), `git remote -v`, `git blame`.
- **No mention of Claude or AI** in commits, PRs or code: no `Co-Authored-By: Claude` line, no "Generated with Claude Code", no comment citing Claude. This also holds when a member has confirmed that Claude can run a git command.

## Branches

- **One branch per exercise or topic** (`exo1-data-retrieval`, ..., `exo5-ml-prediction`, `report`), with sub-branches when several people work on the same exercise.
- **Small changes directly on `main`** (`.gitignore`, `docker-compose.yml`, root `README.md`, a fix in the report): allowed if the change is small and **announced to the group**.
- **To bring an exercise into `main`,** open a PR **in the fork** (base: `efe-tatar/.../main`) and tell the group. Ideally another member reviews it before the merge.

## Commits

- Messages **in English**, short and descriptive, prefixed by the exercise. For example: `exo1: upload of the parquet to RustFS`.
- Small, frequent commits.
- **Claude warns the user if a commit message is useless** ("fix", "wip", "aaaa", "modif", "test") and suggests a better one.

## Never committed

- Data: `data/`, `*.parquet`, downloaded `*.csv`.
- Generated files: `target/`, `project/target/`, `.venv/`, `__pycache__/`, `.bsp/`, `models/`.
- IDE files: `.idea/`, `.vscode/`.
- Real secrets (personal passwords, tokens). The template's `rustfsadmin` and the `postgres` logins are accepted.
- Private drafts in `docs/` (anything outside `docs/report/`).

## Code conventions

Points marked (required) are imposed by the subject or the README.

- **Python:** uv only, one uv project per exercise folder (required). PEP 8, checked with `flake8` (required). NumpyDoc docstrings, which pyment can generate (required). `pytest` unit tests on the input data, at training and at inference (required).
- **ML:** training and inference as **Python scripts, not notebooks** (required).
- **Exploratory notebooks:** **Marimo, not Jupyter** (required).
- **Scala:** keep the template versions and organise the code in packages.
- **SQL:** `creation.sql` and `insertion.sql` in `exo3_sql_olap/` (required names).
- **Language:** everything in English: code, comments, READMEs, commits, PRs and the report.
- Before asking for a merge, the code compiles and runs, and the exercise README explains how to run it.

## Use of AI

- The subject has no rule about AI. Each member must still **understand and be able to explain** any code they push, including code written by Claude.
- Claude suggests and the group decides. Claude does not take structuring decisions alone: versions, database schema, architecture, choice of model.

## Calendar

- **Mon. 21/12/2026 at 6:00: official deadline.** Each hour of delay started costs -5 points. Commits pushed to `main` after the PR is opened are added to it automatically: no push after the deadline.
- **Submission:** the PR on GitHub (fork `main` to `Noobzik/main`, with the PR template filled in), plus the report and the zipped code on Teams.
