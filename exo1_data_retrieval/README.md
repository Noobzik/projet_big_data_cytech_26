# Exercise 1: data retrieval

Downloads the parquet files of the New York yellow taxis (TLC website) and stores them in the RustFS Data Lake, bucket `nyc-raw`.

## Requirements

- Java 17 or 21, sbt, Docker
- RustFS running: `docker compose up -d` at the root of the repo
- Bucket `nyc-raw` created in the RustFS console (http://localhost:9001, `rustfsadmin` / `rustfsadmin`)

## Usage

From `exo1_data_retrieval/`:

```
sbt "run download 2024 1"   # step 1: TLC website -> data/raw
sbt "run upload 2024 1"     # step 2: data/raw -> RustFS
sbt "run ingest 2024 1"     # step 3: TLC website -> RustFS, without going through the disk
```

The arguments are the year and the month.

## Tests

```
sbt test
```

The unit tests need neither the internet nor RustFS. They check the name and address of the files, the rejection of invalid months, the path in `nyc-raw` (read by exercise 2), the download (with a small local web server) and the refusal to upload a missing file. The upload to RustFS is not covered: `upload` and `ingest` read the uploaded file back and print its number of rows.

## Layout in RustFS

Each file is stored by year and month in the `nyc-raw` bucket:

```
nyc-raw/yellow/year=2024/month=01/yellow_tripdata_2024-01.parquet
```

This path is the entry point of exercise 2. The `year=` and `month=` folders let Spark add the `year` and `month` columns when reading the whole `yellow/` folder, and read only the requested months.

## Status

- Done: steps 1, 2 and 3, unit tests
