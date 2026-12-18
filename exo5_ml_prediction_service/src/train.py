"""Exercise 5 - Train NYC Taxi Fare Prediction models.

Orchestrates data loading, feature preparation, model training,
evaluation, and artifact saving.

Usage:
    python -m src.train --models linear,random_forest,multi_task
    python -m src.train --models random_forest_with_distance
"""

import argparse
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

# Ensure src is importable
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.data_loader import load_data, validate
from src.preprocessing import prepare_features, create_chronological_split, TARGET_COLUMN
from src.models import (
    train_model,
    train_multi_task_model,
    train_model_with_distance,
    train_model_lightgbm,
    save_artifact,
)
from src.tuning import tune_model
from src.evaluation import compute_metrics, save_results


AVAILABLE_MODELS = {
    'linear',
    'random_forest',
    'multi_task',
    'random_forest_with_distance',
    'lightgbm',
}


def run_training(args):
    """Run the training pipeline."""
    np.random.seed(42)

    # Validate model selection
    selected_models = [m.strip() for m in args.models.split(',')]
    for m in selected_models:
        if m not in AVAILABLE_MODELS:
            raise ValueError(f'Unknown model: {m}. Available: {AVAILABLE_MODELS}')
    print(f'Models to train: {selected_models}')

    # 1. Load and validate
    print('[1/7] Loading data...')
    df = load_data(source=args.source, bucket=args.bucket)
    df = validate(df)
    print(f'  Loaded {len(df)} rows')

    # For quick syntax verification, limit to a small sample
    if args.limit > 0:
        df = df.head(args.limit)
        print(f'  Limited to {len(df)} rows for verification')

    # 2. Chronological splits (on raw data, before feature engineering)
    print('[2/7] Creating train/validation/test splits...')
    train_df, val_df, test_df = create_chronological_split(df)

    # Handle edge case where splits may be empty with small samples
    if len(train_df) == 0 or len(test_df) == 0:
        print('  Insufficient data for chronological split, using sequential split')
        n = len(df)
        train_df = df.iloc[:int(n * 0.6)]
        val_df = df.iloc[int(n * 0.6):int(n * 0.8)]
        test_df = df.iloc[int(n * 0.8):]
        if len(train_df) == 0:
            train_df = df.iloc[:max(1, int(n * 0.6))]
        if len(test_df) == 0:
            test_df = df.iloc[max(1, int(n * 0.8)):]

    # 3. Prepare features for each split
    # Determine if any selected model needs trip_distance as feature
    use_distance_feature = 'random_forest_with_distance' in selected_models

    print('[3/7] Preparing features...')
    feat_train, targets_train, imputers = prepare_features(
        train_df, fit=True, include_trip_distance=use_distance_feature
    )
    y_train_total = targets_train['total_amount']
    y_train_distance = targets_train.get('trip_distance', None)

    feat_val, _, _ = prepare_features(
        val_df, fit=False, fitted_imputers=imputers, include_trip_distance=use_distance_feature
    )
    y_val_total = val_df[TARGET_COLUMN]
    y_val_distance = val_df.get('trip_distance', None)

    feat_test, _, _ = prepare_features(
        test_df, fit=False, fitted_imputers=imputers, include_trip_distance=use_distance_feature
    )
    y_test_total = test_df[TARGET_COLUMN]
    y_test_distance = test_df.get('trip_distance', None)

    # 4. Train classical models with hyperparameter tuning
    print('[4/7] Training models (with tuning)...')
    all_metrics = {}

    if 'linear' in selected_models:
        print('  Training linear...')
        model, metrics = train_model('linear', feat_train, y_train_total, feat_val, y_val_total)
        all_metrics['linear'] = metrics
        save_artifact(model, 'models/linear.joblib')

    if 'random_forest' in selected_models:
        print('  Tuning random_forest...')
        model, metrics = tune_model(
            'random_forest', feat_train, y_train_total, feat_val, y_val_total
        )
        all_metrics['random_forest'] = metrics
        save_artifact(model, 'models/random_forest.joblib')

    if 'lightgbm' in selected_models:
        print('  Training lightgbm...')
        model, metrics = train_model_lightgbm(feat_train, y_train_total, feat_val, y_val_total)
        all_metrics['lightgbm'] = metrics
        save_artifact(model, 'models/lightgbm.joblib')

    if 'random_forest_with_distance' in selected_models:
        print('  Tuning random_forest_with_distance...')
        model, metrics = tune_model(
            'random_forest_with_distance', feat_train, y_train_total, feat_val, y_val_total
        )
        all_metrics['random_forest_with_distance'] = metrics
        save_artifact(model, 'models/random_forest_with_distance.joblib')

    if 'multi_task' in selected_models:
        print('  Training multi-task Random Forest...')
        if y_train_distance is not None and y_val_distance is not None:
            train_targets_mt = pd.DataFrame({
                'total_amount': y_train_total,
                'trip_distance': y_train_distance,
            })
            val_targets_mt = pd.DataFrame({
                'total_amount': y_val_total,
                'trip_distance': y_val_distance,
            })
            mt_model, mt_metrics = train_multi_task_model(
                feat_train, train_targets_mt,
                feat_val, val_targets_mt,
            )
            all_metrics['multi_task'] = mt_metrics
            save_artifact(mt_model, 'models/multi_task_rf.joblib')
        else:
            print('  Skipping multi-task: trip_distance not available')

    # 5. Evaluate on test set
    print('[5/7] Evaluating on test set...')
    for model_name in selected_models:
        if model_name == 'multi_task':
            continue
        model = joblib.load(f'models/{model_name}.joblib')
        y_pred_test = model.predict(feat_test)
        test_metrics = compute_metrics(y_test_total, y_pred_test, model_name)
        all_metrics[model_name]['test'] = test_metrics
        print(f'  {model_name} test: {test_metrics}')

    if 'multi_task' in selected_models:
        if y_test_distance is not None:
            mt_model = joblib.load('models/multi_task_rf.joblib')
            y_pred_mt = mt_model.predict(feat_test)
            test_mt = {}
            test_mt['total_amount_rmse'] = float(np.sqrt(
                ((y_test_total - y_pred_mt[:, 0]) ** 2).mean()))
            test_mt['total_amount_mae'] = float(abs(y_test_total - y_pred_mt[:, 0]).mean())
            test_mt['trip_distance_rmse'] = float(np.sqrt(
                ((y_test_distance - y_pred_mt[:, 1]) ** 2).mean()))
            test_mt['trip_distance_mae'] = float(abs(y_test_distance - y_pred_mt[:, 1]).mean())
            all_metrics['multi_task']['test'] = test_mt
            print(f'  multi_task test: {test_mt}')
        else:
            print('  Skipping multi_task test: no trip_distance in test set')

    # 6. Save preprocessing and results
    print('[6/7] Saving artifacts...')
    save_artifact(imputers, 'models/preprocessing.joblib')
    save_results({'models': all_metrics}, args.output_results)
    print(f'Done. Results: {args.output_results}')


def main():
    """Entry point of the training script."""
    parser = argparse.ArgumentParser(description='Train NYC Taxi Fare Prediction model')
    parser.add_argument('--source', default='rustfs',
                        help='Data source: rustfs or path/to/file.parquet')
    parser.add_argument('--bucket', default='nyc-clean',
                        help='RustFS bucket name')
    parser.add_argument('--limit', type=int, default=0,
                        help='Limit rows (0=all, >0=quick check)')
    parser.add_argument('--output-results', default='data/results.json',
                        help='Path to save results JSON')
    parser.add_argument('--models', default='linear,random_forest,multi_task',
                        help=f'Comma-separated model list: {AVAILABLE_MODELS}')
    args = parser.parse_args()
    run_training(args)


if __name__ == '__main__':
    main()
