# Exo 1 · Data retrieval

Copies the monthly NYC yellow taxi files into the RustFS data lake.

```
NYC TLC website ──► data/raw/ ──► s3a://nyc-raw/nyc_raw/
        └──────────── direct ─────────────┘
```

## Run

RustFS must be running (`docker compose up -d` from the repo root).

```bash
sbt "run local  2026-01"           # 1. NYC TLC  -> data/raw
sbt "run upload 2026-01"           # 2. data/raw -> RustFS
sbt "run direct 2026-01 2026-02"   # 3. NYC TLC  -> RustFS, no local copy

sbt test
```

```
[copy]   https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2026-02.parquet -> s3a://nyc-raw/nyc_raw/yellow_tripdata_2026-02.parquet
[done]   58.7 MB
[verify] 3399866 rows read back by Spark
```

## Code

| File | Role |
|------|------|
| `Main.scala` | The three steps |
| `DataLake.scala` | RustFS access through Spark / S3A |
| `Transfer.scala` | Byte copies: download, upload, streaming |
| `TlcSource.scala` | NYC TLC file names and URLs |
| `Args.scala` | Command line |

## Choices

- **Exact copy.** The raw zone keeps each file as published, so it is copied byte for byte rather than rewritten by Spark. Spark then reads it back to prove it is a valid parquet.
- **No local copy in step 3.** The download is streamed into RustFS through memory (`fs.s3a.fast.upload.buffer=bytebuffer`).
- **No broken files.** An interrupted transfer is cancelled and removed instead of leaving a truncated parquet.
- **Safe to re-run.** Existing files are skipped unless `--overwrite` is given. If one month fails, the others still run.
