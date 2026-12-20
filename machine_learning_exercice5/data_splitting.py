"""Découpage train / test et sauvegarde en Parquet."""

from __future__ import annotations

import logging
import shutil

import joblib
import pandas as pd
from sklearn.model_selection import train_test_split

from machine_learning_exercice5.config import ROOT, ConfigController
from machine_learning_exercice5.data_processing import compute_feature_defaults

config = ConfigController.get_config(ROOT / "config.yaml")
ml_config = config.get("machine_learning", {})

INPUT_DIR = ROOT / ml_config["input_dir"]
DEFAULTS_PATH = INPUT_DIR / ml_config["feature_defaults_filename"]

logger = logging.getLogger(__name__)


def split_data(
    dataframe: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series, pd.Series]:
    """
    Séparer les données en ensembles d'entraînement et de test.

    Parameters
    ----------
    dataframe : pandas.DataFrame
        Données prétraitées. La colonne cible en est retirée (sans copie).

    Returns
    -------
    tuple
        X_train, X_test, y_train, y_test.

    Raises
    ------
    KeyError
        Si la colonne cible est absente.
    """
    target = ml_config["target_column"]
    if target not in dataframe.columns:
        raise KeyError(f"Colonne cible absente : {target}")

    y = dataframe.pop(target)
    return train_test_split(
        dataframe,
        y,
        train_size=ml_config["train_size"],
        test_size=ml_config["test_size"],
        random_state=ml_config["random_state"],
    )


def save_split(
    x_train: pd.DataFrame,
    x_test: pd.DataFrame,
    y_train: pd.Series,
    y_test: pd.Series,
) -> None:
    """
    Sauvegarder les ensembles et les valeurs par défaut des features.

    Parameters
    ----------
    x_train, x_test : pandas.DataFrame
        Features.
    y_train, y_test : pandas.Series
        Cibles.
    """
    if INPUT_DIR.exists():
        shutil.rmtree(INPUT_DIR)
    INPUT_DIR.mkdir(parents=True)

    datasets = {
        "X_train": x_train,
        "X_test": x_test,
        "y_train": y_train.to_frame(),
        "y_test": y_test.to_frame(),
    }
    for name, data in datasets.items():
        data.to_parquet(INPUT_DIR / f"{name}.parquet", index=True)
        logger.info("Sauvegardé : %s %s", name, data.shape)

    # calculées sur le train uniquement
    joblib.dump(compute_feature_defaults(x_train), DEFAULTS_PATH)
