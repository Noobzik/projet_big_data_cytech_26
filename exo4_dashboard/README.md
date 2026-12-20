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

## Run in Docker Compose

From the repository root, create the local environment file once and start the
dashboard with its PostgreSQL dependency:

```powershell
Copy-Item .env.example .env
docker compose up -d postgres dashboard
```

The dashboard is then available at `http://localhost:8501/`. Inside Compose it
connects to PostgreSQL through the service name `postgres`, not `localhost`.
The image runs as the unprivileged `dashboard` user and contains only the
dashboard source and its locked Python dependencies. Credentials are supplied
at runtime through `.env`; they are never copied into the image.

To inspect the service health and logs:

```powershell
docker compose ps dashboard
docker compose logs --follow dashboard
```

Stop only the dashboard with `docker compose stop dashboard`.

## Design contract

- Operational dashboard: scanability and familiar controls take priority over decoration.
- Restrained palette: teal is reserved for selection and system status; orange marks the toll signal.
- Responsive structure: sidebar navigation and metric columns collapse naturally on narrow screens.
- Every data view has an explicit connected, empty, or database-error state.
- Queries use the existing fact and dimension tables, with a 60-second cache for stable reads.

## Fare service and map

The map uses bundled TLC polygons; it does not need a tile server. Pickups
without a matching polygon are counted separately.

For a local Streamlit process, set `TAXI_FARE_API=http://localhost:8000`
when the fare service runs on the same machine. Docker Desktop defaults to
`http://host.docker.internal:8000`. The form posts to `/predict`; the
warehouse views do not depend on the fare service.
