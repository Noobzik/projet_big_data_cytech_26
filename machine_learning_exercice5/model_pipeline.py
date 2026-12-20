"""Point d'entrée : entraînement puis évaluation des modèles."""

from __future__ import annotations

import gc

import pandas as pd

from machine_learning_exercice5.config import ROOT, ConfigController
from machine_learning_exercice5.logger import setup_logging
from machine_learning_exercice5.model_prediction import evaluate_all_models
from machine_learning_exercice5.model_training import train_all_models

config = ConfigController.get_config(ROOT / "config.yaml")
ml_config = config.get("machine_learning", {})

INPUT_DIR = ROOT / ml_config["input_dir"]


def _load(name: str) -> tuple[pd.DataFrame, pd.Series]:
    """
    Charger les features et la cible d'un ensemble.

    Parameters
    ----------
    name : str
        train ou test.

    Returns
    -------
    tuple
        X et y.
    """
    x = pd.read_parquet(INPUT_DIR / f"X_{name}.parquet")
    y = pd.read_parquet(INPUT_DIR / f"y_{name}.parquet")[ml_config["target_column"]]
    return x, y


def main() -> None:
    """Entraîner tous les modèles puis les évaluer sur le test."""
    setup_logging()

    x_train, y_train = _load("train")
    train_all_models(x_train, y_train)

    # libérer le train avant de charger le test
    del x_train, y_train
    gc.collect()

    evaluate_all_models(*_load("test"))


if __name__ == "__main__":
    main()
