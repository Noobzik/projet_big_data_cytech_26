"""Tests of the indicators, on small frames shaped like the query results."""

import datetime as dt
import math

import pandas as pd
import pytest

from nyc_dashboard import metrics


def daily_rows():
    """Two days in January and one in February, like ``queries.daily_query``."""
    return pd.DataFrame({
        "full_date": [dt.date(2024, 1, 1), dt.date(2024, 1, 2), dt.date(2024, 2, 5)],
        "day_of_week": [1, 2, 1],
        "day_name": ["Monday", "Tuesday", "Monday"],
        "is_weekend": [False, False, False],
        "trip_count": [100, 200, 50],
        "reversal_count": [0, 2, 0],
        "trip_distance_sum": [300.0, 400.0, 100.0],
        "duration_minutes_sum": [1500.0, 3000.0, 500.0],
        "fare_amount_sum": [1500.0, 2900.0, 750.0],
        "tip_amount_sum": [300.0, 600.0, 150.0],
        "tolls_amount_sum": [0.0, 0.0, 0.0],
        "total_amount_sum": [2000.0, 4000.0, 1000.0],
    })


def test_ratio_by_zero_is_nan():
    assert math.isnan(metrics.ratio(5, 0))
    result = metrics.ratio(pd.Series([1.0, 2.0]), pd.Series([0, 4]))
    assert math.isnan(result[0]) and result[1] == 0.5


def test_check_columns_reports_missing_column():
    with pytest.raises(ValueError, match="trip_count"):
        metrics.check_columns(pd.DataFrame({"x": [1]}), ["trip_count"])


def test_check_columns_refuses_negative_counts():
    frame = daily_rows()
    frame.loc[0, "trip_count"] = -1
    with pytest.raises(ValueError, match="negative"):
        metrics.summarize(frame)


def test_headline():
    figures = metrics.headline(daily_rows())
    assert figures["trips"] == 350
    assert figures["revenue"] == 7000.0
    assert figures["avg_total_amount"] == pytest.approx(20.0)
    assert figures["avg_distance"] == pytest.approx(800 / 350)
    assert figures["days"] == 3
    # reversal rows are not trips: 2 out of 352 rows
    assert figures["reversal_share"] == pytest.approx(2 / 352)


def test_averages_are_ratios_of_sums():
    # a tiny fare with a big tip must not weigh as much as a normal one
    frame = daily_rows().iloc[:2].copy()
    frame["fare_amount_sum"] = [1.0, 99.0]
    frame["tip_amount_sum"] = [1.0, 9.0]
    assert metrics.summarize(frame)["tip_rate"].iloc[0] == pytest.approx(0.10)


def test_monthly():
    result = metrics.monthly(daily_rows())
    assert list(result["month"].dt.month) == [1, 2]
    assert list(result["trip_count"]) == [300, 50]
    assert list(result["days"]) == [2, 1]
    assert list(result["trips_per_day"]) == [150, 50]


def test_weekday_profile_averages_over_days():
    result = metrics.weekday_profile(daily_rows())
    monday = result[result["day_of_week"] == 1].iloc[0]
    assert monday["days"] == 2
    assert monday["trips_per_day"] == pytest.approx(75)
    assert list(result["day_of_week"]) == [1, 2]


def test_card_tips_only_use_card_payments():
    breakdown = pd.concat([daily_rows().iloc[:1]] * 2, ignore_index=True)
    breakdown["payment_type_id"] = [1, 2]
    breakdown["borough_name"] = ["Manhattan", "Manhattan"]
    breakdown.loc[1, "tip_amount_sum"] = 0.0  # cash: tip not recorded
    result = metrics.card_tips(breakdown, "borough_name")
    assert result["trip_count"].iloc[0] == 100
    assert result["tip_rate"].iloc[0] == pytest.approx(300 / 1500)


def test_days_per_weekday():
    days = metrics.days_per_weekday(2024, 2)  # 29 days, starts on a Thursday
    assert sum(days.values()) == 29
    assert days[4] == 5 and days[1] == 4


def hourly_rows():
    """Two slots, like ``queries.hourly_query``."""
    return pd.DataFrame({
        "day_of_week": [1, 1], "hour": [8, 9], "trip_count": [40, 10],
        "speed_distance_sum": [10.0, 30.0], "speed_hours_sum": [1.0, 1.0],
        "card_tip_sum": [5.0, 0.0], "card_fare_sum": [50.0, 0.0],
    })


def test_hourly_grid_fills_every_slot():
    grid = metrics.hourly_grid(hourly_rows(), 2024, 1)  # January 2024: 5 Mondays
    assert len(grid) == 7 * 24
    slot = grid[(grid["day_of_week"] == 1) & (grid["hour"] == 8)].iloc[0]
    assert slot["trips_per_day"] == pytest.approx(8)
    assert slot["speed_mph"] == pytest.approx(10)
    assert slot["card_tip_rate"] == pytest.approx(0.1)
    empty = grid[(grid["day_of_week"] == 3) & (grid["hour"] == 3)].iloc[0]
    assert empty["trips_per_day"] == 0 and math.isnan(empty["speed_mph"])


def test_by_hour():
    result = metrics.by_hour(hourly_rows())
    assert list(result["hour"]) == [8, 9]
    assert result["speed_mph"].tolist() == [10, 30]
    assert math.isnan(result["card_tip_rate"].iloc[1])
