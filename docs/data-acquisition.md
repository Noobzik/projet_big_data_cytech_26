# Real test data

The project uses the official NYC Taxi and Limousine Commission (TLC) Yellow
Taxi Trip Record files. TLC publishes the records monthly in Parquet format:

<https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page>

The first reproducible local test input is January 2025:

```text
yellow_tripdata_2025-01.parquet
Source URL: https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2025-01.parquet
Rows: 3,475,226
Columns: 20
SHA-256: 9AF277E4C0D3F9DEB30644DA822981E1E7DF6AF58313170FD3AA8A474485488A
```

The file is stored locally at
`data/raw/yellow_tripdata_2025-01.parquet`. The repository ignores `data/`,
so the dataset is intentionally not committed to Git.

## Reproduce the download

From the repository root in PowerShell:

```powershell
$target = 'data/raw/yellow_tripdata_2025-01.parquet'
New-Item -ItemType Directory -Force (Split-Path $target) | Out-Null
Invoke-WebRequest `
  -Uri 'https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2025-01.parquet' `
  -OutFile $target
Get-FileHash $target -Algorithm SHA256
```

For the normal project path, the file should then be uploaded by Exo 1 to:

```text
s3a://datalake/nyc_raw/yellow_tripdata_2025-01.parquet
```

Exo 2 validates it and writes the clean partition. The warehouse writer from
branch 2 must then load the validated rows into `fact_trip`; the dashboard does
not read raw Parquet directly.

## Source compatibility

The January 2025 schema contains the expected TLC fields, including
`VendorID`, pickup/drop-off timestamps, `PULocationID`, `DOLocationID`,
`RatecodeID`, `payment_type`, fare components, `total_amount`, and
`cbd_congestion_fee`. The latter was added to 2025 TLC records and is mapped by
the warehouse model.
