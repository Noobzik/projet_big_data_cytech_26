"""Tests sans service externe ; essai Parquet local si Arrow est installé."""

from types import SimpleNamespace

import pytest

from config import Settings, dataset_path, endpoint_parts, validate_month
from data_loader import TRAIN_COLUMNS, check_columns, read_training_frame


@pytest.fixture
def settings():
    return Settings("http://localhost:9000", "test", "test", "us-east-1",
                    "nyc-clean", "yellow_tripdata_", "2024-01")


def test_dataset_path(settings):
    assert dataset_path(settings) == (
        "nyc-clean/yellow_tripdata_2024-01.parquet"
    )


@pytest.mark.parametrize(
    "month", ["2024-13", "2024-1", "../../raw", "0000-01"]
)
def test_invalid_month(month):
    with pytest.raises(ValueError):
        validate_month(month)


@pytest.mark.parametrize(
    "url", ["localhost:9000", "http://s3/bucket",
            "ftp://s3", "http://user:pass@s3"]
)
def test_invalid_endpoint(url):
    with pytest.raises(ValueError):
        endpoint_parts(url)


def test_endpoint():
    assert endpoint_parts("http://localhost:9000/") == (
        "http", "localhost:9000")


def test_secrets_not_in_repr(settings):
    assert "access_key" not in repr(settings)
    assert "secret_key" not in repr(settings)


def test_missing_column():
    fake = SimpleNamespace(schema=SimpleNamespace(names=["total_amount"]))
    with pytest.raises(ValueError, match="Colonnes manquantes"):
        check_columns(fake)


def test_local_spark_like_parquet(tmp_path):
    pa = pytest.importorskip("pyarrow")
    import pyarrow.dataset as ds
    import pyarrow.parquet as pq

    directory = tmp_path / "yellow_tripdata_2024-01.parquet"
    directory.mkdir()
    table = pa.table({name: [1, 2] for name in TRAIN_COLUMNS})
    pq.write_table(table, directory / "part-00000.parquet")
    pq.write_table(table, directory / "part-00001.parquet")
    (directory / "_SUCCESS").touch()
    dataset = ds.dataset(str(directory), format="parquet")
    assert dataset.count_rows() == 4
    assert list(read_training_frame(dataset).columns) == list(TRAIN_COLUMNS)
