"""Tests du découpage temporel et des métriques."""

from datetime import datetime

import pandas as pd
import pytest

from taxi_fare.evaluation import (
    metrics_by_group,
    regression_metrics,
    split_by_month,
)


@pytest.fixture
def trips():
    dates = [datetime(2025, m, 15) for m in (1, 2, 3, 3, 4)]
    return pd.DataFrame({"pickup_datetime": dates, "n": range(5)})


def test_decoupage_temporel(trips):
    train, test = split_by_month(trips, ["2025-03"])
    assert train["n"].tolist() == [0, 1]
    assert test["n"].tolist() == [2, 3]


def test_decoupage_sans_mois_de_test(trips):
    with pytest.raises(ValueError):
        split_by_month(trips, [])


def test_metriques_prediction_parfaite():
    metrics = regression_metrics([10.0, 20.0, 30.0], [10.0, 20.0, 30.0])
    assert metrics["rmse"] == 0 and metrics["mae"] == 0
    assert metrics["r2"] == 1


def test_metriques_et_biais():
    metrics = regression_metrics([10.0, 20.0], [13.0, 24.0])
    assert metrics["rmse"] == pytest.approx((12.5) ** 0.5)
    assert metrics["mae"] == pytest.approx(3.5)
    assert metrics["biais"] == pytest.approx(3.5)


def test_metriques_par_groupe():
    table = metrics_by_group([10, 20, 30], [10, 25, 30], ["a", "b", "a"])
    assert table.loc["a", "courses"] == 2
    assert table.loc["a", "rmse"] == 0
    assert table.loc["b", "mae"] == 5
