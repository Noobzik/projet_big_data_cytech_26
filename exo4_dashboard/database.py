import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row


ROOT_DIR = Path(__file__).resolve().parents[1]
load_dotenv(ROOT_DIR / ".env")


def get_connection():
    """Ouvre une connexion au Data Warehouse."""
    return psycopg.connect(
        host=os.environ["HOST_ADDRESS"],
        port=int(os.environ["POSTGRES_HOST_PORT"]),
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        connect_timeout=5,
        row_factory=dict_row,
    )


def execute_query(query, params=None):
    """Exécute une requête SQL et retourne ses résultats."""
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(query, params)
            return cursor.fetchall()
