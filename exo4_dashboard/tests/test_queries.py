"""Tests unitaires des requêtes et des paramètres du dashboard."""

import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from queries import QUERIES, filter_params, load_queries  # noqa: E402


def test_all_queries_present():
    assert set(QUERIES) == {
        "bounds", "boroughs", "kpis", "hourly", "geography", "daily", "payments"
    }


@pytest.mark.parametrize("name", ["kpis", "hourly", "geography", "daily", "payments"])
def test_common_filters(name):
    sql = QUERIES[name]
    assert "f.date_id BETWEEN %(date_debut)s AND %(date_fin)s" in sql
    assert "z.arrondissement_id = %(arrondissement_id)s" in sql
    assert "f.pu_location_id = z.location_id" in sql
    assert sql.endswith(";")


def test_postgres_cast_preserved():
    assert "::int" in QUERIES["hourly"]


def test_filter_params_inclusive():
    assert filter_params(date(2024, 1, 1), date(2024, 1, 31), 4) == {
        "date_debut": 20240101, "date_fin": 20240131, "arrondissement_id": 4
    }


def test_default_all_boroughs():
    assert filter_params(date(2024, 1, 1), date(2024, 1, 1))["arrondissement_id"] == 0


def test_reversed_dates():
    with pytest.raises(ValueError):
        filter_params(date(2024, 2, 1), date(2024, 1, 1))


def test_negative_borough():
    with pytest.raises(ValueError):
        filter_params(date(2024, 1, 1), date(2024, 1, 1), -1)


def test_duplicate_query_names(tmp_path):
    file = tmp_path / "queries.sql"
    file.write_text("-- name: a\nSELECT 1;\n-- name: a\nSELECT 2;\n")
    with pytest.raises(ValueError):
        load_queries(file)
