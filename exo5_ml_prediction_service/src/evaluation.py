"""Evaluation and metric reporting."""

from __future__ import annotations

from typing import Dict

import json
from pathlib import Path

import numpy as np
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score


def compute_metrics(
    y_true,
    y_pred,
    target_name: str = 'total_amount',
) -> Dict[str, float]:
    """Compute RMSE, MAE, and R2 for a single target.

    Parameters
    ----------
    y_true : array-like
        Ground truth values.
    y_pred : array-like
        Predicted values.
    target_name : str
        Name of the target for labeling.

    Returns
    -------
    dict with rmse, mae, r2
    """
    return {
        f'{target_name}_rmse': float(np.sqrt(mean_squared_error(y_true, y_pred))),
        f'{target_name}_mae': float(mean_absolute_error(y_true, y_pred)),
        f'{target_name}_r2': float(r2_score(y_true, y_pred)),
    }


def save_results(results: Dict, path: str = 'data/results.json') -> None:
    """Save comparison results as JSON."""
    # Convert numpy types to native Python types
    def _convert(obj):
        if isinstance(obj, dict):
            return {k: _convert(v) for k, v in obj.items()}
        elif isinstance(obj, (np.integer,)):
            return int(obj)
        elif isinstance(obj, (np.floating,)):
            return float(obj)
        elif isinstance(obj, (np.ndarray,)):
            return obj.tolist()
        return obj

    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'w') as f:
        json.dump(_convert(results), f, indent=2)
    print(f'  Results saved to {path}')
