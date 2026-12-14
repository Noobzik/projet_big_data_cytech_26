# exo5_ml_prediction_service

> Si utilisation de python, projet sous UV obligatoire. *(template rule: Python = uv project)*

Predict the amount paid from the clean parquet stored in RustFS. **Python scripts, not notebooks.** Target: RMSE < 10.

```
src/train.py      training
src/predict.py    inference
tests/            unit tests on input data (training + inference)
models/           saved models (git-ignored)
```

```bash
cd exo5_ml_prediction_service
uv sync                                   # .venv with runtime + dev deps
uv run python src/train.py
uv run pytest                             # unit tests
uv run flake8 .                           # PEP 8
uv run pyment -o numpydoc -w src/train.py # NumpyDoc docstrings
```
