# Exo 4 · Data visualisation

> Si utilisation de python, projet sous UV obligatoire. *(template rule: Python = uv project)*

A **Streamlit dashboard connected to the PostgreSQL Data Warehouse** (`nyc_dwh`, the snowflake
schema of exo 3 filled by exo 2), and a **Marimo EDA notebook** that explains the choices behind it.

```
PostgreSQL nyc_dwh ──(4 GROUP BY queries, in parallel)──▶ dashboard/ (pandas) ──▶ Streamlit + Plotly
  fact_trip + dim_*                                            app.py
```

## Run

PostgreSQL must be running and loaded: `docker compose up -d` from the repo root, then at least one
month through exo 1 and exo 2.

```bash
cd exo4_dashboard
uv sync                                           # .venv from pyproject.toml + uv.lock
uv run streamlit run app.py                       # dashboard -> http://localhost:8501
uv run marimo edit notebooks/EX4_EDA_Notebook_Marimo.py   # EDA notebook (Marimo, not Jupyter)
uv run pytest                                     # unit tests
uv run flake8 .                                   # PEP 8
```

The connection uses the same variables as exo 2 (`POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`,
`POSTGRES_USER`, `POSTGRES_PASSWORD`). The defaults match `docker-compose.yml`; copy `.env.example` to
`.env` only to change them.

Dashboard screenshots for the report go in `../docs/figures/`.

## What the dashboard shows

One filter bar at the top (pickup dates, pickup borough, payment type, vendor) applies to every
chart. By default it shows the latest month loaded.

| Section | Content |
|---------|---------|
| **KPIs** | Trips, amount paid, paid per trip, distance, duration, card tip rate, each compared with the previous period of the same length |
| **Demand** | Daily trend (trips / amount paid / paid per trip), weekday × hour heatmap, average speed and card tip rate by hour |
| **Geography** | Airport share and fares, pickups by borough, borough → borough flows, top 15 pickup and dropoff zones, most frequent routes |
| **Revenue & payments** | Payment type mix, what a fare is made of (fare, tips, surcharges, tolls…), average fare by rate code, vendor market share |
| **Trip profile** | Distance, duration and passenger-count distributions, key figures |
| **Data & definitions** | The table behind every chart (CSV download), the definition of every measure, the lineage |

## Code

| File | Role |
|------|------|
| `app.py` | Streamlit page: top bar, filters, KPIs, tabs, caching |
| `dashboard/warehouse.py` | Connection, filters → SQL (bound parameters), the four aggregation queries |
| `dashboard/transform.py` | Pure pandas: turns the aggregations into the table behind each chart |
| `dashboard/charts.py` | Plotly figures (shared dark style) |
| `dashboard/components.py` | HTML blocks: top bar, KPI cards, card titles, key figures, definitions |
| `dashboard/theme.py`, `dashboard/style.css` | Colours (one place for the page and the charts) and page CSS |
| `.streamlit/config.toml` | Streamlit theme (dark), no toolbar, page padding |
| `notebooks/EX4_EDA_Notebook_Marimo.py` | Marimo EDA: volumes, completeness, anomalies, distributions, correlations |
| `tests/` | Unit tests of the filters, transforms and figures |

## Choices

- **Aggregate in PostgreSQL, not in Python.** `fact_trip` holds about 3.5 million trips per month.
  Four `GROUP BY` queries, one table scan each, return a few thousand rows at most (day × hour,
  zone × zone, payment × rate code × vendor, three histograms through `GROUPING SETS`). Everything
  else is derived from them in pandas. On 6 million trips the four queries take about 2 seconds
  together; results are cached for 10 minutes per filter selection.
- **Always live.** The app reads the warehouse directly (no extract or materialised view to
  refresh). *Reload from the warehouse* clears the cache after exo 2 loads a new month.
- **Filters are bound parameters** (`= ANY(:ids)`), never formatted into the SQL, and a filter left
  empty is not added to the query at all.
- **Honest averages** (see the notebook, section 2):
  - distance, duration and speed averages only use realistic trips (up to 100 mi, 1 min to
    4 h, up to 80 mph): the TLC data holds a few impossible trips (one of 328,522 miles in
    January–February 2026) that would dominate the averages. Nothing is deleted: every trip
    stays in the warehouse and in every count and amount;
  - the tip rate only uses credit-card trips, because cash tips are not recorded;
  - Flex Fare trips have no passenger count and are shown as *Not recorded*, not as 0.
- **Design:** dark theme (near-black surfaces, purple for the interface, turquoise for the data),
  one filter bar above everything, cards of a row stretched to the same height, no Streamlit
  toolbar, and the default 10rem of empty space at the bottom of the page removed.
- **Readable charts:** one colour per single-series chart (turquoise, checked for contrast and
  colour-blind safety on the dark background), a one-hue dark-to-bright scale for heatmaps, no
  dual axis, ranked bars instead of pies, and every value available as a table in the Data tab.

## Possible extensions

- A map of the taxi zones (needs the TLC zone shapefile).
- An index on `fact_trip (pickup_datetime)` in exo 3 would speed up short date ranges once many
  months are loaded (and exo 2's monthly `DELETE`).
