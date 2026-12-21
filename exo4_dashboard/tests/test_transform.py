"""The chart tables built from small hand-made aggregations."""

from datetime import date

import pandas as pd
import pytest

from dashboard import transform as tf
from dashboard.warehouse import Filters

PERIOD = Filters(date(2026, 2, 2), date(2026, 2, 8))   #Monday -> Sunday


def by_hour(rows):
    columns = ["day", "hour", "trips", "revenue", "realistic_trips", "realistic_seconds",
               "realistic_distance", "card_trips", "card_tips", "card_fares"]
    return pd.DataFrame(rows, columns=columns)


HOURS = by_hour([
    #previous week
    (date(2026, 1, 26), 8, 10, 200.0, 10, 6000.0, 20.0, 5, 10.0, 100.0),
    #selected week (at 18h, 2 of the 10 trips are not realistic)
    (date(2026, 2, 2), 8, 30, 600.0, 30, 18000.0, 60.0, 20, 40.0, 200.0),
    (date(2026, 2, 2), 18, 10, 400.0, 8, 4800.0, 30.0, 0, 0.0, 0.0),
    (date(2026, 2, 8), 8, 20, 400.0, 20, 7200.0, 20.0, 10, 20.0, 100.0),
])


def test_split_periods():
    current, previous = tf.split_periods(HOURS, PERIOD)
    assert current["trips"].sum() == 60
    assert previous["trips"].sum() == 10


def test_kpis():
    current, _ = tf.split_periods(HOURS, PERIOD)
    k = tf.kpis(current)
    assert k["trips"] == 60
    assert k["revenue"] == 1400
    assert k["avg_total"] == pytest.approx(1400 / 60)
    assert k["avg_distance"] == pytest.approx(110 / 58)      #realistic trips only
    assert k["avg_minutes"] == pytest.approx((18000 + 4800 + 7200) / 60 / 58)
    assert k["avg_mph"] == pytest.approx(110 / ((18000 + 4800 + 7200) / 3600))
    assert k["card_tip_pct"] == pytest.approx(100 * 60 / 300)


def test_kpis_of_an_empty_period_are_undefined_not_zero_division():
    k = tf.kpis(HOURS.iloc[0:0])
    assert k["trips"] == 0
    assert k["avg_total"] is None and k["card_tip_pct"] is None


def test_daily_has_every_day_of_the_period():
    current, _ = tf.split_periods(HOURS, PERIOD)
    days = tf.daily(current, PERIOD)
    assert len(days) == 7
    assert days["trips"].tolist() == [40, 0, 0, 0, 0, 0, 20]
    assert pd.isna(days.loc[1, "avg_total"])
    assert days.loc[0, "avg_total"] == pytest.approx(1000 / 40)


def test_weekday_hour_divides_by_the_number_of_such_weekdays():
    two_weeks = Filters(date(2026, 2, 2), date(2026, 2, 15))   #two Mondays
    grid = tf.weekday_hour(by_hour([
        (date(2026, 2, 2), 8, 30, 0, 0, 0, 0, 0, 0, 0),
        (date(2026, 2, 9), 8, 10, 0, 0, 0, 0, 0, 0, 0),
    ]), two_weeks)
    assert grid.shape == (7, 24)
    assert grid.loc["Mon", 8] == 20
    assert grid.loc["Tue", 8] == 0


def test_hourly_profile():
    current, _ = tf.split_periods(HOURS, PERIOD)
    profile = tf.hourly_profile(current).set_index("hour")
    assert len(profile) == 24
    assert profile.loc[8, "tip_pct"] == pytest.approx(100 * 60 / 300)
    assert pd.isna(profile.loc[18, "tip_pct"])          #no card trip at 18h
    assert pd.isna(profile.loc[3, "avg_mph"])           #no trip at 3h


ZONES = pd.DataFrame({
    "zone_id": [1, 132, 161, 236],
    "zone_name": ["Newark Airport", "JFK Airport", "Midtown Center", "Upper East Side North"],
    "borough": ["EWR", "Queens", "Manhattan", "Manhattan"],
    "service_zone": ["EWR", "Airports", "Yellow Zone", "Yellow Zone"],
})
BY_ZONE = pd.DataFrame({
    "pu_zone_id": [161, 161, 132, 236],
    "do_zone_id": [236, 132, 161, 1],
    "trips": [70, 10, 15, 5],
    "revenue": [1400.0, 800.0, 1200.0, 500.0],
    "fares": [1000.0, 600.0, 1000.0, 400.0],
    "realistic_trips": [69, 10, 15, 5],                   #one absurd trip on the first route
    "realistic_distance": [138.0, 170.0, 250.0, 90.0],
})


def test_geography():
    labeled = tf.label_zones(BY_ZONE, ZONES)
    assert labeled.loc[0, "pu_zone"] == "Midtown Center"
    assert labeled.loc[1, "do_service_zone"] == "Airports"

    totals = tf.borough_totals(labeled).set_index("borough")
    assert totals.loc["Manhattan", "pickups"] == 85
    assert totals.loc["Queens", "dropoffs"] == 10

    flows = tf.borough_flows(labeled)
    assert flows.to_numpy().sum() == pytest.approx(100)
    assert flows.loc["Manhattan", "Manhattan"] == pytest.approx(70)

    top = tf.top_zones(labeled, "pu", n=1)
    assert top.loc[0, "zone"] == "Midtown Center" and top.loc[0, "share"] == pytest.approx(80)

    airports = tf.airport_summary(labeled)
    assert airports["share"] == pytest.approx(30)
    assert airports["airport_total"] == pytest.approx(2500 / 30)
    assert airports["other_total"] == pytest.approx(20)

    routes = tf.top_routes(labeled, n=2)
    assert routes["trips"].tolist() == [70, 15]
    assert routes.loc[0, "avg_distance"] == pytest.approx(2)


BY_MIX = pd.DataFrame({
    "payment_type_id": [1, 2, 0],
    "rate_code_id": [1, 1, 99],
    "vendor_id": [2, 1, 2],
    "trips": [60, 30, 10],
    "realistic_trips": [59, 30, 10],
    "realistic_distance": [118.0, 60.0, 30.0],
    "fare": [600.0, 300.0, 100.0],
    "extra": [60.0, 30.0, 10.0],
    "mta_tax": [30.0, 15.0, 5.0],
    "tip": [120.0, 0.0, 0.0],
    "tolls": [0.0, 0.0, 0.0],
    "improvement": [60.0, 30.0, 10.0],
    "congestion": [150.0, 75.0, 25.0],
    "airport": [0.0, 0.0, 0.0],
    "cbd": [45.0, 22.5, 7.5],
    "total": [1065.0, 472.5, 157.5],
})


def test_payment_rate_code_and_vendor_mix():
    names = pd.DataFrame({"payment_type_id": [0, 1, 2],
                          "payment_type_name": ["Flex Fare trip", "Credit card", "Cash"]})
    payments = tf.payment_mix(BY_MIX, names)
    assert payments["name"].tolist() == ["Credit card", "Cash", "Flex Fare trip"]
    assert payments["share"].tolist() == [60, 30, 10]
    assert payments.loc[0, "avg_total"] == pytest.approx(1065 / 60)
    assert payments.loc[0, "avg_distance"] == pytest.approx(118 / 59)   #realistic trips

    rates = tf.rate_code_mix(BY_MIX, pd.DataFrame({"rate_code_id": [1],
                                                   "rate_code_name": ["Standard rate"]}))
    assert rates["name"].tolist() == ["Standard rate", "Not in dimension"]

    vendors = tf.vendor_mix(BY_MIX, pd.DataFrame({"vendor_id": [1, 2],
                                                  "vendor_name": ["CMT", "Curb"]}))
    assert vendors.set_index("name").loc["Curb", "trips"] == 70


def test_revenue_breakdown_adds_up_to_the_total():
    breakdown = tf.revenue_breakdown(BY_MIX)
    assert breakdown.loc[0, "component"] == "Metered fare"
    assert breakdown["amount"].sum() == pytest.approx(BY_MIX["total"].sum())
    assert breakdown["share"].sum() == pytest.approx(100)
    assert breakdown.loc[0, "per_trip"] == pytest.approx(10)


def test_distribution_labels():
    rows = pd.DataFrame({
        "measure": ["distance", "distance", "duration", "passengers", "passengers", "passengers"],
        "bin": [60, 0, 45, -1, 1, 6],
        "trips": [5, 15, 4, 3, 6, 1],
    })
    distance = tf.distribution(rows, "distance")
    assert distance["label"].tolist() == ["0", "30+"]
    assert distance["share"].tolist() == [75, 25]
    assert tf.distribution(rows, "duration")["label"].tolist() == ["90+"]
    assert tf.distribution(rows, "passengers")["label"].tolist() == ["Not recorded", "1", "6+"]
