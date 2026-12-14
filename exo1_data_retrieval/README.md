# exo1_data_retrieval

Collects the monthly NYC TLC yellow taxi parquet files into the RustFS data lake (`s3a://nyc-raw/nyc_raw/`).

## Run

Start RustFS first (`docker compose up -d` from the repo root), then from this folder:

| Step | Command | What it does |
|------|---------|--------------|
| 1 | `sbt "run local 2026-01"` | NYC TLC → `data/raw/yellow_tripdata_2026-01.parquet` |
| 2 | `sbt "run upload 2026-01"` | `data/raw/` → `s3a://nyc-raw/nyc_raw/yellow_tripdata_2026-01.parquet` |
| 3 | `sbt "run direct 2026-01 2026-02"` | NYC TLC → RustFS directly, no local copy. Several months allowed |

- Files that already exist are skipped. Add `--overwrite` to replace them.
- After steps 2 and 3, Spark reads the file back from RustFS and prints its row and column counts. This shows the upload is a valid parquet.
- If one month fails (for example, not published yet), the error is printed, the other months still run, and the exit code is 1.
- `sbt test` runs the unit tests, which don't need RustFS.

Example (December 2026):
```
[direct] https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2026-02.parquet -> s3a://nyc-raw/nyc_raw/yellow_tripdata_2026-02.parquet
         58.7 MB transferred
[verify] 3399866 rows, 20 columns in s3a://nyc-raw/nyc_raw/yellow_tripdata_2026-02.parquet
```

## Code

| File | Role |
|------|------|
| `Main.scala` | Entry point: parses the command, builds the Spark session wired to RustFS (S3A), runs the step |
| `Args.scala` | Command line parsing and validation (`<mode> <yyyy-MM>... [--overwrite]`) |
| `TlcSource.scala` | NYC TLC download URL and file naming |
| `Transfer.scala` | Byte transfers: HTTP → local file, local file → RustFS, HTTP → RustFS |

## Design choices (for the report)

- **Byte copy, not a Spark rewrite.** The raw zone of a data lake keeps the source file exactly as published. The file is copied byte for byte with the Hadoop `FileSystem` API (S3A), which is the same layer Spark uses. Re-encoding the parquet with Spark would change the file.
- **Streaming in step 3.** The HTTP response is copied to RustFS in 1 MiB chunks. With `fs.s3a.fast.upload.buffer=bytebuffer`, S3A buffers the multipart upload in memory, so nothing is written to the local disk.
- **No partial files.** Step 1 writes to `.part` and renames the file once it is complete. In steps 2 and 3, if the transfer fails mid-way, the S3 upload is aborted and the object deleted. Without this, closing the stream would publish a truncated parquet.
- **Configuration through environment variables** (`S3_ENDPOINT`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_BUCKET_RAW`, `RAW_DIR`). The defaults match `docker-compose.yml`.
- The S3A timeouts are 15 s instead of the template's 5–6 s, because Hadoop 3.4 rejects lower values and raises them anyway with a warning.

## Known noise

`SLF4J: Failed to load class "org.slf4j.impl.StaticLoggerBinder"` is printed by the AWS SDK bundled inside the S3A connector. It is harmless.
