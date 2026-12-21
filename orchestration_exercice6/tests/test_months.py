"""Tests du choix des mois à traiter."""
from datetime import date

import pytest

from nyc_pipeline.months import (month_bounds, resolve_months, shift_month,
                                 source_url, validate_month)


@pytest.mark.parametrize("month", ["2025-01", "2025-12", "2026-10"])
def test_validate_month_accepts_valid(month):
    assert validate_month(month) == month


@pytest.mark.parametrize("month", ["2025-13", "2025-00", "2025-1", "25-01",
                                   "2025/01", "", None, 202501])
def test_validate_month_rejects_invalid(month):
    with pytest.raises(ValueError):
        validate_month(month)


def test_shift_month_same_year():
    assert shift_month(date(2025, 3, 15), 2) == "2025-01"


def test_shift_month_crosses_year():
    assert shift_month(date(2025, 2, 15), 2) == "2024-12"
    assert shift_month(date(2025, 1, 1), 13) == "2023-12"


def test_shift_month_zero():
    assert shift_month(date(2025, 7, 31), 0) == "2025-07"


def test_shift_month_negative_refused():
    with pytest.raises(ValueError):
        shift_month(date(2025, 7, 31), -1)


def test_resolve_months_from_schedule():
    assert resolve_months([], date(2025, 3, 15), 2) == ["2025-01"]
    assert resolve_months(None, date(2025, 3, 15), 2) == ["2025-01"]


def test_resolve_months_manual_sorted_unique():
    requested = ["2025-02", " 2025-01", "2025-02"]
    assert resolve_months(requested, date(2026, 1, 1), 2) == [
        "2025-01", "2025-02"]


def test_resolve_months_manual_invalid():
    with pytest.raises(ValueError):
        resolve_months(["2025-1"], date(2026, 1, 1), 2)


def test_source_url_matches_exercice1():
    assert source_url("2025-01") == (
        "https://d37ci6vzurychx.cloudfront.net/trip-data/"
        "yellow_tripdata_2025-01.parquet")


def test_month_bounds_matches_branch2():
    assert month_bounds("2025-02") == (20250201, 20250231)
