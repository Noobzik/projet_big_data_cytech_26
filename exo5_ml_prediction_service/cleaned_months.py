"""Read the certified cleaned months of the data lake.

Interface I9 of the architecture makes a cleaned month usable only when four
checks pass. Its ``summary.json`` and its ``publication.json`` both exist.
They agree on ``contractVersion``, ``source.sha256``, and
``reference.lookupSha256``. ``rows.accepted`` of the summary equals
``cleaned.rows`` of the receipt. The files stored under the cleaned
partition of the month are exactly the ``cleaned.objects`` of the receipt,
with the same keys and sizes.

The functions follow the reference reader of the validation guide. Marker keys
and the partition prefix come from the requested month, never from the
receipt. The receipt lists at least one file, each with a string key and a
size in bytes above 0, and ``rows.accepted`` and ``cleaned.rows`` are
integers of at least 0. A month without rows stays usable: its receipt lists
one Parquet file with the schema and no row, and both counts are 0. A read
opens exactly the files that the receipt lists, never the partition
directory, and runs the checks again afterwards. A missing marker raises
``FileNotFoundError``. Every other failure raises ``ValueError``.
"""

import json
import os
import re
from urllib.parse import urlsplit

import pyarrow.fs as pafs
import pyarrow.parquet as pq

SUMMARY_KEY = ("nyc_metadata/tlc/validation/v1/source_month={month}/"
               "summary.json")
RECEIPT_KEY = ("nyc_metadata/tlc/cleaned/v1/source_month={month}/"
               "publication.json")
PARTITION_PREFIX = "nyc_cleaned/yellow_tripdata/source_month={month}/"
MONTH_PATTERN = re.compile(r"[0-9]{4}-(0[1-9]|1[0-2])")


def from_environment(environ=None):
    """Build the RustFS filesystem and bucket from the S3 variables.

    Parameters
    ----------
    environ : mapping of str to str, optional
        Variables to read. The process environment is used when omitted.
        ``S3_ENDPOINT`` defaults to ``http://localhost:9000``,
        ``S3_ACCESS_KEY`` and ``S3_SECRET_KEY`` to ``rustfsadmin``,
        and ``S3_BUCKET`` to ``nyc-taxi``.

    Returns
    -------
    filesystem : pyarrow.fs.S3FileSystem
        Filesystem with path-style access to the endpoint and the signing
        region ``us-east-1``.
    bucket : str
        Bucket that holds the cleaned months.

    Raises
    ------
    ValueError
        If ``S3_ENDPOINT`` is not an HTTP or HTTPS URL with a host.
    """
    environ = os.environ if environ is None else environ
    endpoint = urlsplit(environ.get("S3_ENDPOINT", "http://localhost:9000"))
    if endpoint.scheme not in ("http", "https") or not endpoint.netloc:
        raise ValueError(
            "S3_ENDPOINT must be an http or https URL with a host")
    filesystem = pafs.S3FileSystem(
        access_key=environ.get("S3_ACCESS_KEY", "rustfsadmin"),
        secret_key=environ.get("S3_SECRET_KEY", "rustfsadmin"),
        endpoint_override=endpoint.netloc,
        scheme=endpoint.scheme,
        region="us-east-1",
    )
    return filesystem, environ.get("S3_BUCKET", "nyc-taxi")


def certified(month, filesystem, bucket):
    """Apply the four reader checks to a month and return its receipt.

    Parameters
    ----------
    month : str
        Requested month, written ``YYYY-MM``.
    filesystem : pyarrow.fs.FileSystem
        Filesystem that holds the bucket.
    bucket : str
        Bucket of the data lake.

    Returns
    -------
    dict
        Publication receipt of the month, as read from ``publication.json``.

    Raises
    ------
    FileNotFoundError
        If the summary or the receipt of the month does not exist.
    ValueError
        If the month is not written ``YYYY-MM``, if the markers describe
        another month or partition, if the receipt lists no file, a file
        without a string key and a size above 0, or a file twice, if a row
        count is not an integer of at least 0, or if another check fails.
    """
    _require_month(month)
    summary = _marker(filesystem, bucket, SUMMARY_KEY.format(month=month))
    receipt = _marker(filesystem, bucket, RECEIPT_KEY.format(month=month))
    prefix = PARTITION_PREFIX.format(month=month)
    try:
        if (summary["sourceMonth"] != month
                or receipt["sourceMonth"] != month
                or receipt["cleaned"]["partitionKey"] != prefix):
            raise ValueError(
                f"the markers of {month} describe another month or partition")
        listed = _listed(receipt["cleaned"], bucket, month)
        accepted = summary["rows"]["accepted"]
        rows = receipt["cleaned"]["rows"]
        if not _count(accepted) or not _count(rows):
            raise ValueError(
                f"the row counts of {month} are not integers of at least 0")
        selector = pafs.FileSelector(
            f"{bucket}/{prefix}", allow_not_found=True, recursive=True)
        stored = {i.path: i.size
                  for i in filesystem.get_file_info(selector)
                  if i.type == pafs.FileType.File}
        if (_inputs(summary) != _inputs(receipt) or accepted != rows
                or stored != listed):
            raise ValueError(f"{month} is not usable")
    except (KeyError, TypeError) as error:
        raise ValueError(f"the markers of {month} are incomplete") from error
    return receipt


def read_month(month, filesystem, bucket, columns=None):
    """Read the files that the receipt of a certified month lists.

    Parameters
    ----------
    month : str
        Requested month, written ``YYYY-MM``.
    filesystem : pyarrow.fs.FileSystem
        Filesystem that holds the bucket.
    bucket : str
        Bucket of the data lake.
    columns : list of str, optional
        Published columns to read, in the order of the result. Every column
        is read when omitted. ``source_month`` comes from the partition
        path of each file.

    Returns
    -------
    pyarrow.Table
        Rows of the listed files, with the requested columns. A month
        without rows returns a table with these columns and no row.

    Raises
    ------
    FileNotFoundError
        If a marker of the month does not exist.
    ValueError
        If a check fails before or after the read, if a listed file is
        missing, or if the receipt changed while the files were read.
    """
    receipt = certified(month, filesystem, bucket)
    paths = [f"{bucket}/{o['key']}" for o in receipt["cleaned"]["objects"]]
    try:
        table = pq.read_table(paths, filesystem=filesystem, columns=columns)
    except FileNotFoundError as error:
        raise ValueError(f"a listed file of {month} is missing") from error
    if certified(month, filesystem, bucket) != receipt:
        raise ValueError(f"{month} changed while it was read")
    return table


def _require_month(month):
    if not isinstance(month, str) or not MONTH_PATTERN.fullmatch(month):
        raise ValueError(f"a month is written YYYY-MM, not {month!r}")


def _marker(filesystem, bucket, key):
    with filesystem.open_input_stream(f"{bucket}/{key}") as stream:
        return json.loads(stream.read())


def _listed(cleaned, bucket, month):
    objects = cleaned.get("objects")
    if not isinstance(objects, list) or not objects:
        raise ValueError(f"the receipt of {month} lists no file")
    for entry in objects:
        if (not isinstance(entry, dict)
                or not isinstance(entry.get("key"), str)
                or not _count(entry.get("bytes")) or entry["bytes"] == 0):
            raise ValueError(
                f"the receipt of {month} lists a file without a string key "
                "and a size above 0")
    keys = [entry["key"] for entry in objects]
    if len(set(keys)) != len(keys):
        raise ValueError(f"the receipt of {month} lists a file twice")
    return {f"{bucket}/{entry['key']}": entry["bytes"] for entry in objects}


def _count(value):
    return (isinstance(value, int) and not isinstance(value, bool)
            and value >= 0)


def _inputs(document):
    return (document["contractVersion"], document["source"]["sha256"],
            document["reference"]["lookupSha256"])
