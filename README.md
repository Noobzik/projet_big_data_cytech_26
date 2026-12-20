<div align="center">

# 🚕 New York yellow taxis

### From a Data Lake to a price prediction service

*Big Data project, CY Tech, December 2026*

![Spark](https://img.shields.io/badge/Spark-4.2.0-E25A1C?logo=apachespark&logoColor=white)
![Scala](https://img.shields.io/badge/Scala-2.13-DC322F?logo=scala&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-dashboard-FF4B4B?logo=streamlit&logoColor=white)
![LightGBM](https://img.shields.io/badge/LightGBM-price_model-2E7D32)
![Docker](https://img.shields.io/badge/Docker-compose-2496ED?logo=docker&logoColor=white)

[![Report](https://img.shields.io/badge/📄_Read_the_report-PDF-0e3d7e?style=for-the-badge)](docs/report/report.pdf)
[![Quick start](https://img.shields.io/badge/▶_Quick_start-one_month-1f1f1f?style=for-the-badge)](#quick-start)

<br/>

| 🧹 Rows kept by the cleaning | ⚡ Aggregate vs ride table | 🎯 Price model, test RMSE | 📅 Months loaded |
|:---:|:---:|:---:|:---:|
| **99.993%** | **68× faster** | **5.99** (goal < 10) | **2024 + Jan 2025** |

<br/>

<img src="docs/report/figures/dashboard-overview.png" alt="Overview tab of the dashboard" width="85%"/>

</div>

<br/>

The monthly trip records of the New York yellow taxis (TLC) are **collected** into a Data Lake, **cleaned** once by a Spark job with two branches, **loaded** into a PostgreSQL Data Warehouse shown by a **dashboard**, and used to train a model that **predicts the price** of a ride when getting in the cab.

| Step | | Folder |
|---|---|---|
| 1. Data collection | TLC files → `nyc-raw` | [`exo1_data_retrieval`](exo1_data_retrieval/README.md) |
| 2. Cleaning and ingestion | `nyc-raw` → `nyc-clean` + PostgreSQL | [`exo2_data_ingestion`](exo2_data_ingestion/README.md) |
| 3. Data Warehouse | constellation on a snowflake | [`exo3_sql_olap`](exo3_sql_olap/README.md) |
| 4. Data visualization | Streamlit, 6 tabs | [`exo4_dashboard`](exo4_dashboard/README.md) |
| 5. Price prediction | LightGBM + web page with a map | [`exo5_ml_prediction_service`](exo5_ml_prediction_service/README.md) |

## 👥 Members

| Efe Tatar | Marius Brosset | Thibaut Laheurte | Nathan Signoud | Capucine Lardière |
|:---:|:---:|:---:|:---:|:---:|
| Groupe A | Groupe A | Groupe B | Groupe B | Groupe B |

## 🏗️ Architecture

```mermaid
flowchart LR
    TLC["TLC website<br/>yellow_tripdata_YYYY-MM.parquet<br/>(1 file per month)"]

    subgraph EX1["Data collection (Scala / Spark)"]
        direction TB
        DL["download<br/>website → data/raw"]
        UP["upload<br/>data/raw → RustFS"]
        ING1["ingest<br/>website → RustFS<br/>(without the disk)"]
        DL --> UP
    end

    subgraph LAKE["Data Lake: RustFS (S3, localhost:9000)"]
        direction TB
        RAW[("nyc-raw<br/>yellow/year=YYYY/month=MM/")]
        CLEAN[("nyc-clean<br/>yellow/year=YYYY/month=MM/")]
    end

    subgraph EX2["Cleaning: one Spark job per month (Scala / Spark)"]
        direction TB
        READ["reading the raw month"]
        CLEANER["Cleaner<br/>rejects invalid rows<br/>fixes missing codes<br/>(kept in memory)"]
        B1["Branch 1<br/>clean parquet"]
        B2["Branch 2<br/>warehouse keys in memory<br/>→ JDBC"]
        READ --> CLEANER
        CLEANER --> B1
        CLEANER --> B2
    end

    subgraph DW["Data Warehouse: PostgreSQL (nyc_taxi_dw)"]
        direction TB
        SQL["creation.sql + insertion.sql<br/>(run at the first start of the container)"]
        DIMS["dimensions<br/>dim_date, dim_vendor, dim_rate_code,<br/>dim_payment_type, dim_location → dim_borough"]
        FACT[("fact_trip<br/>1 row = 1 ride")]
        AGG[("agg_trip_daily<br/>aggregate per day")]
        LOAD[("etl_load<br/>tracking of the loads")]
        SQL --> DIMS
        DIMS -. foreign keys .- FACT
        DIMS -. foreign keys .- AGG
        FACT -- "refresh_agg_month()" --> AGG
    end

    subgraph EX4["Data visualization (Python, Streamlit)"]
        DASH["Dashboard<br/>6 tabs, localhost:8501"]
    end

    subgraph EX5["Price prediction (Python, LightGBM)"]
        direction TB
        TRAIN["train.py<br/>zones + time → price before the tip"]
        ART["models/*.joblib<br/>results/*.json"]
        PRED["predict.py and web page app.py"]
        TRAIN --> ART --> PRED
    end

    TLC --> DL
    TLC --> ING1
    UP --> RAW
    ING1 --> RAW
    RAW --> READ
    B1 --> CLEAN
    B2 -- "etl_load → delete_month() →<br/>insert → refresh_agg_month()" --> FACT
    B2 --> LOAD
    AGG --> DASH
    DIMS --> DASH
    FACT -. one month: hours and routes .-> DASH
    LOAD --> DASH
    CLEAN --> TRAIN
```

- **Data Lake, then Data Warehouse:** the raw files are kept as they are in RustFS. Only validated data goes into the warehouse.
- **One cleaning for two uses:** the cleaning job cleans once, keeps the result in memory and writes both branches. The model and the dashboard see the same valid rides.
- **Reloading without duplicates:** running a month again replaces it in `nyc-clean` and in PostgreSQL. `etl_load` keeps the history of every load.

## 🧰 Requirements

- Docker (Docker Desktop on Windows)
- Java 17 or 21 (Spark 4 does not run on Java 8 or 11) and [sbt](https://www.scala-sbt.org/)
- [uv](https://docs.astral.sh/uv/) (`winget install astral-sh.uv` on Windows)
- About 1 GB of disk per month loaded into PostgreSQL

On Windows, run `sbt` from PowerShell or cmd: Git Bash passes the quotes badly to `sbt.bat`.

## 🐳 Services

`docker compose up -d` at the root starts:

| Service | Address | Login |
|---|---|---|
| RustFS (S3 API) | `localhost:9000` | `rustfsadmin` / `rustfsadmin` |
| RustFS console | http://localhost:9001 | `rustfsadmin` / `rustfsadmin` |
| Spark master, 2 workers | http://localhost:8080, 8081, 8082 | |
| PostgreSQL 17 | `localhost:5432`, database `nyc_taxi_dw` | `postgres` / `postgres` |

The warehouse tables are created at the first start of PostgreSQL (empty volume). Do not use `docker compose down -v`: it also deletes the Data Lake.

<a id="quick-start"></a>

## ▶️ Quick start on one month

The whole pipeline on January 2024, in about 20 minutes. Each README gives the details and how to load more months.

1. **Services:** `docker compose up -d`, then create the buckets `nyc-raw` and `nyc-clean` in the RustFS console (http://localhost:9001).
2. **Data collection**, from `exo1_data_retrieval/`:
   ```
   sbt "run ingest 2024 1"
   ```
3. **Cleaning and loading** into `nyc-clean` and PostgreSQL, from `exo2_data_ingestion/` (about 5 minutes):
   ```
   sbt "run ingest 2024 1"
   ```
4. **Dashboard**, from `exo4_dashboard/`, on http://localhost:8501:
   ```
   uv sync
   uv run streamlit run app.py
   ```
5. **Price prediction**, from `exo5_ml_prediction_service/`: a small model trained on 5% of January, then the web page on http://localhost:8502:
   ```
   uv sync
   uv run python scripts/train.py --model lightgbm --months 2024-01 --sample-frac 0.05 --run-name quickstart
   uv run python scripts/predict.py --model models/quickstart.joblib --pickup-zone 132 --dropoff-zone 236 --pickup-datetime "2024-01-10 08:30" --rate-code 2
   uv run streamlit run app.py --server.port 8502 -- --model models/quickstart.joblib
   ```
   The model of the report (`lightgbm_final`) is trained on the 12 months of 2024: see "Commands of the LightGBM runs" in its README.

## ✅ Tests

| Folder | Command |
|---|---|
| `exo1_data_retrieval/`, `exo2_data_ingestion/` | `sbt test` |
| `exo4_dashboard/` | `uv run pytest` and `uv run flake8 app.py src tests` |
| `exo5_ml_prediction_service/` | `uv run pytest` and `uv run flake8 app.py src scripts tests` |

None of these tests needs RustFS or PostgreSQL. The SQL scripts were tested on a temporary PostgreSQL database (see the warehouse README).

## 📊 Key results

- **Cleaning:** 99.993% of the rows of March 2024 are kept; only invalid rows are rejected (dropoff before pickup, impossible distances, wrong month).
- **Warehouse:** the daily aggregate table has 63 times fewer rows than the ride table and answers 68 times faster.
- **Loaded:** the 12 months of 2024 and January 2025.
- **Price prediction** (test RMSE, goal under 10): model A, which only knows the zones, the time and the rate code, gets **5.99**; model B, given the real distance, gets **3.81**. The best average-based baseline gets 7.38.

## ⚠️ Limits

- The optional orchestration exercise (Airflow) was not done: each month is run by hand.
- The buckets `nyc-raw` and `nyc-clean` must be created by hand in the RustFS console.
- Rides leaving the city (zone 265, 0.9% of rides) are poorly priced: the zone cannot tell how far they go.
- The price model knows the 2024 rates only: the congestion fee of 2025 is not included.
