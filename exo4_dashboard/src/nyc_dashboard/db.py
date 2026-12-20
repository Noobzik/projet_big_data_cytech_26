"""Read-only access to the data warehouse."""

import pandas as pd
from sqlalchemy import create_engine, text

from nyc_dashboard import config


def make_engine(url=None):
    """Create the SQLAlchemy engine of the data warehouse.

    Parameters
    ----------
    url : str, optional
        Database URL; ``config.database_url()`` by default.

    Returns
    -------
    sqlalchemy.engine.Engine
        Engine with a small connection pool, checked before each use.
    """
    return create_engine(url or config.database_url(), pool_size=2, pool_pre_ping=True)


def run_query(engine, sql, params=None):
    """Run a SELECT query and return its rows.

    Parameters
    ----------
    engine : sqlalchemy.engine.Engine
        Engine created by ``make_engine``.
    sql : str
        Query, with ``:name`` placeholders for its parameters.
    params : dict, optional
        Values of the placeholders.

    Returns
    -------
    pandas.DataFrame
        One row per result row.
    """
    with engine.connect() as connection:
        return pd.read_sql_query(text(sql), connection, params=params or {})
