"""Tests of the figures: right kind of chart, one color for one series."""

import pandas as pd

from nyc_dashboard import charts, metrics


def test_bars_use_one_color():
    frame = pd.DataFrame({"name": ["a", "b"], "value": [1, 2]})
    fig = charts.bars(frame, "name", "value", "Title", "Unit", horizontal=True)
    assert fig.data[0].type == "bar"
    assert fig.data[0].orientation == "h"
    assert fig.data[0].marker.color == charts.BLUE
    assert fig.layout.showlegend is False


def test_line():
    frame = pd.DataFrame({"x": [1, 2, 3], "y": [3, 1, 2]})
    fig = charts.line(frame, "x", "y", "Title", "Unit")
    assert fig.data[0].mode == "lines"
    assert fig.data[0].line.color == charts.BLUE


def test_heatmap_puts_monday_first():
    hourly = pd.DataFrame({
        "day_of_week": [7, 1], "hour": [0, 0], "trip_count": [1, 2],
        "speed_distance_sum": [1.0, 1.0], "speed_hours_sum": [1.0, 1.0],
        "card_tip_sum": [0.0, 0.0], "card_fare_sum": [1.0, 1.0],
    })
    grid = metrics.hourly_grid(hourly, 2024, 1)
    fig = charts.heatmap(grid, "trips_per_day", "Title", "Trips")
    assert list(fig.data[0].y)[0] == "Monday"
    assert len(fig.data[0].x) == 24


def test_zone_map_links_zones_to_outlines():
    outlines = {"type": "FeatureCollection", "features": []}
    frame = pd.DataFrame({"location_id": [1], "zone_name": ["Zone"],
                          "borough_name": ["EWR"], "trip_count": [5]})
    fig = charts.zone_map(frame, outlines, "trip_count", "Trips")
    assert fig.data[0].featureidkey == "properties.zone_id"
    assert list(fig.data[0].locations) == [1]
