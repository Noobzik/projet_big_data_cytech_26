"""Tests des contrôles de qualité."""
import pytest

from nyc_pipeline.quality import check_month, kept_ratio

# Chiffres réels de janvier 2025 (exercice 2)
JANUARY = {"month": "2025-01", "raw_rows": 3_475_226,
           "clean_rows": 3_252_648, "fact_rows": 3_252_648}


def metrics(**changes):
    return {**JANUARY, **changes}


def test_real_month_is_ok():
    assert check_month(JANUARY) == []


def test_kept_ratio():
    assert kept_ratio(JANUARY) == pytest.approx(0.9360, abs=1e-4)
    assert kept_ratio(metrics(raw_rows=0)) == 0.0


@pytest.mark.parametrize("field", ["raw_rows", "clean_rows", "fact_rows"])
def test_empty_step_is_reported(field):
    problems = check_month(metrics(**{field: 0}))
    assert len(problems) == 1


def test_too_many_rejections():
    problems = check_month(metrics(clean_rows=2_000_000,
                                   fact_rows=2_000_000))
    assert any("gardées" in p for p in problems)


def test_clean_bigger_than_raw():
    problems = check_month(metrics(raw_rows=1_000))
    assert any("plus de lignes que nyc_raw" in p for p in problems)


def test_duplicates_in_fact_trip():
    problems = check_month(metrics(fact_rows=2 * JANUARY["clean_rows"]))
    assert any("doublons" in p for p in problems)


def test_incomplete_fact_trip():
    problems = check_month(metrics(fact_rows=3_000_000))
    assert any("incomplet" in p for p in problems)


def test_few_zero_distance_rows_tolerated():
    # Branch2 écarte les distances arrondies à 0,00 : petit écart permis
    assert check_month(metrics(fact_rows=JANUARY["clean_rows"] - 50)) == []
