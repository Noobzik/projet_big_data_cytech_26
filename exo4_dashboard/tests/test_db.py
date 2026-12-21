"""Tests unitaires du module dataviz_exercice4/db.py."""

from decimal import Decimal
from unittest.mock import MagicMock

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import create_engine, text

import db

PG_ENV_VARS = (
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "POSTGRES_HOST",
    "POSTGRES_PORT",
    "POSTGRES_DB",
)


def test_get_engine_uses_default_values(monkeypatch):
    """Vérifie l'URL par défaut alignée sur docker-compose.yml."""
    for var in PG_ENV_VARS:
        monkeypatch.delenv(var, raising=False)

    engine = db.get_engine()
    try:
        assert engine.url.drivername == "postgresql+psycopg2"
        assert engine.url.username == "postgres"
        assert engine.url.password == "postgres"
        assert engine.url.host == "localhost"
        assert engine.url.port == 5432
        assert engine.url.database == "nyc_dw"
    finally:
        engine.dispose()


def test_get_engine_reads_environment_variables(monkeypatch):
    """Vérifie la surcharge de connexion via les variables d'environnement."""
    monkeypatch.setenv("POSTGRES_USER", "analyst")
    monkeypatch.setenv("POSTGRES_PASSWORD", "secret")
    monkeypatch.setenv("POSTGRES_HOST", "db.internal")
    monkeypatch.setenv("POSTGRES_PORT", "5433")
    monkeypatch.setenv("POSTGRES_DB", "taxi_prod")

    engine = db.get_engine()
    try:
        assert engine.url.username == "analyst"
        assert engine.url.password == "secret"
        assert engine.url.host == "db.internal"
        assert engine.url.port == 5433
        assert engine.url.database == "taxi_prod"
    finally:
        engine.dispose()


def test_get_engine_passes_pool_pre_ping(monkeypatch):
    """Vérifie que pool_pre_ping=True est transmis à create_engine."""
    create_engine_mock = MagicMock(return_value=MagicMock())
    monkeypatch.setattr(db, "create_engine", create_engine_mock)

    db.get_engine()

    assert create_engine_mock.call_count == 1
    assert create_engine_mock.call_args.kwargs.get("pool_pre_ping") is True


def test_get_engine_invalid_port_raises(monkeypatch):
    """Vérifie qu'un port non numérique lève une ValueError."""
    monkeypatch.setenv("POSTGRES_PORT", "abc")

    with pytest.raises(ValueError):
        db.get_engine()


def test_run_query_executes_expanding_params_on_sqlite(monkeypatch):
    """Vérifie l'exécution réelle d'une clause IN paramétrée sur SQLite en mémoire."""
    engine = create_engine("sqlite:///:memory:")
    try:
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE trips (id INTEGER, borough TEXT)"))
            conn.execute(
                text(
                    "INSERT INTO trips (id, borough) "
                    "VALUES (1, 'Manhattan'), (2, 'Queens'), (3, 'Bronx')"
                )
            )

        monkeypatch.setattr(db, "get_engine", lambda: engine)
        df = db.run_query(
            "SELECT id, borough FROM trips WHERE borough IN :boroughs ORDER BY id",
            params={"boroughs": ("Manhattan", "Bronx")},
            expanding_params=("boroughs",),
        )

        assert df["id"].tolist() == [1, 3]
        assert df["borough"].tolist() == ["Manhattan", "Bronx"]
    finally:
        engine.dispose()


def test_run_query_without_params_on_sqlite(monkeypatch):
    """Vérifie l'exécution d'une requête simple sans paramètres."""
    engine = create_engine("sqlite:///:memory:")
    try:
        monkeypatch.setattr(db, "get_engine", lambda: engine)
        df_none = db.run_query("SELECT 42 AS answer", params=None)
        df_empty = db.run_query("SELECT 7 AS answer", params={})

        assert int(df_none.loc[0, "answer"]) == 42
        assert int(df_empty.loc[0, "answer"]) == 7
    finally:
        engine.dispose()


def test_run_query_converts_expanding_params_to_list(monkeypatch):
    """Vérifie la conversion des tuples en listes et la liaison expanding=True."""
    mock_conn = MagicMock()
    mock_engine = MagicMock()
    mock_engine.connect.return_value.__enter__.return_value = mock_conn
    read_sql_mock = MagicMock(return_value=pd.DataFrame({"ok": [1]}))

    monkeypatch.setattr(db, "get_engine", lambda: mock_engine)
    monkeypatch.setattr(db.pd, "read_sql", read_sql_mock)

    result = db.run_query(
        "SELECT 1 WHERE start_key = :start_key AND b IN :boroughs",
        params={"start_key": 20260501, "boroughs": ("Manhattan", "Queens")},
        expanding_params=("boroughs",),
    )

    assert result["ok"].tolist() == [1]
    stmt, conn = read_sql_mock.call_args.args
    passed_params = read_sql_mock.call_args.kwargs["params"]
    assert conn is mock_conn
    assert isinstance(passed_params["boroughs"], list)
    assert passed_params == {
        "start_key": 20260501,
        "boroughs": ["Manhattan", "Queens"],
    }
    assert stmt._bindparams["boroughs"].expanding is True


def test_run_query_passes_none_when_params_empty(monkeypatch):
    """Vérifie qu'un dictionnaire vide est transmis en params=None à pd.read_sql."""
    mock_conn = MagicMock()
    mock_engine = MagicMock()
    mock_engine.connect.return_value.__enter__.return_value = mock_conn
    read_sql_mock = MagicMock(return_value=pd.DataFrame())

    monkeypatch.setattr(db, "get_engine", lambda: mock_engine)
    monkeypatch.setattr(db.pd, "read_sql", read_sql_mock)

    db.run_query("SELECT 1", params={})

    assert read_sql_mock.call_args.kwargs["params"] is None


def test_to_numeric_cols_converts_decimals_and_preserves_input():
    """Vérifie la conversion Decimal/str/invalide -> float sans muter la source."""
    raw = pd.DataFrame(
        {
            "montant": [Decimal("12.50"), "3.25", "invalide", None],
            "zone": ["Midtown", "JFK", "SoHo", "Harlem"],
        }
    )

    cleaned = db.to_numeric_cols(raw, ["montant", "colonne_absente"])

    assert pd.api.types.is_float_dtype(cleaned["montant"])
    assert cleaned["montant"].tolist() == pytest.approx([12.5, 3.25, 0.0, 0.0])
    assert cleaned["zone"].tolist() == raw["zone"].tolist()
    assert isinstance(raw.loc[0, "montant"], Decimal)


def test_to_numeric_cols_handles_empty_dataframe():
    """Vérifie le comportement sur un DataFrame vide."""
    empty = pd.DataFrame(columns=["total_amount", "zone_name"])

    cleaned = db.to_numeric_cols(empty, ["total_amount"])

    assert cleaned.empty
    assert list(cleaned.columns) == ["total_amount", "zone_name"]


def test_to_numeric_cols_replaces_nan_with_zero():
    """Vérifie que np.nan est bien remplacé par 0.0."""
    df = pd.DataFrame({"fare": [10.0, np.nan, 5.5]})

    cleaned = db.to_numeric_cols(df, ["fare"])

    assert cleaned["fare"].tolist() == pytest.approx([10.0, 0.0, 5.5])