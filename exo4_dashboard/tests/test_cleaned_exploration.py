"""Check that the exploration notebook profiles only reconciled months."""

import ast
from datetime import datetime
from decimal import Decimal
import importlib.util
from pathlib import Path

import pyarrow as pa
import pyarrow.fs as pafs
import pytest

import cleaned_months
from conftest import BUCKET, publish

NOTEBOOK = (Path(__file__).resolve().parents[1] / "notebooks"
            / "cleaned_exploration.py")
MONTHS = ("2026-05", "2026-06", "2026-07")
PROFILES = {f"bq{number:02d}" for number in range(1, 13)} | {"references"}
READERS = {"per_file", "read"}
AMOUNT = pa.decimal128(12, 2)
TRIP = pa.table({
    "tpep_pickup_datetime": pa.array([datetime(2026, 6, 1, 8)],
                                     pa.timestamp("us")),
    "passenger_count": pa.array([1], pa.int64()),
    "trip_distance": [2.5],
    "RatecodeID": pa.array([1], pa.int64()),
    "store_and_fwd_flag": ["N"],
    "PULocationID": pa.array([132], pa.int32()),
    "payment_type": pa.array([1], pa.int64()),
    "total_amount": pa.array([Decimal("20.00")], AMOUNT),
    "congestion_surcharge": pa.array([Decimal("2.50")], AMOUNT),
    "airport_fee": pa.array([Decimal("0.00")], AMOUNT),
    "quality_flags": pa.array([[]], pa.list_(pa.string())),
})


def cells():
    """Return the references, definitions, and source of each cell."""
    source = NOTEBOOK.read_text()
    found = []
    for node in ast.parse(source).body:
        if not (isinstance(node, ast.FunctionDef) and any(
                ast.unparse(decorator) == "app.cell"
                for decorator in node.decorator_list)):
            continue
        returned = node.body[-1].value
        if isinstance(returned, ast.Tuple):
            returned = returned.elts
        else:
            returned = [] if returned is None else [returned]
        found.append(({argument.arg for argument in node.args.args},
                      {name.id for name in returned},
                      ast.get_source_segment(source, node)))
    return found


def ancestors(index, found):
    """Return the cells whose definitions a cell needs, transitively."""
    result, pending = set(), [index]
    while pending:
        refs = found[pending.pop()][0]
        for other, (_, defs, _) in enumerate(found):
            if defs & refs and other not in result:
                result.add(other)
                pending.append(other)
    return result


def test_no_assert_statement():
    tree = ast.parse(NOTEBOOK.read_text())
    assert [node.lineno for node in ast.walk(tree)
            if isinstance(node, ast.Assert)] == []


def test_profiles_descend_from_the_reconciliation():
    found = cells()
    reconciliation, = [index for index, (_, _, source) in enumerate(found)
                       if "## Reconciliation" in source]
    profiles = [index for index, (_, defs, _) in enumerate(found)
                if defs & PROFILES]
    assert len(profiles) == len(PROFILES)
    for profile in profiles:
        assert reconciliation in ancestors(profile, found)
    used = set().union(*(found[index][0] for index in profiles))
    assert READERS <= used
    assert [index for index, (_, defs, _) in enumerate(found)
            if defs & READERS] == [reconciliation]
    certifying = [index for index, (refs, _, _) in enumerate(found)
                  if "cleaned_months" in refs]
    assert used & set().union(*(found[index][1] for index in certifying)) \
        == set()


def test_reconciliation_failure_stops_the_notebook(tmp_path, monkeypatch):
    for month in MONTHS:
        publish(tmp_path, month, (TRIP,))
    filesystem = pafs.SubTreeFileSystem(str(tmp_path), pafs.LocalFileSystem())
    monkeypatch.setattr(cleaned_months, "from_environment",
                        lambda: (filesystem, BUCKET))
    reads = []
    read_month = cleaned_months.read_month

    def record(month, *arguments):
        reads.append(month)
        return read_month(month, *arguments)

    monkeypatch.setattr(cleaned_months, "read_month", record)
    spec = importlib.util.spec_from_file_location("cleaned_exploration",
                                                  NOTEBOOK)
    notebook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(notebook)
    with pytest.raises(ValueError) as failure:
        notebook.app.run()
    message = str(failure.value)
    assert message.startswith(
        "the reconciliation differs from the recorded values: ")
    assert "Rows (2026-05): expected 4090836, measured 1;" in message
    assert reads == list(MONTHS)
