"""Tests des requêtes, leurs paramètres et leur exécution quand la base répond.

Les tests d'exécution sont sautés quand le Data Warehouse est injoignable
(par exemple sur une machine où ``docker compose up -d`` n'a pas été lancé).
"""
import re

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError

from dashboard import queries
from dashboard.db import database_url

BIND = re.compile(r"(?<![:\w]):(\w+)")
"""Paramètre nommé de SQLAlchemy, par exemple :first_day (pas ::int)."""

QUERIES = {name: value for name, value in vars(queries).items()
           if name.isupper() and isinstance(value, str)}


def test_period_bounds_cover_whole_months():
    params = queries.Period(202511, 202610).params
    assert params == {"first_month": 202511, "last_month": 202610,
                      "first_day": 20251101, "last_day": 20261031}


@pytest.mark.parametrize("name", sorted(QUERIES))
def test_queries_only_use_period_parameters(name):
    used = set(BIND.findall(QUERIES[name]))
    assert used <= set(queries.Period(202601, 202601).params)


def test_every_validation_rule_has_a_label():
    assert len(queries.RULE_LABELS) == 16
    assert all(label for label in queries.RULE_LABELS.values())


@pytest.fixture(scope="module")
def warehouse():
    """Connexion au Data Warehouse, ou test sauté s'il ne répond pas."""
    engine = create_engine(database_url(),
                           connect_args={"connect_timeout": 3})
    try:
        with engine.connect() as connection:
            months = connection.execute(
                text(queries.AVAILABLE_MONTHS)).scalars().all()
    except OperationalError:
        pytest.skip("Data Warehouse injoignable")
    if not months:
        pytest.skip("Data Warehouse vide")
    with engine.connect() as connection:
        yield connection, queries.Period(months[0], months[-1])
    engine.dispose()


@pytest.mark.parametrize("name", sorted(QUERIES))
def test_queries_run_on_the_warehouse(warehouse, name):
    connection, period = warehouse
    rows = connection.execute(text(QUERIES[name]), period.params).all()
    assert rows


def test_aggregates_agree_with_the_load_log(warehouse):
    connection, period = warehouse
    kpis = connection.execute(text(queries.KPIS),
                              period.params).mappings().one()
    loads = connection.execute(text(queries.LOADS),
                               period.params).mappings().all()
    assert kpis["trips"] == sum(load["rows_loaded"] for load in loads)
