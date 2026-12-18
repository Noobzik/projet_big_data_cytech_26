"""Model definitions and training logic."""

from __future__ import annotations

from pathlib import Path

from typing import Any, Dict, Tuple

import joblib
import numpy as np
import pandas as pd
import lightgbm as lgb
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score


# Model registry - name -> constructor
MODEL_REGISTRY: Dict[str, Any] = {
    'linear': lambda: LinearRegression(),
    'lightgbm': lambda: lgb.LGBMRegressor(
        n_estimators=200,
        max_depth=10,
        learning_rate=0.05,
        min_child_samples=20,
        subsample=0.8,
        colsample_bytree=0.8,
        reg_alpha=0.1,
        reg_lambda=0.1,
        random_state=42,
        n_jobs=-1,
        verbose=-1,
    ),
    'random_forest': lambda: RandomForestRegressor(
        n_estimators=100,
        max_depth=None,
        min_samples_split=10,
        min_samples_leaf=5,
        random_state=42,
        n_jobs=-1,
    ),
}


def train_model(
    name: str,
    features_train: pd.DataFrame,
    target_train: pd.Series,
    features_val: pd.DataFrame,
    target_val: pd.Series,
) -> Tuple[Any, Dict[str, float]]:
    """Train a single model and evaluate on validation data.

    Parameters
    ----------
    name : str
        Model name from MODEL_REGISTRY.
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
    model : fitted sklearn estimator
    metrics : dict with rmse, mae, r2 on validation set
    """
    model = MODEL_REGISTRY[name]()
    model.fit(features_train, target_train)

    preds = model.predict(features_val)
    metrics = {
        'rmse': float(np.sqrt(mean_squared_error(target_val, preds))),
        'mae': float(mean_absolute_error(target_val, preds)),
        'r2': float(r2_score(target_val, preds)),
    }

    print(f'  {name}: RMSE={metrics["rmse"]:.2f}, MAE={metrics["mae"]:.2f}')
    print(f'  R2={metrics["r2"]:.4f}')
    return model, metrics


def train_multi_task_model(
    features_train: pd.DataFrame,
    target_train: pd.DataFrame,
    features_val: pd.DataFrame,
    target_val: pd.DataFrame,
) -> Tuple[Any, Dict[str, float]]:
    """Train a multi-output Random Forest predicting total_amount and trip_distance.

    Parameters
    ----------
    features_train : pd.DataFrame
        Training features.
    target_train : pd.DataFrame
        Training targets with columns ['total_amount', 'trip_distance'].
    features_val : pd.DataFrame
        Validation features.
    target_val : pd.DataFrame
        Validation targets with columns ['total_amount', 'trip_distance'].

    Returns
    -------
    model : fitted multi-output RandomForestRegressor
    metrics : dict with RMSE/MAE for each target
    """
    model = RandomForestRegressor(
        n_estimators=100,
        max_depth=None,
        min_samples_split=10,
        min_samples_leaf=5,
        random_state=42,
        n_jobs=-1,
    )
    model.fit(features_train, target_train.values)

    preds = model.predict(features_val)
    metrics = {}
    for i, col in enumerate(['total_amount', 'trip_distance']):
        rmse = float(np.sqrt(mean_squared_error(target_val.iloc[:, i], preds[:, i])))
        mae = float(mean_absolute_error(target_val.iloc[:, i], preds[:, i]))
        metrics[f'{col}_rmse'] = rmse
        metrics[f'{col}_mae'] = mae
        print(f'  multi-task {col}: RMSE={rmse:.2f}, MAE={mae:.2f}')

    return model, metrics


def train_model_with_distance(
    features_train: pd.DataFrame,
    target_train: pd.Series,
    features_val: pd.DataFrame,
    target_val: pd.Series,
) -> Tuple[Any, Dict[str, float]]:
    """Train RandomForest with trip_distance as an input feature.

    Parameters
    ----------
    features_train : pd.DataFrame
        Training features (must include 'trip_distance').
    target_train : pd.Series
        Training target (total_amount).
    features_val : pd.DataFrame
        Validation features (must include 'trip_distance').
    target_val : pd.Series
        Validation target (total_amount).

    Returns
    -------
    model : fitted RandomForestRegressor
    metrics : dict with rmse, mae, r2 on validation set
    """
    model = RandomForestRegressor(
        n_estimators=100,
        max_depth=None,
        min_samples_split=10,
        min_samples_leaf=5,
        random_state=42,
        n_jobs=-1,
    )
    model.fit(features_train, target_train)

    preds = model.predict(features_val)
    metrics = {
        'rmse': float(np.sqrt(mean_squared_error(target_val, preds))),
        'mae': float(mean_absolute_error(target_val, preds)),
        'r2': float(r2_score(target_val, preds)),
    }

    print(f'  rf_with_distance: RMSE={metrics["rmse"]:.2f}, MAE={metrics["mae"]:.2f}')
    print(f'  R2={metrics["r2"]:.4f}')
    return model, metrics


def train_model_lightgbm(
    features_train: pd.DataFrame,
    target_train: pd.Series,
    features_val: pd.DataFrame,
    target_val: pd.Series,
) -> Tuple[Any, Dict[str, float]]:
    """Train a LightGBM model.

    Parameters
    ----------
    features_train : pd.DataFrame
        Training features.
    target_train : pd.Series
        Training target (total_amount).
    features_val : pd.DataFrame
        Validation features.
    target_val : pd.Series
        Validation target (total_amount).

    Returns
    -------
    model : fitted LightGBM LGBMRegressor
    metrics : dict with rmse, mae, r2 on validation set
    """
    model = lgb.LGBMRegressor(
        n_estimators=200,
        max_depth=10,
        learning_rate=0.05,
        min_child_samples=20,
        subsample=0.8,
        colsample_bytree=0.8,
        reg_alpha=0.1,
        reg_lambda=0.1,
        random_state=42,
        n_jobs=-1,
        verbose=-1,
    )
    model.fit(features_train, target_train)

    preds = model.predict(features_val)
    metrics = {
        'rmse': float(np.sqrt(mean_squared_error(target_val, preds))),
        'mae': float(mean_absolute_error(target_val, preds)),
        'r2': float(r2_score(target_val, preds)),
    }

    print(f'  lightgbm: RMSE={metrics["rmse"]:.2f}, MAE={metrics["mae"]:.2f}')
    print(f'  R2={metrics["r2"]:.4f}')
    return model, metrics


def save_artifact(obj: Any, path: str) -> None:
    """Save a model or preprocessing artifact with joblib."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(obj, path)
    print(f'  Saved artifact: {path}')


def load_artifact(path: str) -> Any:
    """Load a model or preprocessing artifact."""
    return joblib.load(path)
