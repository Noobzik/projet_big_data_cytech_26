"""Exercise 5 - Inference with the trained fare prediction model."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from src.data_loader import load_data
from src.preprocessing import prepare_features
from src.models import load_artifact


# Required input columns for inference (without total_amount)
INFERENCE_COLUMNS = [
    'VendorID',
    'tpep_pickup_datetime',
    'passenger_count',
    'PULocationID',
    'DOLocationID',
    'Airport_fee',
]


def validate_input(data: pd.DataFrame) -> pd.DataFrame:
    """Validate that the input DataFrame has all required inference columns.

    Parameters
    ----------
    data : pd.DataFrame
        Raw input DataFrame.

    Returns
    -------
    pd.DataFrame
        The validated DataFrame.

    Raises
    ------
    ValueError
        If required columns are missing or data is empty.
    """
    if data.empty:
        raise ValueError('Input data is empty')

    missing = [c for c in INFERENCE_COLUMNS if c not in data.columns]
    if missing:
        raise ValueError(f'Missing required columns: {missing}')

    # Check for post-trip fields that should not be present
    forbidden = ['total_amount', 'trip_distance']
    present = [f for f in forbidden if f in data.columns]
    if present:
        raise ValueError(
            'Forbidden columns present (must be unknown at inference): '
            + ', '.join(present)
        )

    return data


def predict(
    input_data: pd.DataFrame,
    model_path: str = 'models/lightgbm.joblib',
    preprocessing_path: str = 'models/preprocessing.joblib',
    output_path: str = 'data/predictions.csv',
) -> pd.DataFrame:
    """Run fare prediction on input data.

    Loads the saved model and preprocessing artifacts, validates input,
    applies feature engineering, and returns predictions.

    Parameters
    ----------
    input_data : pd.DataFrame
        DataFrame with at least the required inference columns.
    model_path : str
        Path to the saved model artifact (joblib).
    preprocessing_path : str
        Path to the saved preprocessing artifact (imputers).
    output_path : str
        Path to save predictions as CSV.

    Returns
    -------
    pd.DataFrame
        Input DataFrame with a 'predicted_amount' column.
    """
    # Load model and preprocessing
    model = load_artifact(model_path)
    imputers = load_artifact(preprocessing_path)

    # Validate input
    validate_input(input_data)

    # Prepare features (fit=False means use pre-fitted imputers)
    features, _, _ = prepare_features(
        input_data, fit=False, fitted_imputers=imputers
    )

    # Predict
    predictions = model.predict(features)
    results = input_data.copy()
    results['predicted_amount'] = np.round(predictions, 2)

    # Save to CSV
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    results.to_csv(output_path, index=False)
    print(f'Predictions saved to {output_path}')

    return results


def main():
    """Entry point of the inference script."""
    parser = argparse.ArgumentParser(
        description='Predict NYC Taxi fare from input data'
    )
    parser.add_argument(
        '--input',
        required=True,
        help='Path to input parquet/CSV file or RustFS source',
    )
    parser.add_argument(
        '--output',
        default='data/predictions.csv',
        help='Path to save predictions CSV',
    )
    parser.add_argument(
        '--model',
        default='models/lightgbm.joblib',
        help='Path to saved model artifact',
    )
    parser.add_argument(
        '--preprocessing',
        default='models/preprocessing.joblib',
        help='Path to saved preprocessing artifact',
    )
    args = parser.parse_args()

    # Load input data
    input_data = load_data(source=args.input)
    print(f'Loaded {len(input_data)} rows from {args.input}')

    # Run prediction
    results = predict(
        input_data,
        model_path=args.model,
        preprocessing_path=args.preprocessing,
        output_path=args.output,
    )

    print('\nPrediction summary:')
    print(f'  Mean predicted: {results["predicted_amount"].mean():.2f}')
    print(f'  Min predicted:  {results["predicted_amount"].min():.2f}')
    print(f'  Max predicted:  {results["predicted_amount"].max():.2f}')


if __name__ == '__main__':
    main()
