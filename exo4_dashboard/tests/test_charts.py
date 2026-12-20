"""Tests des graphiques. Chaque spécification Vega-Lite doit être valide.

``to_dict()`` valide la spécification contre le schéma de Vega-Lite.
"""
import pandas as pd
import pytest

from dashboard import charts


def spec(chart):
    """Spécification complète d'un graphique, avec le style commun."""
    return charts.finish(chart).to_dict()


def marks(specification):
    """Types de marques d'une spécification, couches comprises."""
    if "layer" in specification:
        return [mark for layer in specification["layer"]
                for mark in marks(layer)]
    mark = specification.get("mark")
    return [mark["type"] if isinstance(mark, dict) else mark]


@pytest.fixture
def monthly():
    return pd.DataFrame({"month_id": [202512, 202511, 202601],
                         "trips": [4195416, 3721189, 3637707],
                         "average_total": [28.1, 27.6, 27.9]})


def test_daily_trips_is_one_blue_line_with_a_crosshair():
    data = pd.DataFrame({
        "full_date": pd.to_datetime(["2026-10-01", "2026-10-02"]),
        "trips": [150000, 160000], "total_amount": [4.2e6, 4.5e6]})
    specification = spec(charts.daily_trips(data))
    assert marks(specification) == ["line", "rule", "circle"]
    assert specification["layer"][0]["mark"]["color"] == charts.BLUE
    assert specification["config"]["locale"]["number"]["decimal"] == ","


def test_daily_trips_ticks_each_month_over_a_long_period():
    days = pd.date_range("2025-11-01", "2026-02-28", freq="D")
    data = pd.DataFrame({"full_date": days, "trips": 100000,
                         "total_amount": 3.0e6})
    axis = spec(charts.daily_trips(data))["layer"][0]["encoding"]["x"][
        "axis"]
    assert axis["tickCount"] == {"interval": "month", "step": 1}


def test_charts_fit_the_page_width_only():
    data = pd.DataFrame({"month_id": [202601], "trips": [3637707]})
    specification = spec(charts.monthly_columns(data, "trips", "Courses",
                                                ",d"))
    assert specification["autosize"] == {"type": "fit-x",
                                         "contains": "padding"}
    assert "datum.value == 0" in (
        specification["encoding"]["y"]["axis"]["labelExpr"])


def test_monthly_charts_keep_chronological_order(monthly):
    columns = spec(charts.monthly_columns(monthly, "trips", "Courses",
                                          ",d"))
    assert columns["encoding"]["x"]["sort"] == ["nov. 2025", "déc. 2025",
                                                "janv. 2026"]
    line = spec(charts.monthly_line(monthly, "average_total", "Prix moyen",
                                    "$,.2f"))
    assert line["encoding"]["y"]["scale"] == {"zero": False}


def test_heatmap_uses_a_single_hue_ramp():
    data = pd.DataFrame({"day": ["lun.", "dim."], "hour": [8, 23],
                         "trips_per_hour": [9000.0, 4000.0]})
    specification = spec(charts.week_hour_heatmap(data))
    assert specification["encoding"]["color"]["scale"]["range"] == (
        charts.SEQUENTIAL)


def test_speed_chart_has_one_vertical_axis_and_two_series():
    hours = [0, 8, 17, 23]
    data = pd.DataFrame({
        "hour": hours * 2,
        "day_type": ["Semaine"] * 4 + ["Week-end"] * 4,
        "speed_mph": [18.0, 11.0, 8.0, 15.0, 13.0, 17.0, 11.0, 14.0]})
    specification = spec(charts.speed_by_hour(data))
    assert "resolve" not in specification
    assert marks(specification).count("text") == 2
    # Les noms ne sont jamais posés en bout de courbe
    labels = [layer for layer in specification["layer"]
              if layer.get("mark", {}).get("type") == "text"]
    for layer in labels:
        assert "datum.hour === 8" in str(layer["transform"])


def test_ranked_bars_leave_room_for_the_value_labels():
    data = pd.DataFrame({"zone": ["JFK Airport (Queens)", "Midtown"],
                         "trips": [2000000, 1500000]})
    specification = spec(charts.ranked_bars(data, "zone", "trips",
                                            "Courses", ",d"))
    assert marks(specification) == ["bar", "text"]
    for layer in specification["layer"]:
        assert layer["encoding"]["x"]["scale"]["domain"] == [0, 2400000.0]


def test_rejection_heatmap_orders_rules_by_volume():
    data = pd.DataFrame({"month_id": [202511, 202511, 202512],
                         "rule": ["Montant négatif", "Durée nulle",
                                  "Durée nulle"],
                         "rows_rejected": [395887, 50000, 60000]})
    specification = spec(charts.rejection_heatmap(data))
    assert specification["encoding"]["y"]["sort"] == ["Montant négatif",
                                                      "Durée nulle"]
    assert specification["encoding"]["color"]["scale"]["type"] == "log"
