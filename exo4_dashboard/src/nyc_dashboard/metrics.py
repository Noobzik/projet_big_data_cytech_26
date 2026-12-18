"""Indicators computed from the sums returned by the queries.

The warehouse only stores additive measures (counts and sums). Averages and rates are
computed here, as a ratio of two sums over the slice shown (for example
``SUM(tip) / SUM(fare)``): averaging per-row ratios would give too much weight to the tiny
fares, whose tip rate can be huge.

Definitions (see exercise 3 README):
- ``trip_count`` counts the trips, not the reversal rows (``reversal_count``);
- amount sums are net: a trip and its reversal cancel out;
- distance and duration sums only cover the trips.
"""

import calendar

import numpy as np
import pandas as pd

from nyc_dashboard.queries import CARD_PAYMENT_ID

SUM_COLUMNS = [
    "trip_count", "reversal_count", "trip_distance_sum", "duration_minutes_sum",
    "fare_amount_sum", "tip_amount_sum", "tolls_amount_sum", "total_amount_sum",
]

HOURLY_COLUMNS = [
    "day_of_week", "hour", "trip_count", "speed_distance_sum", "speed_hours_sum",
    "card_tip_sum", "card_fare_sum",
]

DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def check_columns(frame, required, name="data"):
    """Check that a query result has the columns a view needs.

    Parameters
    ----------
    frame : pandas.DataFrame
        Query result.
    required : list of str
        Columns needed.
    name : str, optional
        Name of the data, for the error message.

    Raises
    ------
    ValueError
        If a column is missing, or a count or sum is negative where it cannot be.
    """
    missing = [column for column in required if column not in frame.columns]
    if missing:
        raise ValueError(f"{name}: missing columns {missing}")
    for column in ("trip_count", "reversal_count"):
        if column in frame.columns and (frame[column] < 0).any():
            raise ValueError(f"{name}: negative values in {column}")


def ratio(numerator, denominator):
    """Divide two numbers or two series, with NaN instead of a division by zero.

    Parameters
    ----------
    numerator : float or pandas.Series
        Numerator.
    denominator : float or pandas.Series
        Denominator.

    Returns
    -------
    float or pandas.Series
        ``numerator / denominator``, NaN where the denominator is 0.
    """
    if isinstance(denominator, pd.Series):
        return numerator / denominator.replace(0, np.nan).astype(float)
    if not denominator:
        return np.nan
    return numerator / denominator


def summarize(frame, by=None):
    """Sum the measures, then add the averages.

    Parameters
    ----------
    frame : pandas.DataFrame
        Rows of a query on ``agg_trip_daily`` (columns of ``SUM_COLUMNS``).
    by : str or list of str, optional
        Columns to group by. None returns one row for the whole frame.

    Returns
    -------
    pandas.DataFrame
        Sums plus ``avg_total_amount`` (net revenue per trip), ``avg_distance`` (miles),
        ``avg_minutes``, ``tip_rate`` (tip / fare, all payments) and ``reversal_share``
        (reversal rows / all rows).
    """
    check_columns(frame, SUM_COLUMNS)
    sums = frame[SUM_COLUMNS].astype(float)
    if by is None:
        result = sums.sum().to_frame().T
    else:
        keys = [by] if isinstance(by, str) else list(by)
        result = pd.concat([frame[keys], sums], axis=1).groupby(keys, as_index=False).sum()
    result["avg_total_amount"] = ratio(result["total_amount_sum"], result["trip_count"])
    result["avg_distance"] = ratio(result["trip_distance_sum"], result["trip_count"])
    result["avg_minutes"] = ratio(result["duration_minutes_sum"], result["trip_count"])
    result["tip_rate"] = ratio(result["tip_amount_sum"], result["fare_amount_sum"])
    result["reversal_share"] = ratio(
        result["reversal_count"], result["trip_count"] + result["reversal_count"])
    return result


def headline(daily):
    """Key figures of the slice shown.

    Parameters
    ----------
    daily : pandas.DataFrame
        Result of ``queries.daily_query``.

    Returns
    -------
    dict
        ``trips``, ``revenue``, ``avg_total_amount``, ``avg_distance``, ``avg_minutes``,
        ``reversal_share``, ``days`` and ``trips_per_day``.
    """
    total = summarize(daily).iloc[0]
    days = len(daily)
    return {
        "trips": int(total["trip_count"]),
        "revenue": float(total["total_amount_sum"]),
        "avg_total_amount": float(total["avg_total_amount"]),
        "avg_distance": float(total["avg_distance"]),
        "avg_minutes": float(total["avg_minutes"]),
        "reversal_share": float(total["reversal_share"]),
        "days": days,
        "trips_per_day": ratio(float(total["trip_count"]), days),
    }


def monthly(daily):
    """Measures per month.

    Parameters
    ----------
    daily : pandas.DataFrame
        Result of ``queries.daily_query``.

    Returns
    -------
    pandas.DataFrame
        One row per month (``month``, first day of the month), with the columns of
        ``summarize`` and ``days`` (days with data in the slice).
    """
    frame = daily.copy()
    frame["month"] = pd.to_datetime(frame["full_date"]).dt.to_period("M").dt.to_timestamp()
    result = summarize(frame, "month")
    result["days"] = frame.groupby("month")["full_date"].nunique().to_numpy()
    result["trips_per_day"] = ratio(result["trip_count"], result["days"])
    return result


def weekday_profile(daily):
    """Average number of trips per day, for each day of the week.

    Parameters
    ----------
    daily : pandas.DataFrame
        Result of ``queries.daily_query`` (``day_of_week`` is 1 for Monday).

    Returns
    -------
    pandas.DataFrame
        ``day_of_week``, ``day_name``, ``days``, ``trips_per_day``, ``avg_distance``.
    """
    result = summarize(daily, ["day_of_week", "day_name"])
    result["days"] = daily.groupby("day_of_week")["full_date"].nunique().to_numpy()
    result["trips_per_day"] = ratio(result["trip_count"], result["days"])
    return result.sort_values("day_of_week")[
        ["day_of_week", "day_name", "days", "trips_per_day", "avg_distance"]]


def card_tips(breakdown, by):
    """Tip rate of card payments, the only ones whose tip is recorded.

    Parameters
    ----------
    breakdown : pandas.DataFrame
        Result of ``queries.breakdown_query``.
    by : str
        Column to group by (``borough_name``, ``rate_code``, ...).

    Returns
    -------
    pandas.DataFrame
        ``by``, ``trip_count``, ``tip_per_trip`` and ``tip_rate`` (tip / fare), for groups
        with card trips only.
    """
    card = breakdown[breakdown["payment_type_id"] == CARD_PAYMENT_ID]
    result = summarize(card, by)
    result = result[result["trip_count"] > 0].copy()
    result["tip_per_trip"] = ratio(result["tip_amount_sum"], result["trip_count"])
    return result[[by, "trip_count", "tip_per_trip", "tip_rate"]]


def days_per_weekday(year, month):
    """Number of Mondays, Tuesdays, ... in a month.

    Parameters
    ----------
    year : int
        Year.
    month : int
        Month, 1 to 12.

    Returns
    -------
    dict
        Day of the week (1 = Monday) -> number of such days in the month.
    """
    counts = {day: 0 for day in range(1, 8)}
    for week in calendar.Calendar().monthdatescalendar(year, month):
        for day in week:
            if day.month == month:
                counts[day.isoweekday()] += 1
    return counts


def hourly_grid(hourly, year, month):
    """Average trips per hour, speed and tip rate, per day of the week and hour.

    Parameters
    ----------
    hourly : pandas.DataFrame
        Result of ``queries.hourly_query``.
    year : int
        Year of the month queried.
    month : int
        Month queried.

    Returns
    -------
    pandas.DataFrame
        One row per day of the week x hour (168 rows, missing slots with 0 trips):
        ``trips_per_day`` (average over the days of that kind in the month),
        ``speed_mph`` and ``card_tip_rate``.
    """
    check_columns(hourly, HOURLY_COLUMNS, "hourly")
    grid = pd.MultiIndex.from_product([range(1, 8), range(24)], names=["day_of_week", "hour"])
    frame = (hourly.set_index(["day_of_week", "hour"])
             .reindex(grid, fill_value=0).reset_index())
    days = days_per_weekday(year, month)
    frame["day_name"] = frame["day_of_week"].map(lambda day: DAY_NAMES[day - 1])
    frame["trips_per_day"] = ratio(frame["trip_count"].astype(float),
                                   frame["day_of_week"].map(days))
    frame["speed_mph"] = ratio(frame["speed_distance_sum"].astype(float),
                               frame["speed_hours_sum"].astype(float))
    frame["card_tip_rate"] = ratio(frame["card_tip_sum"].astype(float),
                                   frame["card_fare_sum"].astype(float))
    return frame


def by_hour(hourly):
    """Speed and card tip rate per hour of the day, all days of the week together.

    Parameters
    ----------
    hourly : pandas.DataFrame
        Result of ``queries.hourly_query``.

    Returns
    -------
    pandas.DataFrame
        ``hour``, ``trip_count``, ``speed_mph`` and ``card_tip_rate``.
    """
    check_columns(hourly, HOURLY_COLUMNS, "hourly")
    sums = hourly.drop(columns="day_of_week").groupby("hour", as_index=False).sum()
    sums["speed_mph"] = ratio(sums["speed_distance_sum"].astype(float),
                              sums["speed_hours_sum"].astype(float))
    sums["card_tip_rate"] = ratio(sums["card_tip_sum"].astype(float),
                                  sums["card_fare_sum"].astype(float))
    return sums[["hour", "trip_count", "speed_mph", "card_tip_rate"]]
