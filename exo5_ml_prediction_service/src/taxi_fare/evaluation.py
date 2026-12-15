"""Découpage temporel et métriques d'évaluation.

Validation temporelle (décision du groupe) : on entraîne sur des mois
passés et on teste sur le mois suivant, comme en production où le modèle
prédit des courses futures. Découpage proposé, à confirmer par le groupe :
entraînement octobre 2024 → février 2025, test mars 2025.
"""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np
import pandas as pd
from sklearn.metrics import (
    mean_absolute_error,
    median_absolute_error,
    r2_score,
    root_mean_squared_error,
)

TRAIN_MONTHS = ("2024-10", "2024-11", "2024-12", "2025-01", "2025-02")
TEST_MONTHS = ("2025-03",)
TARGET_RMSE = 10.0
"""Objectif fixé par le groupe : RMSE < 10 $ sur le mois de test."""


def trip_months(trips: pd.DataFrame) -> pd.Series:
    """Donne le mois (``AAAA-MM``) de prise en charge de chaque course.

    Parameters
    ----------
    trips : pandas.DataFrame
        Courses avec ``pickup_datetime``.

    Returns
    -------
    pandas.Series
        Mois au format ``AAAA-MM``.
    """
    return trips["pickup_datetime"].dt.strftime("%Y-%m")


def split_by_month(
    trips: pd.DataFrame,
    test_months: Iterable[str] = TEST_MONTHS,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Sépare les courses en entraînement (avant) et test (mois donnés).

    Parameters
    ----------
    trips : pandas.DataFrame
        Courses avec ``pickup_datetime``.
    test_months : iterable of str, default TEST_MONTHS
        Mois réservés au test.

    Returns
    -------
    train : pandas.DataFrame
        Courses antérieures au premier mois de test.
    test : pandas.DataFrame
        Courses des mois de test.

    Raises
    ------
    ValueError
        Si aucun mois de test n'est donné.
    """
    test_months = sorted(test_months)
    if not test_months:
        raise ValueError("Au moins un mois de test est nécessaire")
    months = trip_months(trips)
    test = trips.loc[months.isin(test_months)]
    train = trips.loc[months < test_months[0]]
    return train, test


def regression_metrics(y_true, y_pred) -> dict[str, float]:
    """Calcule les métriques de régression du projet.

    Parameters
    ----------
    y_true : array-like
        Prix réels.
    y_pred : array-like
        Prix prédits.

    Returns
    -------
    dict of str to float
        ``rmse`` (métrique principale), ``mae``, ``median_ae``, ``r2`` et
        ``biais`` (erreur moyenne, positive si le modèle surestime).
    """
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    metrics = _error_metrics(y_true, y_pred)
    metrics["r2"] = float(r2_score(y_true, y_pred))
    return metrics


def _error_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    """Métriques d'erreur définies même sur une seule course."""
    return {
        "rmse": float(root_mean_squared_error(y_true, y_pred)),
        "mae": float(mean_absolute_error(y_true, y_pred)),
        "median_ae": float(median_absolute_error(y_true, y_pred)),
        "biais": float(np.mean(y_pred - y_true)),
    }


def metrics_by_group(y_true, y_pred, groups) -> pd.DataFrame:
    """Calcule les métriques par sous-groupe (code tarifaire, etc.).

    Parameters
    ----------
    y_true : array-like
        Prix réels.
    y_pred : array-like
        Prix prédits.
    groups : array-like
        Groupe de chaque course, même longueur.

    Returns
    -------
    pandas.DataFrame
        Une ligne par groupe : ``courses`` puis les métriques de
        :func:`regression_metrics` (sauf ``r2``).
    """
    frame = pd.DataFrame({
        "y": np.asarray(y_true, dtype=float),
        "pred": np.asarray(y_pred, dtype=float),
        "groupe": np.asarray(groups),
    })
    rows = {}
    for name, part in frame.groupby("groupe", sort=True):
        metrics = _error_metrics(part["y"].to_numpy(), part["pred"].to_numpy())
        rows[name] = {"courses": len(part), **metrics}
    return pd.DataFrame.from_dict(rows, orient="index")
