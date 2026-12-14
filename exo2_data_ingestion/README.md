# Exo 2 · Cleaning and multi-branch ingestion

One Spark job reads the raw files written by exo 1, validates them once, then writes them twice.

```
s3a://nyc-raw/nyc_raw/   ──► validation ──┬──► Branch 1: s3a://nyc-clean/yellow_tripdata/   (ML, exo 5)
                                          └──► Branch 2: PostgreSQL fact_trip              (dashboard, exo 4)
```

## Run

RustFS and PostgreSQL must be running (`docker compose up -d` from the repo root). The month must already be in RustFS (exo 1).

```bash
sbt "run 2026-01 2026-02"
sbt test
```

```
=== 2026-01
[rule]     pickup inside the month             7 rows dropped
[rule]     dropoff after pickup                1 rows dropped
[rule]     positive distance             125,738 rows dropped
[rule]     no negative amount             40,002 rows dropped
[validate] 3,724,889 raw -> 3,562,052 valid (95.6%)
[branch 1] clean parquet -> s3a://nyc-clean/yellow_tripdata/year=2026/month=1
[branch 2] 3,562,052 trips -> PostgreSQL fact_trip
```

## Code

| File | Role |
|------|------|
| `Main.scala` | The job: read, validate, branch 1, branch 2 |
| `Validation.scala` | The data contract, one rule per line |
| `DataLake.scala` | RustFS access through Spark / S3A |
| `Warehouse.scala` | Mapping to `fact_trip` and the JDBC load |
| `Month.scala` | One monthly file, e.g. `2026-01` |

## Choices

- **The contract** is the NYC TLC data dictionary plus the constraints of the exo 3 schema. A row that breaks a foreign key or a `CHECK` would make PostgreSQL reject its whole batch, so it is dropped before the load.
- **Flex Fare trips are kept.** Payment type 0, about 29% of the trips, comes with no passenger count and no rate code. Dropping these trips would lose almost a third of the data. They are kept, with the rate code set to 99 ("Unknown") and the passenger count left empty.
- **Validated once, written twice.** The clean data is cached in memory, and both branches reuse it.
- **Safe to re-run.** Branch 1 overwrites only that month's partition. Branch 2 deletes that month from `fact_trip` before inserting it.
- **UTC everywhere.** Trip times have no time zone. A local time zone would shift the trips during the daylight saving change (29 March 2026) and break `dropoff >= pickup`.
