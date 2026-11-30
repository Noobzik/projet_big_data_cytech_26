# NYC Taxi Observatory

Streamlit dashboard for the read-only PostgreSQL OLAP warehouse created in
[`../exo3_sql_olap/creation.sql`](../exo3_sql_olap/creation.sql).

## Run locally

From this directory, create the UV environment and start the app:

```powershell
uv sync
uv run streamlit run app.py
```

The dashboard reads connection settings from environment variables. It never
embeds credentials or accepts arbitrary SQL from the browser:

```text
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_DB=nyc_dw
POSTGRES_READONLY_USER=nyc_reader
POSTGRES_READONLY_PASSWORD=<secret>
```

The PostgreSQL initialization creates the role from
`POSTGRES_READONLY_USER` and `POSTGRES_READONLY_PASSWORD`, then grants it
`SELECT` access only. Until fact rows are loaded, the app intentionally renders
explicit empty states instead of fabricated sample data.

## Design contract

- Operational dashboard: scanability and familiar controls take priority over decoration.
- Restrained palette: teal is reserved for selection and system status; orange marks the toll signal.
- Responsive structure: sidebar navigation and metric columns collapse naturally on narrow screens.
- Every data view has an explicit connected, empty, or database-error state.
- Queries use the existing fact and dimension tables, with a 60-second cache for stable reads.
