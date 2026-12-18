"""Tests for data_loader, preprocessing, and train modules."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

# Import modules under test
from src.data_loader import load_data, validate, REQUIRED_COLUMNS
from src.preprocessing import (
    prepare_features,
    extract_datetime_features,
    create_chronological_split,
    FEATURE_COLUMNS,
    FEATURE_COLUMNS_WITH_DISTANCE,
    TARGET_COLUMN,
)
from src.models import (
    train_model,
    train_multi_task_model,
    train_model_with_distance,
    train_model_lightgbm,
    MODEL_REGISTRY,
)
from src.evaluation import compute_metrics, save_results
from src.predict import validate_input, predict, INFERENCE_COLUMNS


# =============================================================================
# Synthetic data generator
# =============================================================================

def _generate_synthetic_df(n: int = 1000) -> pd.DataFrame:
    """Generate a synthetic DataFrame that matches the required schema."""
    np.random.seed(42)
    dates = pd.date_range('2025-01-01', periods=n, freq='h')
    return pd.DataFrame({
        'VendorID': np.random.choice([1, 2, 6, 7], n),
        'tpep_pickup_datetime': dates,
        'tpep_dropoff_datetime': dates + pd.to_timedelta(np.random.randint(5, 120, n), unit='m'),
        'passenger_count': np.random.choice([1, 2, 3, 4, 5, 6], n),
        'trip_distance': np.round(np.random.exponential(5, n), 2),
        'RatecodeID': np.random.choice([1, 2, 3, 99], n),
        'store_and_fwd_flag': np.random.choice(['Y', 'N', None], n),
        'PULocationID': np.random.randint(1, 265, n),
        'DOLocationID': np.random.randint(1, 265, n),
        'payment_type': np.random.choice([1, 2, 3, 4], n),
        'fare_amount': np.round(np.random.uniform(5, 100, n), 2),
        'extra': np.round(np.random.uniform(0, 5, n), 2),
        'mta_tax': np.round(np.random.uniform(0, 0.5, n), 2),
        'tip_amount': np.round(np.random.uniform(0, 20, n), 2),
        'tolls_amount': np.round(np.random.uniform(0, 5, n), 2),
        'improvement_surcharge': np.round(np.random.uniform(0, 1, n), 2),
        'total_amount': np.round(np.random.uniform(10, 150, n), 2),
        'congestion_surcharge': np.round(np.random.uniform(0, 2.5, n), 2),
        'Airport_fee': np.where(np.random.random(n) > 0.5, np.round(np.random.uniform(0.5, 2.5, n), 2), np.nan),
        'cbd_congestion_fee': np.round(np.random.uniform(0, 1.75, n), 2),
        'year': 2025,
        'month': 1,
    })


# =============================================================================
# Tests: data_loader
# =============================================================================

class TestDataLoader:
    """Tests for the data_loader module."""

    def test_validate_required_columns(self):
        """Validate accepts a DataFrame with all required columns."""
        df = _generate_synthetic_df()
        result = validate(df)
        assert result.equals(df)

    def test_validate_missing_column_raises(self):
        """Validate raises ValueError when required columns are missing."""
        df = _generate_synthetic_df()
        df = df.drop(columns=['VendorID'])
        with pytest.raises(ValueError, match='Missing required columns'):
            validate(df)

    def test_validate_empty_raises(self):
        """Validate raises ValueError on empty DataFrame."""
        empty_df = pd.DataFrame(columns=REQUIRED_COLUMNS)
        with pytest.raises(ValueError, match='empty'):
            validate(empty_df)

    def test_validate_missing_values_warning(self, capfd):
        """Validate prints warning for missing values."""
        df = _generate_synthetic_df()
        df.loc[0:10, 'passenger_count'] = np.nan
        validate(df)
        captured = capfd.readouterr()
        assert 'Warning' in captured.out

    def test_load_data_from_file(self, tmp_path):
        """load_data loads from a local parquet file."""
        df = _generate_synthetic_df()
        path = tmp_path / 'test.parquet'
        df.to_parquet(path)
        loaded = load_data(source=str(path))
        assert len(loaded) == len(df)

    def test_load_data_invalid_path_raises(self):
        """load_data raises FileNotFoundError for invalid path."""
        with pytest.raises(FileNotFoundError):
            load_data(source='/nonexistent/file.parquet')


# =============================================================================
# Tests: preprocessing
# =============================================================================

class TestPreprocessing:
    """Tests for the preprocessing module."""

    def test_extract_datetime_features(self):
        """Datetime extraction creates hour, weekday, month columns."""
        df = _generate_synthetic_df(10)
        result = extract_datetime_features(df)
        assert 'tpep_pickup_datetime_hour' in result.columns
        assert 'tpep_pickup_datetime_weekday' in result.columns
        assert 'tpep_pickup_datetime_month' in result.columns
        assert len(result) == 10

    def test_extract_datetime_values(self):
        """Datetime values are correctly extracted."""
        df = pd.DataFrame({
            'tpep_pickup_datetime': ['2025-01-15 08:30:00', '2025-07-04 23:15:00'],
        })
        result = extract_datetime_features(df)
        assert result['tpep_pickup_datetime_hour'].iloc[0] == 8
        assert result['tpep_pickup_datetime_hour'].iloc[1] == 23
        assert result['tpep_pickup_datetime_month'].iloc[0] == 1
        assert result['tpep_pickup_datetime_month'].iloc[1] == 7

    def test_prepare_features_fit(self):
        """prepare_features with fit=True returns features and targets."""
        df = _generate_synthetic_df()
        features, targets, imputers = prepare_features(df, fit=True)
        assert list(features.columns) == FEATURE_COLUMNS
        assert 'total_amount' in targets
        assert 'passenger' in imputers
        assert 'airport' in imputers

    def test_prepare_features_fit_with_distance(self):
        """prepare_features with include_trip_distance=True."""
        df = _generate_synthetic_df()
        features, targets, imputers = prepare_features(
            df, fit=True, include_trip_distance=True
        )
        assert list(features.columns) == FEATURE_COLUMNS_WITH_DISTANCE

    def test_prepare_features_transform(self):
        """prepare_features with fit=False uses provided imputers."""
        df_train = _generate_synthetic_df(200)
        df_test = _generate_synthetic_df(50)

        _, _, imputers = prepare_features(df_train, fit=True)
        features_test, _, _ = prepare_features(
            df_test, fit=False, fitted_imputers=imputers
        )
        assert len(features_test) == 50
        assert list(features_test.columns) == FEATURE_COLUMNS

    def test_prepare_features_no_imputers_raises(self):
        """prepare_features with fit=False raises without imputers."""
        df = _generate_synthetic_df()
        with pytest.raises(ValueError, match='fitted_imputers is required'):
            prepare_features(df, fit=False)

    def test_chronological_split_auto(self):
        """Chronological split creates train/val/test sets."""
        df = _generate_synthetic_df(1000)
        train, val, test = create_chronological_split(df)
        assert len(train) + len(val) + len(test) == 1000
        assert len(train) > 0
        assert len(val) > 0
        assert len(test) > 0

    def test_chronological_split_dates(self):
        """Chronological split with explicit dates."""
        df = _generate_synthetic_df(1000)
        train, val, test = create_chronological_split(
            df,
            train_end='2025-01-15',
            val_end='2025-02-01',
        )
        assert len(train) + len(val) + len(test) == 1000
        # All train timestamps should be before train_end
        if len(train) > 0:
            max_train = pd.to_datetime(train['tpep_pickup_datetime']).max()
            assert max_train < pd.Timestamp('2025-01-15')

    def test_chronological_split_empty_handling(self):
        """Chronological split handles small data without error."""
        df = _generate_synthetic_df(10)
        train, val, test = create_chronological_split(df)
        assert len(train) + len(val) + len(test) == 10


# =============================================================================
# Tests: models
# =============================================================================

class TestModels:
    """Tests for the models module."""

    @pytest.fixture
    def sample_data(self):
        """Provide train/val features and targets."""
        df_train = _generate_synthetic_df(200)
        df_val = _generate_synthetic_df(50)

        feat_train, _, _ = prepare_features(df_train, fit=True)
        feat_val, _, _ = prepare_features(
            df_val, fit=False, fitted_imputers={'passenger': None, 'airport': None}
        )
        # Re-fit imputers properly
        _, _, imputers = prepare_features(df_train, fit=True)
        feat_val, _, _ = prepare_features(
            df_val, fit=False, fitted_imputers=imputers
        )
        return feat_train, feat_val, df_train, df_val, imputers

    def test_train_model_linear(self):
        """LinearRegression trains and evaluates."""
        df = _generate_synthetic_df(100)
        feat, targets, imputers = prepare_features(df, fit=True)
        feat_train = feat.iloc[:80]
        feat_val = feat.iloc[80:]
        y_train = targets['total_amount'].iloc[:80]
        y_val = targets['total_amount'].iloc[80:]

        model, metrics = train_model('linear', feat_train, y_train, feat_val, y_val)
        assert 'rmse' in metrics
        assert 'mae' in metrics
        assert 'r2' in metrics

    def test_train_model_random_forest(self):
        """RandomForestRegressor trains and evaluates."""
        df = _generate_synthetic_df(100)
        feat, targets, _ = prepare_features(df, fit=True)
        feat_train = feat.iloc[:80]
        feat_val = feat.iloc[80:]
        y_train = targets['total_amount'].iloc[:80]
        y_val = targets['total_amount'].iloc[80:]

        model, metrics = train_model(
            'random_forest', feat_train, y_train, feat_val, y_val
        )
        assert 'rmse' in metrics
        assert 'mae' in metrics
        assert 'r2' in metrics

    def test_train_multi_task_model(self):
        """Multi-task model trains on both targets."""
        df = _generate_synthetic_df(100)
        feat, targets, _ = prepare_features(df, fit=True)
        feat_train = feat.iloc[:80]
        feat_val = feat.iloc[80:]
        y_train_mt = pd.DataFrame({
            'total_amount': targets['total_amount'].iloc[:80],
            'trip_distance': targets['trip_distance'].iloc[:80],
        })
        y_val_mt = pd.DataFrame({
            'total_amount': targets['total_amount'].iloc[80:],
            'trip_distance': targets['trip_distance'].iloc[80:],
        })

        model, metrics = train_multi_task_model(
            feat_train, y_train_mt, feat_val, y_val_mt
        )
        assert 'total_amount_rmse' in metrics
        assert 'trip_distance_rmse' in metrics

    def test_train_model_with_distance(self):
        """Random Forest with trip_distance feature trains."""
        df = _generate_synthetic_df(100)
        feat, targets, _ = prepare_features(
            df, fit=True, include_trip_distance=True
        )
        feat_train = feat.iloc[:80]
        feat_val = feat.iloc[80:]
        y_train = targets['total_amount'].iloc[:80]
        y_val = targets['total_amount'].iloc[80:]

        model, metrics = train_model_with_distance(
            feat_train, y_train, feat_val, y_val
        )
        assert 'rmse' in metrics


    def test_train_model_lightgbm(self):
        """LightGBM trains on standard features."""
        df = _generate_synthetic_df(100)
        feat, targets, _ = prepare_features(df, fit=True)
        feat_train = feat.iloc[:80]
        feat_val = feat.iloc[80:]
        y_train = targets['total_amount'].iloc[:80]
        y_val = targets['total_amount'].iloc[80:]

        model, metrics = train_model_lightgbm(feat_train, y_train, feat_val, y_val)
        assert 'rmse' in metrics
        assert 'mae' in metrics
        assert 'r2' in metrics

    def test_save_and_load_artifact(self, tmp_path):
        """save_artifact and load_artifact round-trip."""
        from src.models import save_artifact, load_artifact
        path = str(tmp_path / 'test.joblib')
        save_artifact('hello', path)
        loaded = load_artifact(path)
        assert loaded == 'hello'

    def test_model_registry_contains_models(self):
        """MODEL_REGISTRY has the expected keys."""
        assert 'linear' in MODEL_REGISTRY
        assert 'random_forest' in MODEL_REGISTRY


# =============================================================================
# Tests: evaluation
# =============================================================================

class TestEvaluation:
    """Tests for the evaluation module."""

    def test_compute_metrics(self):
        """compute_metrics returns rmse, mae, r2."""
        y_true = [10, 20, 30, 40, 50]
        y_pred = [11, 19, 31, 39, 51]
        metrics = compute_metrics(y_true, y_pred, 'test')
        assert 'test_rmse' in metrics
        assert 'test_mae' in metrics
        assert 'test_r2' in metrics
        assert metrics['test_rmse'] > 0

    def test_compute_metrics_perfect(self):
        """Perfect predictions yield RMSE=0, R2=1."""
        y_true = [10, 20, 30]
        y_pred = [10, 20, 30]
        metrics = compute_metrics(y_true, y_pred, 'perfect')
        assert metrics['perfect_rmse'] == 0.0
        assert metrics['perfect_r2'] == 1.0

    def test_save_results(self, tmp_path):
        """save_results writes a JSON file."""
        import json
        results = {'models': {'linear': {'rmse': 5.0}}}
        path = str(tmp_path / 'results.json')
        save_results(results, path)
        with open(path) as f:
            loaded = json.load(f)
        assert loaded == results



# =============================================================================
# Tests: predict (inference)
# =============================================================================

class TestPredict:
    """Tests for the predict (inference) module."""

    def test_validate_input_missing_column_raises(self):
        """Validate raises ValueError when required columns are missing."""
        df = _generate_synthetic_df()
        df = df.drop(columns=['VendorID'])
        with pytest.raises(ValueError, match='Missing required columns'):
            validate_input(df)

    def test_validate_input_empty_raises(self):
        """Validate raises ValueError on empty DataFrame."""
        with pytest.raises(ValueError, match='empty'):
            validate_input(pd.DataFrame())

    def test_validate_input_forbidden_column_raises(self):
        """Validate rejects inputs with total_amount or trip_distance."""
        df = _generate_synthetic_df()
        df['total_amount'] = df['total_amount']  # explicitly add
        with pytest.raises(ValueError, match='Forbidden'):
            validate_input(df)

    def test_validate_input_valid(self):
        """Validate accepts a clean input DataFrame."""
        df = _generate_synthetic_df()
        # Remove forbidden columns for a clean input
        df = df[[c for c in INFERENCE_COLUMNS if c in df.columns]]
        result = validate_input(df)
        assert result.equals(df)

    def test_predict_runs_on_synthetic(self, tmp_path):
        """predict completes and saves CSV with predictions."""
        df = _generate_synthetic_df(50)
        df = df[[c for c in INFERENCE_COLUMNS if c in df.columns]]
        output = str(tmp_path / 'test_pred.csv')

        results = predict(
            df,
            model_path='models/lightgbm.joblib',
            preprocessing_path='models/preprocessing.joblib',
            output_path=output,
        )
        assert 'predicted_amount' in results.columns
        assert len(results) == 50
        # All predictions should be finite numbers
        assert results['predicted_amount'].notna().all()
        assert np.isfinite(results['predicted_amount']).all()

    def test_predict_all_finite_predictions(self):
        """Predictions must be finite (no NaN/Inf)."""
        df = _generate_synthetic_df(20)
        df = df[[c for c in INFERENCE_COLUMNS if c in df.columns]]
        results = predict(
            df,
            model_path='models/lightgbm.joblib',
            preprocessing_path='models/preprocessing.joblib',
            output_path='/tmp/test_finite.csv',
        )
        assert results['predicted_amount'].notna().all()
        assert np.isfinite(results['predicted_amount']).all()
