# Exercise 4: dashboard

Streamlit dashboard connected to the PostgreSQL Data Warehouse (tables of exercise 3, filled by exercise 2). It only reads the database.

## Requirements

- [uv](https://docs.astral.sh/uv/) (`winget install astral-sh.uv` on Windows)
- PostgreSQL running (`docker compose up -d` at the root of the repo) and at least one month loaded by exercise 2 (`sbt "run ingest 2024 1"` in `exo2_data_ingestion/`)
- Internet for the street background of the map only (the outlines of the zones are in `assets/`)

## Usage

From `exo4_dashboard/`:

```
uv sync                          # creates .venv and installs the dependencies of uv.lock
uv run streamlit run app.py      # opens the dashboard on http://localhost:8501
uv run pytest                    # unit tests (no database needed)
uv run flake8 app.py src tests   # PEP 8
```

If the price page of exercise 5 is already running on port 8501: `uv run streamlit run app.py --server.port 8502`.

The default connection is the one of `docker-compose.yml` (`localhost:5432`, database `nyc_taxi_dw`, `postgres` / `postgres`). It can be changed with the environment variables `DW_HOST`, `DW_PORT`, `DW_NAME`, `DW_USER` and `DW_PASSWORD`.

## Content

A row of filters at the top applies to every tab: period, pickup borough, payment type, vendor, and the month of the hourly views.

| Tab | What it shows | Table read |
|---|---|---|
| Overview | key figures (rides, net revenue, average price, distance, duration, share of cancellations), rides per day, revenue per month | `agg_trip_daily` |
| Map | map of the 263 zones coloured by number of rides, average price or average distance; busiest zones; comparison of the boroughs | `agg_trip_daily` |
| City rhythm | rides per day of the week; day x hour heatmap; average speed per hour | `agg_trip_daily`, `fact_trip` (1 month) |
| Payments & tips | share of each payment type, cancellation rows per type, card tip rate (per borough and per hour) | `agg_trip_daily`, `fact_trip` (1 month) |
| Airports & routes | pickups at JFK, LaGuardia and Newark; average price per rate code; most frequent origin → destination routes | `agg_trip_daily`, `fact_trip` (1 month) |
| Data loads | history of the monthly loads of exercise 2: rows loaded and rejected per month | `etl_load` |

Each chart has a collapsible table with the figures shown.

## Choices

**Read `agg_trip_daily` first.** This table of exercise 3 was made for the dashboard: 63 times fewer rows than `fact_trip` (measured in exercise 3). Over the year 2024, the aggregated views answer in less than 0.2 s.

**Hourly views and routes on one month of `fact_trip`.** The time of the ride and the dropoff zone are not in `agg_trip_daily`. Rather than changing the schema of exercise 3, these views read `fact_trip` for **one chosen month** ("Month" filter), which the BRIN index on the date makes fast: about 2 to 3 s per month, then 10 min of cache. Adding an `agg_trip_hourly` table to exercise 3 would make these views instant over the whole year; the group chose not to touch the schema.

**Averages are ratios of sums**, computed after filtering (`metrics.py`). For example, the tip rate is `SUM(tip) / SUM(fare)` and not the mean of each ride's `tip / fare`: on January 2024, the latter exceeds 50% at some hours because of rides with a near-zero price.

**Definitions taken from exercise 3.**
- A refunded ride appears twice in the data (the ride, then a row of negative amounts). The number of rides does not count the cancellation rows, but the revenue is **net** (both rows cancel out).
- The tip is only recorded for card payments (it is always 0 in cash): the tip views only cover card payments.
- Speed = total distance / total duration of the rides of the hour, without the cancellations nor the rides shorter than 1 minute or longer than 3 hours.

**Colours.** A single blue for one series, a ramp of blues (light to dark) for the values of the map and the heatmap. Categories are on an axis, never told apart by colour alone. No pie charts: shares are shown as sorted bars.

## Code layout

| File | Role |
|---|---|
| `app.py` | the Streamlit page: filters, tabs, query caching |
| `src/nyc_dashboard/config.py` | database connection and paths |
| `src/nyc_dashboard/db.py` | running a read query (SQLAlchemy + psycopg 3) |
| `src/nyc_dashboard/queries.py` | the SQL queries and the shared filter (`Filters`, `where_clause`) |
| `src/nyc_dashboard/metrics.py` | averages and rates computed from the sums, check of the columns received |
| `src/nyc_dashboard/charts.py` | the Plotly charts (shared style, bars, lines, heatmap, map) |
| `assets/taxi_zones.geojson` | outlines of the taxi zones, copied from exercise 5 (`scripts/build_zones.py`) |
| `tests/` | 32 `pytest` tests: queries (dates, month bounds, filters), indicators (cancellations, weighted averages, divisions by zero), charts |

Docstrings follow the NumpyDoc format; to generate a skeleton: `uv run pyment -o numpydoc -w <file.py>`.

## What the data shows (January 2024)

- 89% of pickups are in Manhattan, for short rides (2.3 miles, $22.63 on average). Queens weighs only 9%, but with 12.4 miles and $69.88 per ride: these are the airports. JFK is the 3rd pickup zone of the city.
- The average speed falls to about 10 mph between 10 AM and 6 PM, against nearly 20 mph at 5 AM.
- Thursday is the busiest day, Monday and Sunday the quietest, with longer rides.
- The card tip rate is 24% in Manhattan and 20% in Queens, but 6% in Brooklyn and 1% in the Bronx (first months of 2024).
- The most frequent routes are short and stay in the Upper East Side.

## Status

- Done: uv project, connection to the warehouse, 6 tabs, shared filters, map of the zones, unit tests, flake8, screenshots in the report (`docs/report/figures/`)
