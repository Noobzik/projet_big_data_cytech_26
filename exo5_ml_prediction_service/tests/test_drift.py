"""Tests du rapport de dérive Evidently."""

import json
from datetime import datetime

import pytest

from conftest import make_trip, trips_table
from taxi_fare import drift
from taxi_fare.loader import to_pandas

pytestmark = pytest.mark.filterwarnings("ignore")


def trips(month, fee, count=60):
    """Courses d'un mois, avec un montant de péage donné."""
    return to_pandas(trips_table([
        make_trip(
            pickup_datetime=datetime(2025, month, 1 + i % 28, 8 + i % 12),
            dropoff_datetime=datetime(2025, month, 1 + i % 28,
                                      8 + i % 12, 25),
            trip_distance=1.0 + i % 7,
            do_location_id=230 + i % 9,
            cbd_congestion_fee=fee,
        )
        for i in range(count)
    ]))


def test_drift_frame_colonnes_et_types():
    frame = drift.drift_frame(trips(1, 0.75))
    expected = drift.NUMERIC_COLUMNS + drift.CATEGORICAL_COLUMNS
    assert list(frame.columns) == list(expected)
    assert len(expected) == 25
    assert all(frame[c].dtype == float for c in drift.NUMERIC_COLUMNS)
    assert all(frame[c].dtype == object for c in drift.CATEGORICAL_COLUMNS)


def test_peage_detecte_comme_derive():
    reference = drift.drift_frame(trips(1, 0.0))
    current = drift.drift_frame(trips(2, 0.75))
    summary = drift.summarize(drift.run_report(reference, current))
    by_column = {c["column"]: c for c in summary["columns"]}
    assert len(by_column) == 25
    assert by_column["cbd_congestion_fee"]["drift"]
    assert not by_column["trip_distance"]["drift"]
    scores = [c["score"] for c in summary["columns"]]
    assert scores == sorted(scores, reverse=True)
    assert 0 < summary["share_drifted"] < 1


@pytest.mark.parametrize("method, score, expected", [
    ("Wasserstein distance (normed)", 0.3, True),
    ("Jensen-Shannon distance", 0.05, False),
    ("K-S p_value", 0.01, True),
    ("chi-square p_value", 0.2, False),
])
def test_seuil_selon_la_methode(method, score, expected):
    assert drift._is_drift(method, score, 0.1 if "p_value" not in method
                           else 0.05) is expected


def test_main_ecrit_html_et_json(local_clean, tmp_path):
    out = tmp_path / "reports"
    assert drift.main([
        "--reference-months", "2024-12", "--current-months", "2025-01",
        "--fraction", "1", "--source", str(local_clean),
        "--output", str(out),
    ]) == 0
    assert (out / f"{drift.REPORT_NAME}.html").stat().st_size > 0
    summary = json.loads(
        (out / f"{drift.REPORT_NAME}.json").read_text("utf-8"))
    assert summary["n_reference"] == 10 and summary["n_current"] == 30
    assert summary["reference_months"] == ["2024-12"]
    assert len(summary["columns"]) == 25
