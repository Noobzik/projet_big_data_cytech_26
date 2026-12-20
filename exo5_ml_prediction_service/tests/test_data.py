"""Tests de la lecture du Data Lake, sur un lac local partitionné à la Hive."""
import pytest

from taxi_fare import data
from taxi_fare.config import Config
from taxi_fare.validation import INPUT_COLUMNS, TARGET
from tests.conftest import LAKE_MONTHS, LAKE_ROWS_PER_MONTH


def test_months_come_from_the_partition_folders(lake_dataset):
    assert data.available_months(lake_dataset) == LAKE_MONTHS


def test_a_month_is_read_alone_with_the_contract_columns(lake_dataset):
    trips = data.load_month(lake_dataset, (2026, 9))
    assert len(trips) == LAKE_ROWS_PER_MONTH
    assert list(trips.columns) == INPUT_COLUMNS + [TARGET]
    assert set(trips["tpep_pickup_datetime"].dt.month) == {9}


def test_a_missing_month_reads_no_trip(lake_dataset):
    assert data.load_month(lake_dataset, (2025, 1)).empty


def test_samples_are_reproducible_and_of_the_asked_size(lake_dataset):
    first = data.load_month(lake_dataset, (2026, 10), sample_size=200, seed=3)
    again = data.load_month(lake_dataset, (2026, 10), sample_size=200, seed=3)
    other = data.load_month(lake_dataset, (2026, 10), sample_size=200, seed=4)
    assert len(first) == 200
    assert first.equals(again)
    assert not first.equals(other)


def test_months_are_parsed_and_written_as_yyyy_mm():
    assert data.parse_month("2026-10") == (2026, 10)
    assert data.format_month((2026, 3)) == "2026-03"
    for text in ["2026-13", "26-10", "2026", "octobre"]:
        with pytest.raises(ValueError):
            data.parse_month(text)


def test_config_reads_the_environment_and_hides_the_secret():
    config = Config.from_env({"S3_ENDPOINT": "http://rustfs:9000",
                              "S3_SECRET_KEY": "tres-secret",
                              "S3_CLEAN_PREFIX": "/propre/"})
    assert config.clean_dataset_path == "nyc-datalake/propre"
    assert config.s3_endpoint == "http://rustfs:9000"
    assert "tres-secret" not in config.describe()
    assert Config.from_env({"S3_BUCKET": "  "}).bucket == "nyc-datalake"
