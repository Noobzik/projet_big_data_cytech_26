"""Gestion de la connexion PostgreSQL et exécution des requêtes OLAP."""

import os
from typing import Any

import pandas as pd
import streamlit as st
from sqlalchemy import bindparam, create_engine, text
from sqlalchemy.engine import Engine, URL


@st.cache_resource
def get_engine() -> Engine:
    """Crée et met en cache le moteur SQLAlchemy vers PostgreSQL (nyc_dw)."""
    url = URL.create(
        drivername="postgresql+psycopg2",
        username=os.getenv("POSTGRES_USER", "postgres"),
        password=os.getenv("POSTGRES_PASSWORD", "postgres"),
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        database=os.getenv("POSTGRES_DB", "nyc_dw"),
    )
    return create_engine(url, pool_pre_ping=True)


def run_query(
    sql_str: str,
    params: dict[str, Any] | None = None,
    expanding_params: tuple[str, ...] = (),
) -> pd.DataFrame:
    """Exécute une requête SQL paramétrée et retourne un DataFrame pandas.

    Les paramètres listés dans ``expanding_params`` (pour les clauses ``IN``)
    sont convertis en listes afin d'être compatibles avec SQLAlchemy 2.x.
    """
    stmt = text(sql_str)
    for name in expanding_params:
        stmt = stmt.bindparams(bindparam(name, expanding=True))

    bound_params: dict[str, Any] = {}
    if params:
        for key, value in params.items():
            if key in expanding_params:
                bound_params[key] = list(value)
            else:
                bound_params[key] = value

    engine = get_engine()
    with engine.connect() as conn:
        return pd.read_sql(stmt, conn, params=bound_params or None)


def to_numeric_cols(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """Convertit les colonnes PostgreSQL NUMERIC/Decimal en float pandas."""
    out = df.copy()
    for col in cols:
        if col in out.columns:
            out[col] = pd.to_numeric(out[col], errors="coerce").fillna(0.0)
    return out