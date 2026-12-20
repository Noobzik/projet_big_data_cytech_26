# Exercise 3: Data Warehouse (constellation on a snowflake model)

Creates the tables of the PostgreSQL Data Warehouse and the monthly loading functions, and inserts the reference data.

- `creation.sql`: tables, constraints, indexes and loading functions
- `insertion.sql`: codes of the TLC data dictionary, the 265 zones of `taxi_zone_lookup.csv`, calendar 2020-2030

## Usage

`docker compose up -d` at the root of the repo starts PostgreSQL (`localhost:5432`, database `nyc_taxi_dw`, `postgres` / `postgres`). At the first start (empty volume), both scripts are run automatically.

If the database already exists, the scripts are **not** run again automatically. To apply a new version of the schema, run them by hand (they drop and recreate every table, ride data included):

```
docker exec -i postgres psql -U postgres -d nyc_taxi_dw -v ON_ERROR_STOP=1 -f /docker-entrypoint-initdb.d/creation.sql
docker exec -i postgres psql -U postgres -d nyc_taxi_dw -v ON_ERROR_STOP=1 -f /docker-entrypoint-initdb.d/insertion.sql
```

Warning: do not use `docker compose down -v` to start from scratch, it also deletes the RustFS volume (the Data Lake).

## Schema

```
                 dim_vendor    dim_rate_code    dim_payment_type
                       \             |             /
                        \            |            /
  dim_date ─────────── fact_trip (1 row = 1 ride) ─────── etl_load
       \                   |    \                    (1 row = 1 load)
        \                  |     dim_location (pickup AND dropoff)
         \                 |          |
          \                |     dim_borough      ← "snowflake" branch
           \               |
            agg_trip_daily (1 row = day x pickup zone x payment x rate x vendor)
            shares the same dimensions as fact_trip
```

| Table | Role | Rows |
|---|---|---|
| `fact_trip` | detailed facts, one row per ride | ~3.5 M per month |
| `agg_trip_daily` | facts aggregated per day, read by the dashboard | ~53 k per month (56,452 in March 2024) |
| `dim_vendor`, `dim_rate_code`, `dim_payment_type` | labels of the TLC codes | 4, 7, 7 |
| `dim_location` → `dim_borough` | taxi zones and their borough | 265, 8 |
| `dim_date` | calendar (key `YYYYMMDD`) | 4018 |
| `etl_load` | tracking of the monthly loads (technical table) | 1 per run |

## Modelling choices

**One row per ride (grain of `fact_trip`).** It is the grain of the raw files: every aggregation stays possible afterwards.

**Snowflake, only on the zones.** A zone (265) belongs to a borough (Manhattan, Brooklyn, Queens, Bronx, Staten Island, plus EWR = Newark airport, Unknown, N/A). Putting the name of the borough in `dim_location` would repeat it dozens of times: it is split into `dim_borough` (normalised form). The other dimensions have no hierarchy and stay flat, as in a star: the dashboard queries make 1 or 2 joins.

**Constellation: a second fact table, `agg_trip_daily`.** With at least two years of data (~85 M rides), each chart of the dashboard would run a `COUNT` / `SUM` over tens of millions of rows again, and Streamlit reruns its whole script at each click. `agg_trip_daily` holds the same facts already aggregated per day (63 times fewer rows, measured from February to April 2024) and shares the dimensions of `fact_trip`. It only holds **additive measures** (counts and sums): it can be aggregated again at any level (month, borough, ...) with `SUM()`, and averages are computed at query time (`SUM(tip_amount_sum) / SUM(trip_count)`). The dropoff zone is not in it (265 x 265 combinations): origin-destination analyses use `fact_trip`.

**Cancellations in the aggregate.** In the raw data, a refunded or disputed ride appears twice: the ride, then a row of negative amounts that cancels it (in March 2024, 88% of the rows with a negative `total_amount` have this positive "twin", see the README of exercise 2). `fact_trip` keeps both rows, like the source. In `agg_trip_daily`:
- the sums of amounts cover every row: they give the **net** revenue (a ride and its cancellation cancel out);
- `trip_count` and the ride measures (passengers, distance, duration) only cover the rows with `total_amount >= 0`: a refunded ride is not counted twice;
- `reversal_count` gives the number of cancellation rows.

**Small dimensions of codes (vendor, payment, rate).** The fact table only stores an integer, the dimension gives its label. The labels are thus defined once, in the database, and visible to any tool connected to it (Streamlit, SQL query, Tableau / Power BI). The foreign key also ensures that only the codes of the TLC dictionary are accepted.

**Natural keys.** The keys of the dimensions are the TLC codes (`VendorID`, `PULocationID`, ...) and the date in the `YYYYMMDD` format. The Spark job of exercise 2 writes the codes as they are, without looking up a surrogate key.

**"Unknown" members.** Rate 99, payment 5 and zones 264 / 265 exist in the dimensions: a missing code is turned into "unknown" by exercise 2 instead of making the insertion fail, and the foreign keys stay `NOT NULL`.

**Deliberate denormalisations.** A data warehouse is never updated row by row: a whole month is loaded or deleted. A derived value therefore cannot become inconsistent with its source, and reads are far more frequent than writes. A computable value is stored only if it is computed in one place and the gain in reading is real:

| Computable value stored | Reason |
|---|---|
| `dim_date` (year, month, day of the week, weekend, ...) | computed once in `insertion.sql`, direct filters and labels for the dashboard |
| `fact_trip.pickup_date_id` | join key to `dim_date`, also used to delete a month |
| `agg_trip_daily` | 63 times fewer rows to read, recomputed by a single function after each load |

Not stored because the gain is nil: the duration of the ride (`dropoff_datetime - pickup_datetime`, computed on the fly) and an "airport" flag (already given by `service_zone IN ('Airports', 'EWR')`). `total_amount` is not a derived value: it comes from the meter and does not always equal the sum of the other amounts.

**Indexes.**
- BRIN index on `fact_trip.pickup_date_id`: rides are added month after month, hence in date order. A BRIN takes a few KB (a B-tree hundreds of MB) and is enough for the filters by period and the deletion of a month.
- B-tree on the pickup and dropoff zones (filters "rides from / to this zone").
- No index on the vendor, payment and rate: with 4 to 7 values, a filter keeps a large part of the table and PostgreSQL scans it anyway. These indexes would only slow down the loading.

**Load tracking (`etl_load`).** Each run of the monthly load adds a row: source file, month, status (`running`, `success`, `failed`), rows read / loaded / rejected, start and end times. Each ride keeps the `load_id` of the load that inserted it (lineage). It is a common practice (audit table / "batch control"): it is used for monitoring (exercise 6) and gives the data quality figures for the report.

## Loading a month (used by exercise 2)

The load is **idempotent**: running a month again replaces it, without duplicates.

```sql
INSERT INTO etl_load (source_path, year, month)
VALUES ('s3a://nyc-raw/yellow/year=2024/month=03/', 2024, 3)
RETURNING load_id;                                     -- 1. open the load
SELECT delete_month(2024, 3);                          -- 2. delete the month from fact_trip and agg_trip_daily
-- 3. add the cleaned rides of the month to fact_trip (Spark, with the load_id)
SELECT refresh_agg_month(2024, 3);                     -- 4. recompute agg_trip_daily for this month
UPDATE etl_load SET status = 'success', rows_read = ..., rows_loaded = ...,
       rows_rejected = ..., finished_at = CURRENT_TIMESTAMP
WHERE load_id = ...;                                   -- 5. close the load
```

- `delete_month` and `refresh_agg_month` compute the bounds of the month (`YYYYMM01` to `YYYYMM31`): they work for any month.
- Condition: exercise 2 rejects the rides whose pickup is not in the month of the file. Otherwise `delete_month` would not find them on a reload.
- Spark writes with its own connections, so steps 2 and 3 are not in the same transaction. If the job crashes in the middle, the month is partly loaded, but running it again repairs it (it starts by deleting the month).

## Tests done

On a temporary PostgreSQL 17 test database:
- both scripts run without errors, including when run again on a filled database;
- dimensions: 4 vendors, 7 rates, 7 payment types, 8 boroughs, 265 zones, 4018 dates;
- loading March 2024 twice in a row: no duplicates, the rides of April are not touched;
- the totals of `agg_trip_daily` (number of rides, total amount) equal those of `fact_trip`;
- cancellations: two $50 rides and their two cancellations give 2 rides, 2 cancellations, $0 of net revenue and a distance not doubled;
- expected errors: month 13 refused, missing `load_id` refused (foreign key), unknown status refused.

## Status

- Done: `creation.sql` (snowflake + aggregate table handling the cancellations + load tracking + loading functions), `insertion.sql`, PostgreSQL service in `docker-compose.yml`, modelling choices explained in the report (`docs/report/`)
