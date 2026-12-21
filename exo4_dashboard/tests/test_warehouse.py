"""Filters -> SQL: user values are bound, and the query only filters what was selected."""

from datetime import date, datetime

from dashboard.warehouse import (BY_HOUR_SQL, BY_MIX_SQL, BY_ZONE_SQL, DISTRIBUTIONS_SQL,
                                 REALISTIC, Filters)


def test_period_only_filters_on_pickup_dates():
    where, params = Filters(date(2026, 1, 1), date(2026, 1, 31)).where()
    assert where == "f.pickup_datetime >= :start AND f.pickup_datetime < :end"
    assert params == {"start": datetime(2026, 1, 1), "end": datetime(2026, 2, 1)}


def test_dimension_filters_are_bound_parameters():
    filters = Filters(date(2026, 1, 1), date(2026, 1, 1),
                      pu_zones=(132, 138), payment_types=(1,), vendors=(2, 7))
    where, params = filters.where()
    assert "f.pu_zone_id = ANY(:pu_zone_id)" in where
    assert "f.payment_type_id = ANY(:payment_type_id)" in where
    assert "f.vendor_id = ANY(:vendor_id)" in where
    assert "132" not in where
    assert params["pu_zone_id"] == [132, 138]
    assert params["vendor_id"] == [2, 7]


def test_previous_period_has_the_same_length_and_filters():
    filters = Filters(date(2026, 2, 1), date(2026, 2, 28), vendors=(2,))
    previous = filters.previous()
    assert (previous.start, previous.end) == (date(2026, 1, 4), date(2026, 1, 31))
    assert previous.days == filters.days == 28
    assert previous.vendors == (2,)


def test_every_query_template_accepts_the_where_clause():
    where, _ = Filters(date(2026, 1, 1), date(2026, 1, 2), payment_types=(1,)).where()
    for template in (BY_HOUR_SQL, BY_ZONE_SQL, BY_MIX_SQL, DISTRIBUTIONS_SQL):
        sql = template.format(where=where)
        assert "{" not in sql and where in sql


def test_distances_and_speeds_only_use_realistic_trips():
    assert "f.trip_distance <= 100" in REALISTIC          #miles
    assert "f.trip_distance * 3600 <= 80 *" in REALISTIC  #mph
    assert "BETWEEN 60 AND 14400" in REALISTIC            #1 min to 4 h
    for template in (BY_HOUR_SQL, BY_ZONE_SQL, BY_MIX_SQL):
        assert f"FILTER (WHERE {REALISTIC})" in template
        assert "SUM(f.trip_distance)::float8" not in template   #never an unfiltered sum
