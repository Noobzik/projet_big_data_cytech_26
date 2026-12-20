"""Calendar features and route estimates."""

import numpy as np
import pandas as pd
import pytest

from taxi_fare import config, zones
from taxi_fare.features import (CATEGORICAL_FEATURES, NUMERIC_FEATURES, RouteStats,
                                UsualRateCode,
                                add_time_features, build_preprocessor)


def test_time_features():
    trips = pd.DataFrame({"pickup_datetime": pd.to_datetime(
        ["2024-04-10 08:30", "2024-04-13 23:15", "2024-04-14 03:00"])})
    result = add_time_features(trips)
    assert result["month"].tolist() == [4, 4, 4]
    assert result["hour"].tolist() == [8, 23, 3]
    assert result["day_of_week"].tolist() == [2, 5, 6]
    assert result["is_weekend"].tolist() == [0, 1, 1]
    assert result["hour_band"].tolist() == [1, 4, 0]


def _route_trips():
    """Pair 1->2 seen 3 times (distance 2, 4, 6), pair 1->3 seen once."""
    return pd.DataFrame({
        "pickup_location_id": [1, 1, 1, 1],
        "dropoff_location_id": [2, 2, 2, 3],
        "hour_band": [1, 1, 2, 1],
        "trip_distance": [2.0, 4.0, 6.0, 30.0],
        config.DURATION: [10.0, 20.0, 60.0, 50.0],
    })


def test_route_stats_uses_pair_median():
    stats = RouteStats(min_pair_count=2).fit(_route_trips())
    query = pd.DataFrame({"pickup_location_id": [1], "dropoff_location_id": [2],
                          "hour_band": [1]})
    result = stats.transform(query)
    assert result["est_distance"].iloc[0] == 4.0
    assert result["est_duration"].iloc[0] == 15.0  # pair and band 1: median of 10 and 20


def test_route_stats_falls_back_for_rare_and_unknown_pairs():
    stats = RouteStats(min_pair_count=2).fit(_route_trips())
    query = pd.DataFrame({"pickup_location_id": [1, 99], "dropoff_location_id": [3, 99],
                          "hour_band": [1, 1]})
    result = stats.transform(query)
    # pair 1->3 seen once: pickup zone 1 median; zone 99 unknown: city median
    assert result["est_distance"].tolist() == [5.0, 5.0]
    assert result["est_duration"].iloc[0] == 35.0  # pair 1->3 too rare: pickup zone 1 median


def test_route_stats_does_not_need_distance_at_prediction():
    stats = RouteStats(min_pair_count=1).fit(_route_trips())
    query = pd.DataFrame({"pickup_location_id": [1], "dropoff_location_id": [3],
                          "hour_band": [1]})
    assert stats.transform(query)["est_distance"].iloc[0] == 30.0


def test_route_stats_actual_distance_option():
    stats = RouteStats(use_actual_distance=True).fit(_route_trips())
    assert stats.transform(_route_trips())["est_distance"].tolist() == [2.0, 4.0, 6.0, 30.0]


def test_preprocessor_never_uses_tip_or_duration():
    for column in ("tip_amount", "total_amount", config.DURATION, "trip_distance",
                   "payment_type_id"):
        assert column not in NUMERIC_FEATURES + CATEGORICAL_FEATURES


@pytest.mark.parametrize("encoding", ["onehot", "ordinal"])
@pytest.mark.parametrize("use_month", [True, False])
def test_month_is_optional(encoding, use_month):
    columns = [c for _, _, names in build_preprocessor(encoding, use_month).transformers
               for c in names]
    assert ("month" in columns) == use_month


def test_ordinal_encoding_puts_categories_first():
    """LightGBM finds its categorical columns by position."""
    assert build_preprocessor("ordinal").transformers[0][2] == CATEGORICAL_FEATURES


def test_unknown_encoding():
    with pytest.raises(ValueError, match="unknown encoding"):
        build_preprocessor("nope")


def test_map_fallback_uses_the_distance_between_zones():
    """A pair never seen gets its distance from the map, not from the pickup zone."""
    trips = pd.DataFrame({
        "pickup_location_id": [236] * 30 + [236] * 30,
        "dropoff_location_id": [237] * 30 + [132] * 30,
        "hour_band": [1] * 60,
        "trip_distance": [1.0] * 30 + [18.0] * 30,
        config.DURATION: [6.0] * 30 + [40.0] * 30,
    })
    query = pd.DataFrame({"pickup_location_id": [236], "dropoff_location_id": [138],
                          "hour_band": [1]})
    by_zone = RouteStats(min_pair_count=20).fit(trips).transform(query)
    by_map = RouteStats(min_pair_count=20, fallback="map").fit(trips).transform(query)
    # Upper East Side North to LaGuardia: about 6 miles, far from the pickup zone median
    assert by_zone["est_distance"].iloc[0] == 9.5
    assert 4 < by_map["est_distance"].iloc[0] < 9
    assert by_map["est_duration"].iloc[0] > 0


def test_map_fallback_keeps_known_pairs():
    trips = pd.DataFrame({"pickup_location_id": [236] * 30, "dropoff_location_id": [237] * 30,
                          "hour_band": [1] * 30, "trip_distance": [1.0] * 30,
                          config.DURATION: [6.0] * 30})
    query = pd.DataFrame({"pickup_location_id": [236], "dropoff_location_id": [237],
                          "hour_band": [1]})
    result = RouteStats(fallback="map").fit(trips).transform(query)
    assert result["est_distance"].iloc[0] == 1.0


def test_unknown_route_fallback():
    with pytest.raises(ValueError, match="unknown fallback"):
        RouteStats(fallback="nope").fit(_route_trips())


def test_route_estimates_can_be_left_out():
    columns = [c for _, _, names in build_preprocessor("ordinal", use_route_estimates=False)
               .transformers for c in names]
    assert "est_distance" not in columns and "est_duration" not in columns


def test_usual_rate_codes_follow_the_rule_of_the_web_page():
    table = zones.zone_table(zones.load_outlines())
    manhattan = zones.manhattan_zones()
    ids = list(range(config.MIN_LOCATION_ID, config.MAX_LOCATION_ID + 1))
    pickup = np.repeat(ids, len(ids))
    dropoff = np.tile(ids, len(ids))
    found = zones.usual_rate_codes(pickup, dropoff, manhattan)
    # zone 264 (unknown) cannot be chosen on the web page
    checked = [(p, d) for p in (zones.JFK_ZONE, 237, 1, 265, 7) for d in ids if d != 264]
    for p, d in checked:
        index = (p - 1) * len(ids) + (d - 1)
        assert found[index] == zones.suggest_rate_code(p, d, table), (p, d)


def test_usual_rate_code_step_replaces_the_recorded_code():
    trips = pd.DataFrame({"pickup_location_id": [132, 237, 7, 48],
                          "dropoff_location_id": [237, 1, 265, 48],
                          "rate_code_id": [1, 1, 1, 5]})
    out = UsualRateCode().fit(trips).transform(trips)
    assert out["rate_code_id"].tolist() == [2, 3, 4, 1]
    assert trips["rate_code_id"].tolist() == [1, 1, 1, 5]
