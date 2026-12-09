"""Tests du chargement de ``nyc_clean`` (source locale, sans RustFS)."""

import pandas as pd
import pytest

from taxi_fare.loader import (
    CONTRACT_COLUMNS,
    load_clean_trips,
    month_filter,
    parse_month,
)


def test_parse_month():
    assert parse_month("2025-01") == (2025, 1)


@pytest.mark.parametrize("month", ["2025-1", "2025-13", "janvier", ""])
def test_parse_month_invalide(month):
    with pytest.raises(ValueError):
        parse_month(month)


def test_month_filter_vide():
    assert month_filter([]) is None


def test_charge_tous_les_mois(local_clean):
    df = load_clean_trips(source=local_clean)
    assert len(df) == 40
    assert list(df.columns) == list(CONTRACT_COLUMNS)
    assert df["pickup_datetime"].is_monotonic_increasing


def test_filtre_par_mois(local_clean):
    df = load_clean_trips(["2024-12"], source=local_clean)
    assert len(df) == 10
    assert (df["pickup_datetime"].dt.month == 12).all()


def test_entiers_nullables(local_clean):
    df = load_clean_trips(source=local_clean)
    assert df["passenger_count"].dtype == pd.Int32Dtype()
    assert df["passenger_count"].isna().sum() == 8


def test_colonnes_choisies(local_clean):
    df = load_clean_trips(
        columns=["pickup_datetime", "total_amount"], source=local_clean
    )
    assert list(df.columns) == ["pickup_datetime", "total_amount"]


def test_echantillon_reproductible(local_clean):
    a = load_clean_trips(sample_fraction=0.5, seed=1, source=local_clean)
    b = load_clean_trips(sample_fraction=0.5, seed=1, source=local_clean)
    pd.testing.assert_frame_equal(a, b)
    assert 0 < len(a) < 40


@pytest.mark.parametrize("fraction", [0, -0.1, 1.5])
def test_echantillon_invalide(local_clean, fraction):
    with pytest.raises(ValueError):
        load_clean_trips(sample_fraction=fraction, source=local_clean)


def test_dossier_absent(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_clean_trips(source=tmp_path / "absent")
