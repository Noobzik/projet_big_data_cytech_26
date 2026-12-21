"""Tests unitaires et tests UI headless du module dataviz_exercice4/app.py."""

from datetime import date
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

import app
import queries

APP_PATH = Path(__file__).resolve().parent.parent / "app.py"


def _sample_payloads():
    """Jeu de données minimal cohérent pour exécuter les 4 onglets du dashboard."""
    meta = {
        "min_date": date(2026, 5, 1),
        "max_date": date(2026, 5, 2),
        "total_rows": 1000,
        "boroughs": ["Manhattan", "Queens"],
        "payments": ["Credit card", "Cash"],
        "ratecodes": ["Standard rate", "JFK"],
    }
    kpis = pd.Series(
        {
            "total_trips": 1000.0,
            "total_revenue": 25430.2,
            "avg_total": 25.43,
            "avg_distance": 3.1,
            "avg_duration": 14.5,
            "avg_speed_mph": 12.8,
            "avg_passengers": 1.35,
            "avg_tip_pct_card": 18.5,
        }
    )
    daily_df = pd.DataFrame(
        [
            {
                "full_date": pd.Timestamp("2026-05-01"),
                "is_weekend": False,
                "nb_courses": 550.0,
                "chiffre_affaires": 14000.0,
                "prix_moyen": 25.45,
            },
            {
                "full_date": pd.Timestamp("2026-05-02"),
                "is_weekend": True,
                "nb_courses": 450.0,
                "chiffre_affaires": 11430.2,
                "prix_moyen": 25.40,
            },
        ]
    )
    monthly_df = pd.DataFrame(
        [
            {
                "year_id": 2026.0,
                "quarter_label": "T2",
                "month_key": 202605.0,
                "month_name": "Mai",
                "nb_courses": 1000.0,
                "chiffre_affaires": 25430.2,
                "prix_moyen": 25.43,
            }
        ]
    )
    time_df = pd.DataFrame(
        [
            {
                "day_of_week": 5.0,
                "day_name": "Vendredi",
                "is_weekend": False,
                "hour_of_day": 8.0,
                "period_name": "Matin",
                "nb_courses": 550.0,
                "chiffre_affaires": 14000.0,
                "distance_totale": 1700.0,
                "duree_totale": 8000.0,
            },
            {
                "day_of_week": 6.0,
                "day_name": "Samedi",
                "is_weekend": True,
                "hour_of_day": 21.0,
                "period_name": "Soir",
                "nb_courses": 450.0,
                "chiffre_affaires": 11430.2,
                "distance_totale": 1400.0,
                "duree_totale": 6500.0,
            },
        ]
    )
    zones_df = pd.DataFrame(
        [
            {
                "zone_name": "Midtown Center",
                "borough_name": "Manhattan",
                "service_zone_name": "Yellow Zone",
                "nb_courses": 650.0,
                "chiffre_affaires": 15000.0,
                "distance_totale": 1600.0,
                "duree_totale": 8200.0,
            },
            {
                "zone_name": "JFK Airport",
                "borough_name": "Queens",
                "service_zone_name": "Airports",
                "nb_courses": 350.0,
                "chiffre_affaires": 10430.2,
                "distance_totale": 1500.0,
                "duree_totale": 6300.0,
            },
        ]
    )
    od_df = pd.DataFrame(
        [
            {
                "pu_borough": "Manhattan",
                "do_borough": "Manhattan",
                "nb_courses": 500.0,
                "prix_moyen": 19.5,
            },
            {
                "pu_borough": "Queens",
                "do_borough": "Manhattan",
                "nb_courses": 350.0,
                "prix_moyen": 62.0,
            },
        ]
    )
    routes_df = pd.DataFrame(
        [
            {
                "depart": "Midtown Center (Manhattan)",
                "arrivee": "JFK Airport (Queens)",
                "nb_courses": 150.0,
                "prix_moyen": 72.5,
                "distance_moyenne": 17.2,
                "duree_moyenne": 45.0,
            }
        ]
    )
    pay_df = pd.DataFrame(
        [
            {
                "payment_type_name": "Credit card",
                "nb_courses": 800.0,
                "chiffre_affaires": 20800.0,
                "total_pourboires": 3100.0,
                "nb_avec_pourboire": 760.0,
            },
            {
                "payment_type_name": "Cash",
                "nb_courses": 200.0,
                "chiffre_affaires": 4630.2,
                "total_pourboires": 0.0,
                "nb_avec_pourboire": 0.0,
            },
        ]
    )
    rate_df = pd.DataFrame(
        [
            {
                "ratecode_name": "Standard rate",
                "nb_courses": 850.0,
                "chiffre_affaires": 15430.2,
                "distance_totale": 1800.0,
                "duree_totale": 9200.0,
            },
            {
                "ratecode_name": "JFK",
                "nb_courses": 150.0,
                "chiffre_affaires": 10000.0,
                "distance_totale": 2500.0,
                "duree_totale": 5300.0,
            },
        ]
    )
    pass_df = pd.DataFrame(
        [
            {"passenger_count": 1.0, "nb_courses": 750.0, "prix_moyen": 24.8},
            {"passenger_count": 2.0, "nb_courses": 250.0, "prix_moyen": 27.3},
        ]
    )
    comp_series = pd.Series(
        {
            "fare_amount": 16.5,
            "tip_amount": 3.1,
            "congestion_surcharge": 2.2,
            "tolls_amount": 0.5,
            "extra": 1.1,
            "improvement_surcharge": 1.0,
            "mta_tax": 0.5,
            "airport_fee": 0.15,
            "cbd_congestion_fee": 0.38,
        }
    )
    quality_row = pd.Series(
        {
            "nb_total": 1000.0,
            "nb_ecart_total": 10.0,
            "nb_vitesse_gt_60": 2.0,
            "nb_vitesse_lt_1": 15.0,
            "nb_zone_inconnue": 5.0,
            "nb_intra_zone": 40.0,
            "nb_jfk_sans_fee": 1.0,
            "nb_cb_total": 800.0,
            "nb_cb_tip": 760.0,
            "nb_cash_total": 200.0,
            "nb_cash_tip": 0.0,
        }
    )
    vendor_df = pd.DataFrame(
        [
            {
                "vendor_short_name": "VTS/Curb",
                "vendor_name": "VeriFone Inc. / Curb Mobility, LLC",
                "nb_courses": 700.0,
                "prix_moyen": 25.8,
                "distance_moyenne": 3.2,
            }
        ]
    )
    flag_df = pd.DataFrame(
        [
            {
                "flag_code": "N",
                "flag_label": "Course transmise en temps réel",
                "nb_courses": 990.0,
            }
        ]
    )

    return {
        "meta": meta,
        "kpis": kpis,
        "daily_df": daily_df,
        "monthly_df": monthly_df,
        "time_df": time_df,
        "zones_df": zones_df,
        "od_df": od_df,
        "routes_df": routes_df,
        "pay_df": pay_df,
        "rate_df": rate_df,
        "pass_df": pass_df,
        "comp_series": comp_series,
        "quality_row": quality_row,
        "vendor_df": vendor_df,
        "flag_df": flag_df,
    }


def _patch_queries(monkeypatch, data):
    """Branche les 10 fonctions de queries.py sur les données simulées."""
    monkeypatch.setattr(queries, "load_metadata", lambda: data["meta"])
    monkeypatch.setattr(queries, "load_kpis", lambda *_: data["kpis"])
    monkeypatch.setattr(queries, "load_daily_trend", lambda *_: data["daily_df"])
    monkeypatch.setattr(queries, "load_monthly_trend", lambda *_: data["monthly_df"])
    monkeypatch.setattr(queries, "load_time_patterns", lambda *_: data["time_df"])
    monkeypatch.setattr(queries, "load_geo_zones", lambda *_: data["zones_df"])
    monkeypatch.setattr(queries, "load_od_matrix", lambda *_: data["od_df"])
    monkeypatch.setattr(queries, "load_top_routes", lambda *_: data["routes_df"])
    monkeypatch.setattr(
        queries,
        "load_business_breakdowns",
        lambda *_: (
            data["pay_df"],
            data["rate_df"],
            data["pass_df"],
            data["comp_series"],
        ),
    )
    monkeypatch.setattr(
        queries,
        "load_quality_and_ops",
        lambda *_: (data["quality_row"], data["vendor_df"], data["flag_df"]),
    )


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0, "0"),
        (1000, "1 000"),
        (1234567, "1 234 567"),
        (1234.6, "1 235"),
    ],
)
def test_fmt_int(value, expected):
    """Vérifie le formatage entier avec séparateur d'espace."""
    assert app.fmt_int(value) == expected


@pytest.mark.parametrize(
    ("value", "decimals", "expected"),
    [
        (1500.4, 0, "$1 500"),
        (23.456, 2, "$23.46"),
        (12345.5, 1, "$12 345.5"),
    ],
)
def test_fmt_usd(value, decimals, expected):
    """Vérifie le formatage monétaire en dollars."""
    assert app.fmt_usd(value, decimals=decimals) == expected


def test_app_renders_dashboard_with_valid_data(monkeypatch):
    """Vérifie le rendu nominal complet (titre, 4 onglets et 16 métriques)."""
    _patch_queries(monkeypatch, _sample_payloads())

    at = AppTest.from_file(str(APP_PATH), default_timeout=10).run()

    assert not at.exception
    assert "NYC Yellow Taxi" in at.title[0].value
    assert len(at.tabs) == 4
    assert len(at.metric) == 16

    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Courses"] == "1 000"
    assert metrics["Revenu total"] == "$25 430"
    assert metrics["Prix moyen"] == "$25.43"
    assert metrics["Pourboire moyen (CB)"] == "18.5 %"
    assert metrics["CB avec pourboire > 0"] == "95.0 %"


def test_app_shows_error_when_db_unavailable(monkeypatch):
    """Vérifie l'affichage d'un bandeau d'erreur si PostgreSQL est inaccessible."""

    def boom():
        raise RuntimeError("connection refused")

    monkeypatch.setattr(queries, "load_metadata", boom)

    at = AppTest.from_file(str(APP_PATH), default_timeout=10).run()

    assert not at.exception
    assert len(at.error) == 1
    assert "Connexion PostgreSQL impossible" in at.error[0].value
    assert len(at.metric) == 0


def test_app_shows_warning_when_fact_trip_empty(monkeypatch):
    """Vérifie l'avertissement affiché lorsque fact_trip est vide."""
    data = _sample_payloads()
    data["meta"] = {
        "min_date": None,
        "max_date": None,
        "total_rows": 0,
        "boroughs": [],
        "payments": [],
        "ratecodes": [],
    }
    monkeypatch.setattr(queries, "load_metadata", lambda: data["meta"])

    at = AppTest.from_file(str(APP_PATH), default_timeout=10).run()

    assert not at.exception
    assert len(at.warning) == 1
    assert "fact_trip" in at.warning[0].value


def test_app_shows_info_when_filtered_trips_empty(monkeypatch):
    """Vérifie le message informatif lorsque les filtres retournent 0 course."""
    data = _sample_payloads()
    data["kpis"] = data["kpis"].copy()
    data["kpis"]["total_trips"] = 0.0
    _patch_queries(monkeypatch, data)

    at = AppTest.from_file(str(APP_PATH), default_timeout=10).run()

    assert not at.exception
    assert len(at.info) == 1
    assert "Aucune course" in at.info[0].value


def test_app_warns_when_payment_filter_cleared(monkeypatch):
    """Vérifie la gestion d'un filtre multiselect entièrement vidé."""
    _patch_queries(monkeypatch, _sample_payloads())

    at = AppTest.from_file(str(APP_PATH), default_timeout=10).run()
    at.sidebar.multiselect[1].set_value([]).run()

    assert not at.exception
    assert len(at.warning) == 1
    assert "Sélectionnez au moins" in at.warning[0].value


def test_app_shows_na_tip_when_credit_card_excluded(monkeypatch):
    """Vérifie que le pourboire CB passe à N/A si Credit card est désélectionné."""
    _patch_queries(monkeypatch, _sample_payloads())

    at = AppTest.from_file(str(APP_PATH), default_timeout=10).run()
    at.sidebar.multiselect[1].set_value(["Cash"]).run()

    assert not at.exception
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Pourboire moyen (CB)"] == "N/A"


def test_app_handles_zero_totals_and_empty_monthly_trend(monkeypatch):
    """Vérifie l'absence de division par zéro dans l'onglet qualité."""
    data = _sample_payloads()
    data["monthly_df"] = data["monthly_df"].iloc[0:0]
    data["quality_row"] = data["quality_row"].copy()
    data["quality_row"]["nb_total"] = 0.0
    data["quality_row"]["nb_cb_total"] = 0.0
    data["quality_row"]["nb_cash_total"] = 0.0
    _patch_queries(monkeypatch, data)

    at = AppTest.from_file(str(APP_PATH), default_timeout=10).run()

    assert not at.exception
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["CB avec pourboire > 0"] == "N/A"
    assert metrics["Cash avec pourboire > 0"] == "N/A"