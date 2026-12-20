"""Tests des variables du modèle."""
import pandas as pd

from taxi_fare.features import (BOROUGHS, CATEGORIES, FEATURE_COLUMNS,
                                SERVICE_ZONES, build_features)
from tests.conftest import valid_trip


def features_of(zones, **changes):
    """Variables d'une course conforme, modifiée."""
    return build_features(pd.DataFrame([valid_trip(**changes)]), zones)


def test_zone_lookup_keeps_the_na_labels(zones):
    assert len(zones) == 265
    unknown = zones.set_index("location_id").loc[[264, 265]]
    assert unknown["borough"].tolist() == ["Unknown", "N/A"]
    assert unknown["service_zone"].tolist() == ["N/A", "N/A"]


def test_columns_and_time_variables(zones):
    features = features_of(zones)
    assert list(features.columns) == FEATURE_COLUMNS
    row = features.iloc[0]
    # Le 14 décembre 2026 à 8 h 30 est un lundi
    assert (row["pickup_hour"], row["pickup_weekday"]) == (8, 0)
    assert row["pickup_month_index"] == 2026 * 12 + 11
    assert row["route"] == 161237


def test_zones_bring_their_borough_and_service_zone(zones):
    row = features_of(zones, PULocationID=132, DOLocationID=1).iloc[0]
    assert (row["pickup_borough"], row["pickup_service_zone"]) == (
        "Queens", "Airports")
    assert (row["dropoff_borough"], row["dropoff_service_zone"]) == (
        "EWR", "EWR")


def test_categories_are_fixed_and_missing_values_stay_missing(zones):
    features = features_of(zones, RatecodeID=None, passenger_count=None,
                           payment_type=0)
    for column, values in CATEGORIES.items():
        assert list(features[column].cat.categories) == values
    assert pd.isna(features.iloc[0]["RatecodeID"])
    assert pd.isna(features.iloc[0]["passenger_count"])
    assert features.iloc[0]["payment_type"] == 0


def test_rate_code_read_as_float_matches_its_category(zones):
    # pyarrow et pandas lisent un code avec des valeurs nulles en flottant
    trips = pd.DataFrame([valid_trip(RatecodeID=2.0),
                          valid_trip(RatecodeID=float("nan"))])
    rate_codes = build_features(trips, zones)["RatecodeID"]
    assert rate_codes.iloc[0] == 2
    assert pd.isna(rate_codes.iloc[1])


def test_no_price_component_is_a_feature():
    price_parts = {"fare_amount", "extra", "mta_tax", "tip_amount",
                   "tolls_amount", "improvement_surcharge", "total_amount",
                   "congestion_surcharge", "airport_fee",
                   "cbd_congestion_fee", "tpep_dropoff_datetime"}
    assert price_parts.isdisjoint(FEATURE_COLUMNS)


def test_every_tlc_borough_and_service_zone_is_a_known_category(zones):
    # Une valeur hors de la liste deviendrait silencieusement manquante
    assert set(zones["borough"]) <= set(BOROUGHS)
    assert set(zones["service_zone"]) <= set(SERVICE_ZONES)
