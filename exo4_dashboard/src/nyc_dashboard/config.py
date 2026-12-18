"""Settings of the dashboard: database connection and file paths."""

import os
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[2]
ZONES_FILE = PROJECT_DIR / "assets" / "taxi_zones.geojson"

# Same database as exercises 2 and 3 (docker-compose.yml at the root of the repo).
# Each value can be overridden by an environment variable, e.g. to reach another host.
DB_HOST = os.environ.get("DW_HOST", "localhost")
DB_PORT = int(os.environ.get("DW_PORT", "5432"))
DB_NAME = os.environ.get("DW_NAME", "nyc_taxi_dw")
DB_USER = os.environ.get("DW_USER", "postgres")
DB_PASSWORD = os.environ.get("DW_PASSWORD", "postgres")


def database_url():
    """Build the SQLAlchemy URL of the data warehouse.

    Returns
    -------
    str
        URL using the psycopg (version 3) driver.
    """
    return (f"postgresql+psycopg://{DB_USER}:{DB_PASSWORD}"
            f"@{DB_HOST}:{DB_PORT}/{DB_NAME}")
