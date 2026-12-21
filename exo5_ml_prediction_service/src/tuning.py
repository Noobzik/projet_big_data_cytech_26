"""Hyperparameter tuning for model selection."""

from __future__ import annotations

from typing import Any, Dict, Tuple

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_squared_error


# Hyperparameter grids for Random Forest
RF_GRID = [
    # Conservative: low memory, good baseline
    {
        "n_estimators": 50,
        "max_depth": 10,
        "min_samples_split": 20,
        "min_samples_leaf": 10,
        "random_state": 42,
        "n_jobs": -1,
    },
    # Balanced: moderate depth
    {
        "n_estimators": 100,
        "max_depth": 15,
        "min_samples_split": 10,
        "min_samples_leaf": 5,
        "random_state": 42,
        "n_jobs": -1,
    },
    # Slightly deeper, fewer trees
    {
        "n_estimators": 150,
        "max_depth": 20,
        "min_samples_split": 8,
        "min_samples_leaf": 5,
        "random_state": 42,
        "n_jobs": -1,
    },
    # Minimal: very constrained to avoid overfitting
    {
        "n_estimators": 80,
        "max_depth": 12,
        "min_samples_split": 15,
        "min_samples_leaf": 8,
        "random_state": 42,
        "n_jobs": -1,
    },
]

# Single config for Linear Regression (no tuning needed)
LINEAR_PARAMS = {}


def tune_random_forest(
    features_train: pd.DataFrame,
    target_train: pd.Series,
    features_val: pd.DataFrame,
    target_val: pd.Series,
) -> Tuple[RandomForestRegressor, Dict[str, Any]]:
    """Grid-search Random Forest hyperparameters using validation RMSE.

    Parameters
    ----------
    features_train : pd.DataFrame
        Training features.
    target_train : pd.Series
        Training target.
    features_val : pd.DataFrame
        Validation features.
    target_val : pd.Series
        Validation target.

    Returns
    -------
    best_model : fitted RandomForestRegressor
    best_params : dict of hyperparameters
    """
    best_rmse = float('inf')
    best_model = None
    best_params = None

    for i, params in enumerate(RF_GRID):
        model = RandomForestRegressor(**params)
        model.fit(features_train, target_train)
        preds = model.predict(features_val)
        rmse = np.sqrt(mean_squared_error(target_val, preds))

        print(f'  Grid {i+1}/{len(RF_GRID)}: depth={params["max_depth"]}, '
              f'n_est={params["n_estimators"]} -> RMSE={rmse:.4f}')

        if rmse < best_rmse:
            best_rmse = rmse
            best_model = model
            best_params = params

    print(f'  Best: RMSE={best_rmse:.4f}, params={best_params}')
    return best_model, best_params


def tune_model(
    model_name: str,
    features_train: pd.DataFrame,
    target_train: pd.Series,
    features_val: pd.DataFrame,
    target_val: pd.Series,
) -> Tuple[Any, Dict[str, float]]:
    """Train a model, optionally tuning hyperparameters.

    Parameters
    ----------
    model_name : str
        Model name.  "random_forest" triggers grid search;
        "linear" trains with default parameters.
    features_train : pd.DataFrame
        Training features.
    target_train : pd.Series
        Training target.
    features_val : pd.DataFrame
        Validation features.
    target_val : pd.Series
        Validation target.

    Returns
    -------
    model : fitted estimator
    metrics : dict with rmse, mae, r2
    """
    if model_name == 'random_forest':
        model, best_params = tune_random_forest(
            features_train, target_train, features_val, target_val
        )
        # Save best params as attribute for reproducibility
        model.best_params = best_params
    elif model_name == 'linear':
        model = LinearRegression(**LINEAR_PARAMS)
        model.fit(features_train, target_train)
    elif model_name == 'random_forest_with_distance':
        model, best_params = tune_random_forest(
            features_train, target_train, features_val, target_val
        )
        model.best_params = best_params
    else:
        raise ValueError(f'Unknown model for tuning: {model_name}')

    preds = model.predict(features_val)
    ss_res = float(((target_val - preds) ** 2).sum())
    ss_tot = float(((target_val - target_val.mean()) ** 2).sum())
    r2 = float(1 - ss_res / ss_tot) if ss_tot else 0.0

    metrics = {
        'rmse': float(np.sqrt(mean_squared_error(target_val, preds))),
        'mae': float((target_val - preds).abs().mean()),
        'r2': r2,
    }

    print(f'  {model_name}: RMSE={metrics["rmse"]:.2f}, MAE={metrics["mae"]:.2f}')
    print(f'  R2={metrics["r2"]:.4f}')
    return model, metrics
