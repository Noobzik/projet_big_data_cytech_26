"""Tests unitaires du module dataviz_exercice4/queries.py."""

from datetime import date
from decimal import Decimal

import numpy as np
import pandas as pd
import pytest

import queries

DEFAULT_FILTERS = (
    20260501,
    20260831,
    ("Manhattan", "Queens"),
    ("Credit card", "Cash"),
    ("Standard rate",),
)


def _install_mock_runner(monkeypatch, responses):
    """Remplace queries.run_query et enregistre tous les appels effectués."""
    calls = []
    queue = list(responses)

    def fake_run_query(sql_str, params=None, expanding_params=()):
        calls.append(
            {
                "sql": sql_str,
                "params": params,
                "expanding_params": expanding_params,
            }
        )
        return queue.pop(0)

    monkeypatch.setattr(queries, "run_query", fake_run_query)
    return calls


def _assert_filters_bound(call):
    """Vérifie la liaison correcte des 5 filtres sans interpolation dans le SQL."""
    assert call["expanding_params"] == queries.FILTER_EXPANDING
    assert call["params"] == {
        "start_key": 20260501,
        "end_key": 20260831,
        "boroughs": ("Manhattan", "Queens"),
        "payments": ("Credit card", "Cash"),
        "ratecodes": ("Standard rate",),
    }
    assert ":start_key" in call["sql"]
    assert ":end_key" in call["sql"]
    assert "Manhattan" not in call["sql"]
    assert "Credit card" not in call["sql"]


def test_load_metadata_returns_expected_structure(monkeypatch):
    """Vérifie le format retourné par load_metadata."""
    calls = _install_mock_runner(
        monkeypatch,
        [
            pd.DataFrame(
                [
                    {
                        "min_date": date(2026, 5, 1),
                        "max_date": date(2026, 8, 31),
                        "total_rows": np.int64(1500),
                    }
                ]
            ),
            pd.DataFrame({"borough_name": ["Manhattan", "Queens"]}),
            pd.DataFrame({"payment_type_name": ["Credit card", "Cash"]}),
            pd.DataFrame({"ratecode_name": ["Standard rate", "JFK"]}),
        ],
    )

    meta = queries.load_metadata()

    assert len(calls) == 4
    assert meta["min_date"] == date(2026, 5, 1)
    assert meta["max_date"] == date(2026, 8, 31)
    assert meta["total_rows"] == 1500
    assert isinstance(meta["total_rows"], int)
    assert meta["boroughs"] == ["Manhattan", "Queens"]
    assert meta["payments"] == ["Credit card", "Cash"]
    assert meta["ratecodes"] == ["Standard rate", "JFK"]


def test_load_kpis_converts_decimals_and_binds_filters(monkeypatch):
    """Vérifie le retour en Series numérique et le paramétrage SQL de load_kpis."""
    calls = _install_mock_runner(
        monkeypatch,
        [
            pd.DataFrame(
                [
                    {
                        "total_trips": 1000,
                        "total_revenue": Decimal("25430.50"),
                        "avg_total": Decimal("25.43"),
                        "avg_distance": Decimal("3.10"),
                        "avg_duration": Decimal("14.50"),
                        "avg_speed_mph": Decimal("12.80"),
                        "avg_passengers": Decimal("1.35"),
                        "avg_tip_pct_card": Decimal("18.50"),
                    }
                ]
            )
        ],
    )

    kpis = queries.load_kpis(*DEFAULT_FILTERS)

    assert len(calls) == 1
    _assert_filters_bound(calls[0])
    assert isinstance(kpis, pd.Series)
    assert kpis["total_trips"] == 1000
    assert kpis["total_revenue"] == pytest.approx(25430.50)
    assert kpis["avg_tip_pct_card"] == pytest.approx(18.50)


def test_load_daily_trend_parses_dates_and_handles_empty(monkeypatch):
    """Vérifie la conversion datetime de full_date et la tolérance aux résultats vides."""
    calls = _install_mock_runner(
        monkeypatch,
        [
            pd.DataFrame(
                [
                    {
                        "full_date": date(2026, 5, 1),
                        "is_weekend": False,
                        "nb_courses": 500,
                        "chiffre_affaires": Decimal("12500.00"),
                        "prix_moyen": Decimal("25.00"),
                    }
                ]
            )
        ],
    )

    df = queries.load_daily_trend(*DEFAULT_FILTERS)

    _assert_filters_bound(calls[0])
    assert pd.api.types.is_datetime64_any_dtype(df["full_date"])
    assert df.loc[0, "chiffre_affaires"] == pytest.approx(12500.0)

    # Cas vide (avec changement de filtre pour ne pas relire le cache)
    empty_filters = (20260601, 20260602, *DEFAULT_FILTERS[2:])
    _install_mock_runner(
        monkeypatch,
        [
            pd.DataFrame(
                columns=[
                    "full_date",
                    "is_weekend",
                    "nb_courses",
                    "chiffre_affaires",
                    "prix_moyen",
                ]
            )
        ],
    )
    empty_df = queries.load_daily_trend(*empty_filters)
    assert empty_df.empty


def test_load_monthly_trend_uses_calendar_snowflake(monkeypatch):
    """Vérifie les jointures calendrier et la conversion numérique."""
    calls = _install_mock_runner(
        monkeypatch,
        [
            pd.DataFrame(
                [
                    {
                        "year_id": 2026,
                        "quarter_label": "T2",
                        "month_key": 202605,
                        "month_name": "Mai",
                        "nb_courses": 1000,
                        "chiffre_affaires": Decimal("25430.50"),
                        "prix_moyen": Decimal("25.43"),
                    }
                ]
            )
        ],
    )

    df = queries.load_monthly_trend(*DEFAULT_FILTERS)

    _assert_filters_bound(calls[0])
    assert "dim_month" in calls[0]["sql"]
    assert "dim_quarter" in calls[0]["sql"]
    assert "dim_year" in calls[0]["sql"]
    assert df.loc[0, "chiffre_affaires"] == pytest.approx(25430.50)


def test_load_time_patterns_and_geo_queries(monkeypatch):
    """Vérifie load_time_patterns, load_geo_zones, load_od_matrix et load_top_routes."""
    calls = _install_mock_runner(
        monkeypatch,
        [
            pd.DataFrame(
                [
                    {
                        "day_of_week": 1,
                        "day_name": "Lundi",
                        "is_weekend": False,
                        "hour_of_day": 8,
                        "period_name": "Matin",
                        "nb_courses": 200,
                        "chiffre_affaires": Decimal("4000.00"),
                        "distance_totale": Decimal("500.00"),
                        "duree_totale": Decimal("2400.00"),
                    }
                ]
            ),
            pd.DataFrame(
                [
                    {
                        "zone_name": "Midtown Center",
                        "borough_name": "Manhattan",
                        "service_zone_name": "Yellow Zone",
                        "nb_courses": 300,
                        "chiffre_affaires": Decimal("7200.00"),
                        "distance_totale": Decimal("800.00"),
                        "duree_totale": Decimal("3900.00"),
                    }
                ]
            ),
            pd.DataFrame(
                [
                    {
                        "pu_borough": "Manhattan",
                        "do_borough": "Queens",
                        "nb_courses": 120,
                        "prix_moyen": Decimal("48.50"),
                    }
                ]
            ),
            pd.DataFrame(
                [
                    {
                        "depart": "Midtown Center (Manhattan)",
                        "arrivee": "JFK Airport (Queens)",
                        "nb_courses": 80,
                        "prix_moyen": Decimal("72.30"),
                        "distance_moyenne": Decimal("17.40"),
                        "duree_moyenne": Decimal("46.2"),
                    }
                ]
            ),
        ],
    )

    time_df = queries.load_time_patterns(*DEFAULT_FILTERS)
    zones_df = queries.load_geo_zones(*DEFAULT_FILTERS)
    od_df = queries.load_od_matrix(*DEFAULT_FILTERS)
    routes_df = queries.load_top_routes(*DEFAULT_FILTERS)

    assert len(calls) == 4
    for call in calls:
        _assert_filters_bound(call)

    assert "dim_day_period" in calls[0]["sql"]
    assert "dim_service_zone" in calls[1]["sql"]
    assert "z_do" in calls[2]["sql"] and "b_do" in calls[2]["sql"]
    assert "LIMIT 20" in calls[3]["sql"]

    assert time_df.loc[0, "distance_totale"] == pytest.approx(500.0)
    assert zones_df.loc[0, "chiffre_affaires"] == pytest.approx(7200.0)
    assert od_df.loc[0, "prix_moyen"] == pytest.approx(48.5)
    assert routes_df.loc[0, "duree_moyenne"] == pytest.approx(46.2)


def test_load_business_breakdowns_returns_four_objects(monkeypatch):
    """Vérifie le quadruplet retourné par load_business_breakdowns."""
    calls = _install_mock_runner(
        monkeypatch,
        [
            pd.DataFrame(
                [
                    {
                        "payment_type_name": "Credit card",
                        "nb_courses": 800,
                        "chiffre_affaires": Decimal("20000.00"),
                        "total_pourboires": Decimal("3200.00"),
                        "nb_avec_pourboire": 760,
                    }
                ]
            ),
            pd.DataFrame(
                [
                    {
                        "ratecode_name": "Standard rate",
                        "nb_courses": 900,
                        "chiffre_affaires": Decimal("18000.00"),
                        "distance_totale": Decimal("2200.00"),
                        "duree_totale": Decimal("10800.00"),
                    }
                ]
            ),
            pd.DataFrame(
                [
                    {
                        "passenger_count": 1,
                        "nb_courses": 750,
                        "prix_moyen": Decimal("24.00"),
                    }
                ]
            ),
            pd.DataFrame(
                [
                    {
                        "fare_amount": Decimal("16.50"),
                        "tip_amount": Decimal("3.10"),
                        "congestion_surcharge": Decimal("2.20"),
                        "tolls_amount": Decimal("0.50"),
                        "extra": Decimal("1.10"),
                        "improvement_surcharge": Decimal("1.00"),
                        "mta_tax": Decimal("0.50"),
                        "airport_fee": Decimal("0.15"),
                        "cbd_congestion_fee": Decimal("0.38"),
                    }
                ]
            ),
        ],
    )

    pay_df, rate_df, pass_df, comp_series = queries.load_business_breakdowns(
        *DEFAULT_FILTERS
    )

    assert len(calls) == 4
    for call in calls:
        _assert_filters_bound(call)

    assert isinstance(comp_series, pd.Series)
    assert pay_df.loc[0, "total_pourboires"] == pytest.approx(3200.0)
    assert rate_df.loc[0, "distance_totale"] == pytest.approx(2200.0)
    assert pass_df.loc[0, "prix_moyen"] == pytest.approx(24.0)
    assert comp_series["fare_amount"] == pytest.approx(16.5)
    assert comp_series["cbd_congestion_fee"] == pytest.approx(0.38)


def test_load_quality_and_ops_returns_three_objects(monkeypatch):
    """Vérifie le triplet retourné par load_quality_and_ops."""
    calls = _install_mock_runner(
        monkeypatch,
        [
            pd.DataFrame(
                [
                    {
                        "nb_total": 1000,
                        "nb_ecart_total": 12,
                        "nb_vitesse_gt_60": 3,
                        "nb_vitesse_lt_1": 15,
                        "nb_zone_inconnue": 8,
                        "nb_intra_zone": 40,
                        "nb_jfk_sans_fee": 2,
                        "nb_cb_total": 800,
                        "nb_cb_tip": 760,
                        "nb_cash_total": 200,
                        "nb_cash_tip": 0,
                    }
                ]
            ),
            pd.DataFrame(
                [
                    {
                        "vendor_short_name": "VTS/Curb",
                        "vendor_name": "VeriFone Inc. / Curb Mobility, LLC",
                        "nb_courses": 700,
                        "prix_moyen": Decimal("25.80"),
                        "distance_moyenne": Decimal("3.20"),
                    }
                ]
            ),
            pd.DataFrame(
                [
                    {
                        "flag_code": "N",
                        "flag_label": "Course transmise en temps réel",
                        "nb_courses": 990,
                    }
                ]
            ),
        ],
    )

    quality_row, vendor_df, flag_df = queries.load_quality_and_ops(*DEFAULT_FILTERS)

    assert len(calls) == 3
    for call in calls:
        _assert_filters_bound(call)

    assert isinstance(quality_row, pd.Series)
    assert quality_row["nb_total"] == 1000
    assert quality_row["nb_cb_tip"] == 760
    assert vendor_df.loc[0, "prix_moyen"] == pytest.approx(25.8)
    assert flag_df.loc[0, "nb_courses"] == 990


def test_load_kpis_caches_repeated_identical_calls(monkeypatch):
    """Vérifie que deux appels identiques ne déclenchent qu'une seule requête SQL."""
    df = pd.DataFrame(
        [
            {
                "total_trips": 100,
                "total_revenue": Decimal("2000.00"),
                "avg_total": Decimal("20.00"),
                "avg_distance": Decimal("2.50"),
                "avg_duration": Decimal("12.00"),
                "avg_speed_mph": Decimal("12.50"),
                "avg_passengers": Decimal("1.20"),
                "avg_tip_pct_card": Decimal("17.00"),
            }
        ]
    )
    calls = _install_mock_runner(monkeypatch, [df, df])

    first = queries.load_kpis(*DEFAULT_FILTERS)
    second = queries.load_kpis(*DEFAULT_FILTERS)
    assert len(calls) == 1
    assert first.equals(second)

    queries.load_kpis(20260601, *DEFAULT_FILTERS[1:])
    assert len(calls) == 2