"""Every figure builds from the tables of dashboard.transform."""

from datetime import date

import pandas as pd

from dashboard import charts
from dashboard.warehouse import Filters


def test_figures_build():
    period = Filters(date(2026, 2, 2), date(2026, 2, 3))
    daily = pd.DataFrame({"day": pd.date_range(period.start, period.end),
                          "trips": [10, 20], "revenue": [100.0, 250.0],
                          "avg_total": [10.0, 12.5]})
    assert charts.trend(daily, "trips", "Trips", ",.0f").data

    grid = pd.DataFrame(0.0, index=["Mon", "Tue"], columns=range(24))
    assert charts.weekday_hour_heatmap(grid).data

    hourly = pd.DataFrame({"hour": range(24), "trips": 1, "avg_mph": 10.0, "tip_pct": 18.0})
    assert charts.hourly_line(hourly, "avg_mph", "mph", ".1f").data

    bars = pd.DataFrame({"name": ["A very long zone name that will be shortened", "B"],
                         "share": [70.0, 30.0], "trips": [7, 3]})
    figure = charts.ranked_bars(bars, "name", "share", "Share", ".1f", "%", customdata=["trips"])
    assert figure.data[0].y[0].endswith("…")
    assert figure.data[0].customdata[0][0] == bars.loc[0, "name"]

    flows = pd.DataFrame([[60.0, 10.0], [20.0, 10.0]], index=["A", "B"], columns=["A", "B"])
    assert charts.flows_heatmap(flows).data

    dist = pd.DataFrame({"bin": [0, 1], "label": ["0", "0.5"], "trips": [3, 1],
                         "share": [75.0, 25.0]})
    assert charts.histogram(dist, "Distance").data
