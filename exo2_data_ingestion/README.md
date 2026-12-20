# Exercise 2: data cleaning and multi-branch ingestion

Reads the raw parquet files stored by exercise 1 in RustFS (`nyc-raw`), validates them against the TLC data dictionary, then:
- **branch 1**: writes a clean parquet to RustFS, for Machine Learning (exercise 5);
- **branch 2**: loads the rides into the PostgreSQL Data Warehouse (tables of exercise 3).

As the subject asks, it is **a single Spark job per month, with branches**:

```
raw parquet of the month (nyc-raw)
   │  cleaning (Cleaner): rejects invalid rows, fixes missing codes
   │  (kept in memory for both branches)
   ├──► branch 1: clean parquet (nyc-clean), for exercise 5
   └──► branch 2: warehouse keys added in memory → PostgreSQL (fact_trip, agg_trip_daily, etl_load)
```

## Requirements

- Java 17 or 21, sbt, Docker
- RustFS running and filled by exercise 1 (`docker compose up -d` at the root, then `sbt "run ingest <year> <month>"` in `exo1_data_retrieval/`)
- Bucket **`nyc-clean`** created in the RustFS console (http://localhost:9001, `rustfsadmin` / `rustfsadmin`), for branch 1
- PostgreSQL running (`docker compose up -d`) with the tables of exercise 3 (created automatically at the first start, see `exo3_sql_olap/README.md`), for branch 2
- To read a local file instead of RustFS: a file downloaded into `data/raw/` by exercise 1 (`sbt "run download 2024 3"`)

## Usage

From `exo2_data_ingestion/`:

```
sbt "run ingest 2024 3"                             # monthly job: cleaning + branches 1 and 2 (reads nyc-raw)
sbt "run ingest 2024 3 ../data/raw/yellow_tripdata_2024-03.parquet"    # same, reading a local file
sbt "run profile 2024 3"                            # quality profile of the month 2024-03 in RustFS
sbt "run profile 2024 3 ../data/raw/yellow_tripdata_2024-03.parquet"   # same on a local file
sbt "run explore"                                   # schema, number of rows and sample of nyc-raw/yellow/
sbt "run explore <path>"                            # same on another path (folder or parquet file)
sbt test                                            # unit tests (cleaning and branch 2)
```

On Windows, run `sbt` from PowerShell or cmd (Git Bash passes quotes badly to `sbt.bat`). The Spark warning about `winutils.exe` / `HADOOP_HOME` has no effect.

`ingest` can be run again for the same month: it replaces the folder of the month in `nyc-clean` and the rides of the month in PostgreSQL, without duplicates. It first checks that PostgreSQL answers and that its calendar (`dim_date`, 2020-2030) covers the month, so that it fails at once with a clear message rather than after several minutes.

## Code layout

`src/main/scala/fr/cytech/ingestion/`:

| File | Role |
|---|---|
| `Main.scala` | entry point, reading the arguments |
| `SparkConfig.scala` | local Spark session configured for RustFS (S3) and in UTC, bucket names and paths of a month |
| `WarehouseConfig.scala` | connection to PostgreSQL (`localhost:5432`, database `nyc_taxi_dw`, `postgres` / `postgres`) |
| `TlcDictionary.scala` | codes allowed by the TLC dictionary (vendors, rates, payments, zones). **Must stay identical to the reference data of `exo3_sql_olap/insertion.sql`**, otherwise the insertion fails on the foreign keys |
| `Cleaner.scala` | cleaning rules, shared by both branches (see "Cleaning rules") |
| `Ingestion.scala` | monthly job: reading, cleaning, writing both branches, summary of the rejected rows |
| `Warehouse.scala` | branch 2: warehouse keys and loading into PostgreSQL |
| `Profiler.scala` | quality profile of a month (read only) |

`src/test/scala/fr/cytech/ingestion/`: 25 unit tests on small tables built in memory (neither RustFS nor PostgreSQL needed):
- `CleanerSpec.scala` (20 tests): at least one per cleaning rule;
- `WarehouseSpec.scala` (5 tests): columns sent to `fact_trip`, date key, `load_id`;
- `TestSpark.scala`: local Spark session shared by the tests.

## Output of branch 1 (`nyc-clean`)

Same layout as the raw data: `nyc-clean/yellow/year=2024/month=03/` (`part-*.parquet` files). Spark adds the `year` and `month` columns when reading the whole `yellow/` folder.

The columns have the names of the `fact_trip` table of exercise 3 and the same type whatever the month:

| Column | Type | Raw column |
|---|---|---|
| `vendor_id`, `rate_code_id`, `payment_type_id`, `pickup_location_id`, `dropoff_location_id`, `passenger_count` | int | `VendorID`, `RatecodeID`, `payment_type`, `PULocationID`, `DOLocationID`, `passenger_count` |
| `pickup_datetime`, `dropoff_datetime` | timestamp (without time zone) | `tpep_pickup_datetime`, `tpep_dropoff_datetime` |
| `store_and_fwd_flag` | string | same name |
| `trip_distance` and all the amounts (`fare_amount`, ..., `total_amount`, `airport_fee`, `cbd_congestion_fee`) | double | same names (`Airport_fee` renamed); `cbd_congestion_fee` is NULL before 2025 |

For exercise 5: `passenger_count` can be NULL (unknown), `rate_code_id` is 99 when it is unknown, and the cancellations (negative amounts) are present. See "Cleaning rules" to filter the training set.

## The quality profile (`profile`)

For a given month, without writing anything, it prints:
- the number of NULL values per column;
- the date problems: pickup outside the month of the file, dropoff before pickup, duration of zero or above 24 h;
- the codes missing from the TLC dictionary (vendor, rate, payment, zones outside 1-265, Y/N flag);
- the suspicious values: 0 passengers, more than 6 passengers, distance of zero or > 100 miles, negative amounts, price > $500;
- whether `total_amount` matches the sum of its parts;
- for the negative amounts: how many cancel another row (same ride, opposite amount);
- tables per vendor and per payment type, the distribution of the codes, and the quantiles (min, 1%, median, 99%, max) of the distances, durations and amounts.

The thresholds (100 miles, $500, 24 h, 6 passengers) only flag values; they are not rejection rules.

## Results on March 2024 (3,582,628 rides)

**The codes are clean.** No vendor, rate, payment or zone outside the dictionary. Only vendors 1, 2 and 6 appear.

**"Flex Fare" rides (payment 0) explain all the NULL values.** 426,190 rides (11.9%) have `payment_type = 0`; they are exactly those with no `passenger_count`, `RatecodeID`, `store_and_fwd_flag`, `congestion_surcharge` or `Airport_fee`. This is not data missing at random, but another kind of ride (price set at booking). The 460 rides of vendor 6 are all of this kind.

**Negative amounts are cancellations, not typing errors.** 1.6% of the rides have a negative amount. They are concentrated on the "no charge" (30% of these rides) and "dispute" (46%) payments, almost absent in cash (2%) and absent with cards.

**A cancellation is a second row, not a second ride.** Of the 44,311 rows with a negative `total_amount`, 38,899 (88%) have a positive "twin": same vendor, same times, same zones, and in 38,391 cases exactly the opposite amount. The ride is therefore recorded once, then cancelled by a row of opposite sign. Keeping both rows gives the right net revenue (they cancel out), but counting each row as a ride would count these rides twice. 5,412 negative rows have no twin in the month.

**`passenger_count = 0` comes almost only from vendor 1** (4.6% of its rides, against 0.01% for vendor 2): the driver does not fill the field. 0 therefore means "unknown", not "no passenger".

**`total_amount` is not always the sum of its parts** (30.6% of the rides). For vendor 1, this is the case for 91.7% of the rides, 75.5% of them because the congestion surcharge ($2.50) is **already included in `extra`** and counted a second time in `congestion_surcharge`. The rest of the gaps (vendor 1 and 11% of the rides of vendor 2) is not explained yet. Consequences: `total_amount` is the reference value (it comes from the meter), `extra` and `congestion_surcharge` must not be added up in the dashboard, and the parts must not be used as variables to predict the price (exercise 5).

**Few date problems.** 23 rides outside the month (19 on 29/02, 2 on 01/04, 2 on 31/12/2002), 117 dropoffs before pickup, 1,011 durations of zero, 20 durations above 24 h.

**Time zone trap.** The times of the rides have no time zone (New York local time). A first version of the profile, which computed the durations with `timestampdiff` in the time zone of the computer (Europe/Paris), found 637 dropoffs before pickup instead of 117: on the night of 31 March 2024, France switches to summer time and the hour 02:00-02:59 does not exist, so Spark shifts these times by one hour. The same trap appeared in branch 2: Spark's JDBC writer converts times with the time zone of the JVM (and not that of Spark SQL), and a ride of 31/03 at 02:53 arrived in PostgreSQL at 03:53, after its dropoff, which the `chk_trip_chronology` constraint refused. The job now sets **both** time zones to UTC (no summer time): that of Spark SQL and that of the JVM (`SparkConfig`). The 24 h rule and the date key are also computed without a time zone; unit tests check these cases. Check in PostgreSQL: the 3,127 rides of 31/03 between 02:00 and 02:59 kept their New York time.

**Extreme distances and amounts.** 2.4% of distances of zero, 122 rides above 100 miles (maximum 176,836 miles), 30 prices above $500. The median is 1.75 miles, 12.5 minutes and $20.52 in total; 99% of the rides are shorter than 19.9 miles and cheaper than $103.36.

## Cleaning rules (decided)

**Principle: exercise 2 only rejects what is invalid; exercise 5 chooses its own training data.**

- *Invalid*: the row breaks the TLC dictionary, a constraint of the database, or physics (dropoff before pickup, ride of 176,836 miles). It is wrong for any use: exercise 2 removes it, in the same way for both branches.
- *Unusual but real*: a cancellation, a ride with a distance of zero, a negotiated price of $600. These rows describe the real activity: the warehouse keeps them. Whether they help or hurt the model is an ML question, handled in exercise 5 (in Python, measured by the RMSE).

The parquet of branch 1 therefore holds **valid** data, not data already filtered for one model.

| Case | Share (March 2024) | Exercise 2 (both branches) | Exercise 5 (ideas) |
|---|---|---|---|
| Pickup outside the month of the file | 0.001% | **rejected** (needed by the idempotent reload of exercise 3) | — |
| Dropoff before pickup | 0.003% | **rejected** (`chk_trip_chronology` constraint) | — |
| Code outside the dictionary | 0% | **rejected** (foreign keys) | — |
| Duration > 24 h | 0.001% | **rejected** (meter left running) | — |
| Distance > 500 miles | < 0.001% | **rejected** (impossible) | — |
| `RatecodeID` NULL (Flex Fare) | 11.9% | replaced by 99 ("unknown") | — |
| `passenger_count = 0` or > 6 | 1.1% | replaced by NULL ("unknown") | — |
| Negative amounts (cancellations) | 1.6% | **kept**: the net revenue accounts for them; the aggregate of exercise 3 does not count them as rides | to exclude |
| Distance or duration of zero | 2.4% / 0.03% | kept | to exclude |
| Price > $500, distance between 100 and 500 miles | < 0.01% | kept | to test (for example removing the 0.1% most extreme) |
| Flex Fare, no charge, dispute payments (0, 3, 4) | 14.4% | kept | train on card and cash (1, 2) only, to test |

## Result of the cleaning on March 2024

`sbt "run ingest 2024 3"`:

| | Rows | Share |
|---|---|---|
| Read | 3,582,628 | 100% |
| **Valid (written to `nyc-clean`)** | **3,582,373** | 99.993% |
| Rejected | 255 | 0.007% |
| of which dropoff before pickup | 117 | 0.003% |
| of which distance > 500 miles | 95 | 0.003% |
| of which pickup outside the month | 23 | 0.001% |
| of which duration > 24 h | 20 | 0.001% |

Almost everything is kept, on purpose (only invalid rows are rejected). The fixes touch more rows: about 426,000 missing rate codes (Flex Fare rides) replaced by 99, and about 40,000 numbers of passengers (0 or more than 6) replaced by NULL.

## Branch 2: loading into PostgreSQL

It follows the monthly loading procedure of exercise 3 (see `exo3_sql_olap/README.md`):

| Step | What |
|---|---|
| 0 | check that PostgreSQL answers and that `dim_date` covers the month (at the start of the job, before any computation) |
| 1 | open the load: `INSERT INTO etl_load ... RETURNING load_id` (status `running`) |
| 2 | `SELECT delete_month(year, month)`: deletes the rides of the month already present, whatever load inserted them |
| 3 | in memory: add `pickup_date_id` (`YYYYMMDD`) and `load_id` to the cleaned rides |
| 4 | write the rides into `fact_trip` (Spark JDBC, 4 connections in parallel, inserts in batches of 10,000) |
| 5 | `SELECT refresh_agg_month(year, month)`: recomputes `agg_trip_daily` for this month |
| 6 | close the load: status `success`, rows read / loaded / rejected, end time |

On error, the load is marked `failed` and the error is raised again. **Running the month again is enough to repair it**: step 2 deletes what a failed load may have left. Steps 0, 1, 2, 5 and 6 are small SQL queries sent through a plain JDBC connection; only step 4 goes through Spark. The cleaned rides are kept in memory (`persist`) between the two branches, so as not to read and clean the raw file again.

The times of `etl_load` (`started_at`, `finished_at`) are in UTC.

### Result on March 2024

| Check | Result |
|---|---|
| Duration | 4 min 21 s for the whole job, of which 3 min 08 s for branch 2 |
| `etl_load` | status `success`, 3,582,628 read, 3,582,373 loaded, 255 rejected |
| `fact_trip` | 3,582,373 rows (1 GB with its indexes) |
| `agg_trip_daily` | 56,452 rows (63 times fewer than `fact_trip`): 3,538,064 rides and 44,309 cancellation rows, same totals as `fact_trip` (net revenue $97,154,428.29) |
| Reload | a second load of the month first deleted the 3,582,373 rides of the previous one: a single copy of the month |
| BRIN index on the date | 56 KB (against 154 MB for the B-tree of the primary key) |

Volume to plan: about 1 GB per month in PostgreSQL, so **20 to 30 GB for two years**. Docker's disk must be on a drive with this much space (Docker Desktop → Settings → Resources → Advanced → Disk image location).

## Problems met on Windows

- **Another PostgreSQL installed on Windows** (service `postgresql-x64-*`) can hold port 5432: Spark then connects to it and not to the container (authentication error, in French). Fix: stop the service (`Stop-Service postgresql-x64-18` as administrator, then `Set-Service ... -StartupType Manual`).
- **Drive C: full**: Docker's virtual disk is on C: by default and grows with PostgreSQL. Move it to another drive (see above): quit Docker Desktop, `wsl --shutdown`, start Docker Desktop again, then change the location of the disk.
- A load stopped abruptly (computer or Docker shut down) can stay with the status `running` in `etl_load`: running it again is enough, the old row stays in the history.

## Status

- Done: reading the raw data from RustFS (`explore`), quality profile of a month (`profile`), cleaning rules implemented and tested (`Cleaner`), branch 1 (clean parquet to `nyc-clean`), branch 2 (idempotent PostgreSQL loading tracked in `etl_load`), 25 unit tests; all checked on March 2024
- Loaded: the 12 months of 2024 and January 2025, in `nyc-clean` and in PostgreSQL
