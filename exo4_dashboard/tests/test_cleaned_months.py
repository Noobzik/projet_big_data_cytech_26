"""Check the certified reads of cleaned months on a local data lake."""

from decimal import Decimal
import json

import pyarrow as pa
import pyarrow.fs as pafs
import pyarrow.parquet as pq
import pytest

import cleaned_months
from conftest import BUCKET, publish

MONTH = "2026-06"
PREFIX = cleaned_months.PARTITION_PREFIX.format(month=MONTH)
SUMMARY = cleaned_months.SUMMARY_KEY
RECEIPT = cleaned_months.RECEIPT_KEY
AMOUNT = pa.decimal128(12, 2)
PARTS = (
    pa.table({
        "trip_distance": [1.5, 0.0],
        "fare_amount": pa.array([Decimal("12.50"), Decimal("-3.00")], AMOUNT),
    }),
    pa.table({
        "trip_distance": [7.25],
        "fare_amount": pa.array([Decimal("31.10")], AMOUNT),
    }),
)


def rewrite(root, template, change):
    """Apply a change to a marker of the test month."""
    path = root / BUCKET / template.format(month=MONTH)
    document = json.loads(path.read_text())
    change(document)
    path.write_text(json.dumps(document))


def objects(root):
    """Return the objects that the receipt of the test month lists."""
    path = root / BUCKET / RECEIPT.format(month=MONTH)
    return json.loads(path.read_text())["cleaned"]["objects"]


@pytest.fixture
def lake(tmp_path):
    """Publish one certified month in a local bucket."""
    publish(tmp_path, MONTH, PARTS)
    return tmp_path, pafs.SubTreeFileSystem(str(tmp_path),
                                            pafs.LocalFileSystem())


def test_read_lists_only_the_receipt_files(lake, monkeypatch):
    root, filesystem = lake
    for decoy in ("nyc_cleaned/_staging_2026-06/part-00000.parquet",
                  "nyc_cleaned/yellow_tripdata/source_month=2026-05/"
                  "part-00000.parquet"):
        (root / BUCKET / decoy).parent.mkdir(parents=True)
        pq.write_table(PARTS[0], root / BUCKET / decoy)
    requested = []
    read_table = pq.read_table

    def record(paths, **options):
        requested.append(list(paths))
        return read_table(paths, **options)

    monkeypatch.setattr(cleaned_months.pq, "read_table", record)
    table = cleaned_months.read_month(MONTH, filesystem, BUCKET)
    assert requested == [[f"{BUCKET}/{o['key']}" for o in objects(root)]]
    assert table.column_names == ["trip_distance", "fare_amount",
                                  "source_month"]
    assert table.num_rows == 3
    assert table.column("source_month").to_pylist() == [MONTH] * 3
    for listed in objects(root):
        stored = pq.read_schema(root / BUCKET / listed["key"])
        assert "source_month" not in stored.names


def test_certified_returns_the_receipt(lake):
    root, filesystem = lake
    receipt = cleaned_months.certified(MONTH, filesystem, BUCKET)
    assert receipt["cleaned"]["objects"] == objects(root)


@pytest.mark.parametrize("template", [SUMMARY, RECEIPT])
def test_missing_marker(lake, template):
    root, filesystem = lake
    (root / BUCKET / template.format(month=MONTH)).unlink()
    with pytest.raises(FileNotFoundError):
        cleaned_months.certified(MONTH, filesystem, BUCKET)
    with pytest.raises(FileNotFoundError):
        cleaned_months.read_month(MONTH, filesystem, BUCKET)


@pytest.mark.parametrize("change", [
    lambda d: d.update(contractVersion=2),
    lambda d: d["source"].update(sha256="c" * 64),
    lambda d: d["reference"].update(lookupSha256="d" * 64),
], ids=["contract", "source", "reference"])
def test_input_mismatch(lake, change):
    root, filesystem = lake
    rewrite(root, RECEIPT, change)
    with pytest.raises(ValueError, match="not usable"):
        cleaned_months.read_month(MONTH, filesystem, BUCKET)


def test_accepted_rows_differ_from_cleaned_rows(lake):
    root, filesystem = lake
    rewrite(root, SUMMARY, lambda d: d["rows"].update(accepted=4))
    with pytest.raises(ValueError, match="not usable"):
        cleaned_months.read_month(MONTH, filesystem, BUCKET)


def test_extra_stored_file(lake):
    root, filesystem = lake
    pq.write_table(PARTS[1], root / BUCKET / f"{PREFIX}part-00002.parquet")
    with pytest.raises(ValueError, match="not usable"):
        cleaned_months.read_month(MONTH, filesystem, BUCKET)


def test_missing_listed_file(lake):
    root, filesystem = lake
    (root / BUCKET / objects(root)[1]["key"]).unlink()
    with pytest.raises(ValueError, match="not usable"):
        cleaned_months.read_month(MONTH, filesystem, BUCKET)


def test_listed_file_removed_during_read(lake, monkeypatch):
    root, filesystem = lake
    read_table = pq.read_table

    def remove_then_read(paths, **options):
        (root / BUCKET / objects(root)[1]["key"]).unlink()
        return read_table(paths, **options)

    monkeypatch.setattr(cleaned_months.pq, "read_table", remove_then_read)
    with pytest.raises(ValueError, match="missing"):
        cleaned_months.read_month(MONTH, filesystem, BUCKET)


def test_size_mismatch(lake):
    root, filesystem = lake
    rewrite(root, RECEIPT,
            lambda d: d["cleaned"]["objects"][0].update(bytes=1))
    with pytest.raises(ValueError, match="not usable"):
        cleaned_months.read_month(MONTH, filesystem, BUCKET)


def test_key_listed_twice(lake):
    root, filesystem = lake
    first = objects(root)[0]
    rewrite(root, RECEIPT, lambda d: d["cleaned"]["objects"].append(first))
    with pytest.raises(ValueError, match="twice"):
        cleaned_months.read_month(MONTH, filesystem, BUCKET)


def test_listed_key_outside_the_prefix(lake):
    root, filesystem = lake
    moved = "nyc_cleaned/yellow_tripdata/part-00001.parquet"
    (root / BUCKET / objects(root)[1]["key"]).rename(root / BUCKET / moved)
    rewrite(root, RECEIPT,
            lambda d: d["cleaned"]["objects"][1].update(key=moved))
    with pytest.raises(ValueError, match="not usable"):
        cleaned_months.read_month(MONTH, filesystem, BUCKET)


@pytest.mark.parametrize("template, change", [
    (SUMMARY, lambda d: d.update(sourceMonth="2026-05")),
    (RECEIPT, lambda d: d.update(sourceMonth="2026-05")),
    (RECEIPT, lambda d: d["cleaned"].update(
        partitionKey=cleaned_months.PARTITION_PREFIX.format(
            month="2026-05"))),
], ids=["summary-month", "receipt-month", "partition-key"])
def test_markers_of_another_month(lake, template, change):
    root, filesystem = lake
    rewrite(root, template, change)
    with pytest.raises(ValueError, match="another month or partition"):
        cleaned_months.read_month(MONTH, filesystem, BUCKET)


@pytest.mark.parametrize("change", [
    lambda d: d.pop("reference"),
    lambda d: d["cleaned"].pop("rows"),
], ids=["reference", "rows"])
def test_incomplete_receipt(lake, change):
    root, filesystem = lake
    rewrite(root, RECEIPT, change)
    with pytest.raises(ValueError, match="incomplete"):
        cleaned_months.read_month(MONTH, filesystem, BUCKET)


@pytest.mark.parametrize("stored", [False, True],
                         ids=["empty-partition", "files-stored"])
def test_receipt_lists_no_file(lake, stored):
    root, filesystem = lake
    if not stored:
        for listed in objects(root):
            (root / BUCKET / listed["key"]).unlink()
    rewrite(root, RECEIPT, lambda d: d["cleaned"].update(objects=[], rows=0))
    rewrite(root, SUMMARY, lambda d: d["rows"].update(accepted=0))
    with pytest.raises(ValueError, match=f"receipt of {MONTH} lists no file"):
        cleaned_months.certified(MONTH, filesystem, BUCKET)
    with pytest.raises(ValueError, match=f"receipt of {MONTH} lists no file"):
        cleaned_months.read_month(MONTH, filesystem, BUCKET)


@pytest.mark.parametrize("change", [
    lambda d: d["cleaned"].pop("objects"),
    lambda d: d["cleaned"].update(objects=None),
    lambda d: d["cleaned"].update(objects={}),
    lambda d: d["cleaned"].update(objects=PREFIX),
    lambda d: d["cleaned"].update(objects=2),
], ids=["missing", "null", "object", "string", "number"])
def test_objects_not_a_list(lake, change):
    root, filesystem = lake
    rewrite(root, RECEIPT, change)
    with pytest.raises(ValueError, match=f"receipt of {MONTH} lists no file"):
        cleaned_months.read_month(MONTH, filesystem, BUCKET)


@pytest.mark.parametrize("change", [
    lambda o: o["key"],
    lambda o: [o["key"], o["bytes"]],
    lambda o: None,
    lambda o: {"bytes": o["bytes"]},
    lambda o: {**o, "key": None},
    lambda o: {**o, "key": 1},
    lambda o: {"key": o["key"]},
    lambda o: {**o, "bytes": str(o["bytes"])},
    lambda o: {**o, "bytes": float(o["bytes"])},
    lambda o: {**o, "bytes": True},
    lambda o: {**o, "bytes": 0},
    lambda o: {**o, "bytes": -o["bytes"]},
], ids=["string-entry", "list-entry", "null-entry", "key-missing",
        "key-null", "key-number", "bytes-missing", "bytes-string",
        "bytes-float", "bytes-bool", "bytes-zero", "bytes-negative"])
def test_malformed_entry(lake, change):
    root, filesystem = lake

    def replace_first(receipt):
        listed = receipt["cleaned"]["objects"]
        listed[0] = change(listed[0])

    rewrite(root, RECEIPT, replace_first)
    with pytest.raises(ValueError,
                       match=f"receipt of {MONTH} lists a file without"):
        cleaned_months.read_month(MONTH, filesystem, BUCKET)


@pytest.mark.parametrize("rows, accepted", [
    ("3", "3"), (3.0, 3.0), (True, True), (None, None), (-1, -1),
    ("3", 3), (3, -3),
], ids=["string", "float", "bool", "null", "negative", "receipt-only",
        "summary-only"])
def test_row_counts_not_integers(lake, rows, accepted):
    root, filesystem = lake
    rewrite(root, RECEIPT, lambda d: d["cleaned"].update(rows=rows))
    rewrite(root, SUMMARY, lambda d: d["rows"].update(accepted=accepted))
    with pytest.raises(ValueError,
                       match=f"row counts of {MONTH} are not integers"):
        cleaned_months.read_month(MONTH, filesystem, BUCKET)


def test_month_without_rows(tmp_path):
    publish(tmp_path, MONTH, (PARTS[0].slice(0, 0),))
    filesystem = pafs.SubTreeFileSystem(str(tmp_path), pafs.LocalFileSystem())
    receipt = cleaned_months.certified(MONTH, filesystem, BUCKET)
    assert receipt["cleaned"]["rows"] == 0
    assert receipt["cleaned"]["objects"] == objects(tmp_path)
    assert len(objects(tmp_path)) == 1
    table = cleaned_months.read_month(
        MONTH, filesystem, BUCKET, columns=["fare_amount", "source_month"])
    assert table.num_rows == 0
    assert table.column_names == ["fare_amount", "source_month"]
    assert table.schema.field("fare_amount").type == AMOUNT


def test_receipt_replaced_between_the_checks(lake, monkeypatch):
    root, filesystem = lake
    read_table = pq.read_table

    def replace_then_read(paths, **options):
        rewrite(root, RECEIPT,
                lambda d: d.update(completedAt="2026-12-11T09:00:00Z"))
        return read_table(paths, **options)

    monkeypatch.setattr(cleaned_months.pq, "read_table", replace_then_read)
    with pytest.raises(ValueError, match="changed while it was read"):
        cleaned_months.read_month(MONTH, filesystem, BUCKET)


def test_columns_projection(lake):
    _, filesystem = lake
    table = cleaned_months.read_month(
        MONTH, filesystem, BUCKET, columns=["fare_amount", "source_month"])
    assert table.column_names == ["fare_amount", "source_month"]
    assert table.column("fare_amount").to_pylist() == [
        Decimal("12.50"), Decimal("-3.00"), Decimal("31.10")]
    alone = cleaned_months.read_month(
        MONTH, filesystem, BUCKET, columns=["trip_distance"])
    assert alone.column_names == ["trip_distance"]


@pytest.mark.parametrize("month", [
    "2026-6", "2026-13", "2026-00", "26-06", "2026-06-01", " 2026-06",
    "2026/06", "２０２６-06", 202606, None,
])
def test_invalid_month(tmp_path, month):
    filesystem = pafs.SubTreeFileSystem(str(tmp_path), pafs.LocalFileSystem())
    with pytest.raises(ValueError, match="YYYY-MM"):
        cleaned_months.certified(month, filesystem, BUCKET)
    with pytest.raises(ValueError, match="YYYY-MM"):
        cleaned_months.read_month(month, filesystem, BUCKET)


def test_s3_settings_from_the_environment(monkeypatch):
    monkeypatch.setenv("S3_ENDPOINT", "https://lake.example:9443")
    monkeypatch.setenv("S3_ACCESS_KEY", "reader")
    monkeypatch.setenv("S3_SECRET_KEY", "reader-secret")
    monkeypatch.setenv("S3_BUCKET", "other-bucket")
    filesystem, bucket = cleaned_months.from_environment()
    assert filesystem == pafs.S3FileSystem(
        access_key="reader", secret_key="reader-secret",
        endpoint_override="lake.example:9443", scheme="https",
        region="us-east-1")
    assert bucket == "other-bucket"


def test_s3_settings_defaults(monkeypatch):
    for name in ("S3_ENDPOINT", "S3_ACCESS_KEY", "S3_SECRET_KEY",
                 "S3_BUCKET"):
        monkeypatch.delenv(name, raising=False)
    filesystem, bucket = cleaned_months.from_environment()
    expected = {"access_key": "rustfsadmin", "secret_key": "rustfsadmin",
                "endpoint_override": "localhost:9000", "scheme": "http",
                "region": "us-east-1"}
    assert filesystem == pafs.S3FileSystem(**expected)
    assert filesystem != pafs.S3FileSystem(
        **{**expected, "endpoint_override": "localhost:9001"})
    assert filesystem != pafs.S3FileSystem(
        **{**expected, "access_key": "other"})
    assert bucket == "nyc-taxi"


@pytest.mark.parametrize("endpoint", [
    "localhost:9000", "ftp://localhost:9000", "http://",
])
def test_invalid_endpoint(endpoint):
    with pytest.raises(ValueError, match="S3_ENDPOINT"):
        cleaned_months.from_environment({"S3_ENDPOINT": endpoint})
