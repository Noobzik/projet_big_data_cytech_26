"""Publish cleaned months in a local bucket for the tests."""

import json

import pyarrow.parquet as pq

import cleaned_months

BUCKET = "nyc-taxi"


def publish(root, month, parts):
    """Write the parts of a month, then its summary and its receipt."""
    prefix = cleaned_months.PARTITION_PREFIX.format(month=month)
    objects = []
    for index, part in enumerate(parts):
        key = f"{prefix}part-{index:05d}.parquet"
        path = root / BUCKET / key
        path.parent.mkdir(parents=True, exist_ok=True)
        pq.write_table(part, path)
        objects.append({"key": key, "bytes": path.stat().st_size})
    rows = sum(part.num_rows for part in parts)
    inputs = {
        "contractVersion": 1,
        "source": {"sha256": "a" * 64},
        "reference": {"lookupSha256": "b" * 64},
    }
    summary = {"formatVersion": 1, "sourceMonth": month, **inputs,
               "rows": {"read": rows, "accepted": rows, "rejected": 0}}
    receipt = {"formatVersion": 1, "sourceMonth": month, **inputs,
               "rows": {"accepted": rows},
               "cleaned": {"partitionKey": prefix, "rows": rows,
                           "objects": objects},
               "completedAt": "2026-12-10T16:31:06Z"}
    markers = ((cleaned_months.RECEIPT_KEY, receipt),
               (cleaned_months.SUMMARY_KEY, summary))
    for template, document in markers:
        path = root / BUCKET / template.format(month=month)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(document))
