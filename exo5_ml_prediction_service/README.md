# exo5_ml_prediction_service

> Si utilisation de python, projet sous UV obligatoire. *(template rule: Python = uv project)*

Predict the amount paid from the clean parquet stored in RustFS. **Python scripts, not notebooks.** Target: RMSE < 10.

    src/data_loader.py    load data from RustFS or local file
    src/preprocessing.py  feature engineering, imputation, splits
    src/models.py         model training (linear, RF, multi-task)
    src/evaluation.py     metrics computation (RMSE, MAE, R2)
    src/train.py          training orchestrator
    src/predict.py        inference pipeline
    tests/                unit tests
    models/               saved models (git-ignored)

## Setup

    cd exo5_ml_prediction_service
    uv sync                                   # .venv with runtime + dev deps

## Usage

### Training

Train specific models:

    uv run python -m src.train --models linear
    uv run python -m src.train --models random_forest
    uv run python -m src.train --models multi_task
    uv run python -m src.train --models random_forest_with_distance
    uv run python -m src.train --models lightgbm

Train multiple models at once:

    uv run python -m src.train --models linear,random_forest,multi_task

Full training (all models, complete dataset):

    uv run python -m src.train

Syntax verification (small sample):

    uv run python -m src.train --limit 1000

### Available Models

| Model | Features | Notes |
|-------|----------|-------|
| linear | 8 standard features | Baseline |
| random_forest | 8 standard features | Tuned RF with grid search |
| random_forest_with_distance | 8 features + trip_distance | Uses distance as input |
| multi_task | 8 standard features -> 2 outputs | Predicts fare & distance |
| lightgbm | 8 standard features | Gradient Boosting (faster, better) |

### CLI Arguments

| Argument | Default | Description |
|----------|---------|-------------|
| --source | rustfs | Data source: rustfs or path to .parquet |
| --bucket | nyc-clean | RustFS bucket name |
| --limit | 0 | Limit rows (0=all, >0=quick check) |
| --output-results | data/results.json | Path to save results |
| --models | linear,random_forest,multi_task | Comma-separated model list |

### Inference

    uv run python -m src.predict --input path/to/input.parquet

### Tests & Code Quality

    uv run pytest
    uv run flake8 .
    uv run pyment -o numpydoc -w src/data_loader.py
    uv run pyment -o numpydoc -w src/preprocessing.py
    uv run pyment -o numpydoc -w src/models.py
    uv run pyment -o numpydoc -w src/evaluation.py
    uv run pyment -o numpydoc -w src/train.py
    uv run pyment -o numpydoc -w src/predict.py

## Data

Data is loaded from RustFS (S3-compatible object storage):

- Bucket: nyc-clean/yellow_tripdata/
- Schema: NYC TLC yellow taxi trip records (cleaned by exo2)

For local testing, provide a path to a parquet file:

    uv run python -m src.train --source data/raw/your_file.parquet

## Project Structure

    exo5_ml_prediction_service/
    +-- src/
    |   +-- data_loader.py     # Load data from RustFS or local file
    |   +-- preprocessing.py   # Feature engineering, imputation, splits
    |   +-- models.py          # Model training (linear, RF, multi-task)
    |   +-- evaluation.py      # Metrics computation (RMSE, MAE, R2)
    |   +-- train.py           # Training orchestrator
    |   +-- predict.py         # Inference pipeline
    +-- tests/
    |   +-- test_inputs.py     # Unit tests
    +-- models/                # Saved artifacts (git-ignored)
    +-- data/                  # Output files (git-ignored)
    +-- config/                # Configuration files
    +-- pyproject.toml         # Project dependencies
    +-- uv.lock                # Lock file
    +-- README.md              # This file
