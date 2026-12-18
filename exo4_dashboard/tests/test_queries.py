"""Tests of the SQL builders (no database needed)."""

import datetime as dt

import pytest

from nyc_dashboard import queries

YEAR = queries.Filters(dt.date(2024, 1, 1), dt.date(2024, 12, 31))


def test_date_id():
    assert queries.date_id(dt.date(2024, 3, 9)) == 20240309


@pytest.mark.parametrize("year, month, last", [
    (2024, 2, dt.date(2024, 2, 29)),   # leap year
    (2023, 2, dt.date(2023, 2, 28)),
    (2024, 12, dt.date(2024, 12, 31)),  # next month in the next year
    (2024, 4, dt.date(2024, 4, 30)),
])
def test_month_bounds(year, month, last):
    assert queries.month_bounds(year, month) == (dt.date(year, month, 1), last)


@pytest.mark.parametrize("month", [0, 13])
def test_month_bounds_refuses_invalid_month(month):
    with pytest.raises(ValueError):
        queries.month_bounds(2024, month)


def test_filters_refuse_empty_period():
    with pytest.raises(ValueError):
        queries.Filters(dt.date(2024, 2, 1), dt.date(2024, 1, 31))


def test_filters_are_hashable():
    # Streamlit uses them as a cache key
    assert hash(YEAR) == hash(queries.Filters(dt.date(2024, 1, 1), dt.date(2024, 12, 31)))


def test_where_clause_without_dimension_filter():
    where, params = queries.where_clause(YEAR, "a")
    assert where == "WHERE a.pickup_date_id BETWEEN :start_id AND :end_id"
    assert params == {"start_id": 20240101, "end_id": 20241231}


def test_where_clause_with_every_filter():
    filters = queries.Filters(dt.date(2024, 1, 1), dt.date(2024, 1, 31), borough_ids=(1, 3),
                              payment_type_ids=(1,), vendor_ids=(2,))
    where, params = queries.where_clause(filters, "f", location_alias="pu")
    assert "pu.borough_id = ANY(:borough_ids)" in where
    assert "f.payment_type_id = ANY(:payment_type_ids)" in where
    assert "f.vendor_id = ANY(:vendor_ids)" in where
    assert params["borough_ids"] == [1, 3]
    assert params["payment_type_ids"] == [1]
    assert params["vendor_ids"] == [2]


def test_where_clause_period_override():
    _, params = queries.where_clause(YEAR, "f", start=dt.date(2024, 3, 1),
                                     end=dt.date(2024, 3, 31))
    assert params["start_id"] == 20240301 and params["end_id"] == 20240331


@pytest.mark.parametrize("build", [queries.daily_query, queries.zone_query,
                                   queries.breakdown_query])
def test_aggregate_queries_read_agg_trip_daily(build):
    sql, params = build(YEAR)
    assert "FROM agg_trip_daily a" in sql
    assert "fact_trip" not in sql
    # every placeholder of the SQL has a value
    for name in params:
        assert f":{name}" in sql


def test_hourly_query_reads_one_month_of_fact_trip():
    sql, params = queries.hourly_query(YEAR, 2024, 2)
    assert "FROM fact_trip f" in sql
    assert params["start_id"] == 20240201 and params["end_id"] == 20240229
    assert params["card"] == queries.CARD_PAYMENT_ID


def test_route_query_leaves_out_reversals():
    sql, params = queries.route_query(YEAR, 2024, 3, limit=5)
    assert "f.total_amount >= 0" in sql
    assert params["limit"] == 5
