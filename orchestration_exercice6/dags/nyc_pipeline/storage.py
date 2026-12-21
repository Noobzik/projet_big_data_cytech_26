"""Accès à RustFS et PostgreSQL, avec les mêmes variables d'environnement
que les jobs Scala (voir docker-compose.yml)."""
import os
from pathlib import Path

import boto3
import psycopg2
import pyarrow.dataset as ds
from botocore.exceptions import ClientError
from pyarrow import fs

from nyc_pipeline.months import month_bounds
from nyc_pipeline.quality import kept_ratio

BUCKET = "datalake"
SQL_DIR = Path(os.environ.get("PROJECT_DIR", "/opt/project")) / \
    "spark_data_integration_exercice3"

RUSTFS_URL = os.environ.get("RUSTFS_ENDPOINT", "http://rustfs:9000")
RUSTFS_KEY = os.environ.get("RUSTFS_ACCESS_KEY", "rustfsadmin")
RUSTFS_SECRET = os.environ.get("RUSTFS_SECRET_KEY", "rustfsadmin123")

MONITORING_SQL = """
CREATE SCHEMA IF NOT EXISTS monitoring;
CREATE TABLE IF NOT EXISTS monitoring.pipeline_run (
    id          SERIAL PRIMARY KEY,
    dag_run_id  TEXT NOT NULL,
    month       CHAR(7) NOT NULL,
    raw_rows    BIGINT NOT NULL,
    clean_rows  BIGINT NOT NULL,
    fact_rows   BIGINT NOT NULL,
    kept_pct    NUMERIC(5,2) NOT NULL,
    status      TEXT NOT NULL CHECK (status IN ('ok', 'ko')),
    problems    TEXT,
    checked_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


def pg_connect():
    """Connexion au Data Warehouse nyc_dwh."""
    return psycopg2.connect(
        host=os.environ.get("POSTGRES_HOST", "postgres"),
        port=os.environ.get("POSTGRES_PORT", "5432"),
        dbname=os.environ.get("POSTGRES_DB", "nyc_dwh"),
        user=os.environ.get("POSTGRES_USER", "bigdata"),
        password=os.environ.get("POSTGRES_PASSWORD", "bigdata123"),
    )


def ensure_bucket():
    """Crée le bucket datalake s'il n'existe pas. Renvoie True si créé."""
    s3 = boto3.client("s3", endpoint_url=RUSTFS_URL,
                      aws_access_key_id=RUSTFS_KEY,
                      aws_secret_access_key=RUSTFS_SECRET,
                      region_name="us-east-1")
    try:
        s3.head_bucket(Bucket=BUCKET)
        return False
    except ClientError:
        s3.create_bucket(Bucket=BUCKET)
        return True


def ensure_dwh_schema():
    """Lance creation.sql et insertion.sql si fact_trip n'existe pas.

    creation.sql commence par des DROP TABLE : on ne le relance jamais
    sur un entrepôt déjà rempli. Renvoie True si le flocon a été créé.
    """
    conn = pg_connect()
    try:
        with conn, conn.cursor() as cur:
            cur.execute("SELECT to_regclass('public.fact_trip')")
            missing = cur.fetchone()[0] is None
            if missing:
                cur.execute((SQL_DIR / "creation.sql").read_text())
                cur.execute((SQL_DIR / "insertion.sql").read_text())
            cur.execute(MONITORING_SQL)
        return missing
    finally:
        conn.close()


def count_parquet_rows(path):
    """Nombre de lignes d'un parquet du bucket (lu dans les métadonnées)."""
    scheme, host = RUSTFS_URL.split("://")
    s3 = fs.S3FileSystem(access_key=RUSTFS_KEY, secret_key=RUSTFS_SECRET,
                         endpoint_override=host, scheme=scheme,
                         region="us-east-1")
    full_path = f"{BUCKET}/{path}"
    if s3.get_file_info(full_path).type == fs.FileType.NotFound:
        return 0
    return ds.dataset(full_path, filesystem=s3).count_rows()


def count_fact_rows(month):
    """Nombre de courses du mois dans fact_trip."""
    conn = pg_connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM fact_trip "
                        "WHERE pickup_date_id BETWEEN %s AND %s",
                        month_bounds(month))
            return cur.fetchone()[0]
    finally:
        conn.close()


def record_run(run_id, counts, problems):
    """Ajoute une ligne dans monitoring.pipeline_run."""
    conn = pg_connect()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(MONITORING_SQL)
            cur.execute(
                "INSERT INTO monitoring.pipeline_run (dag_run_id, month, "
                "raw_rows, clean_rows, fact_rows, kept_pct, status, problems)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (run_id, counts["month"], counts["raw_rows"],
                 counts["clean_rows"], counts["fact_rows"],
                 round(100 * kept_ratio(counts), 2),
                 "ko" if problems else "ok", "; ".join(problems) or None))
    finally:
        conn.close()
