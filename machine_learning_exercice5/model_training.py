"""Entraînement des modèles."""

from __future__ import annotations

import logging

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression

from machine_learning_exercice5.config import ROOT, ConfigController
from machine_learning_exercice5.data_splitting import DEFAULTS_PATH

config = ConfigController.get_config(ROOT / "config.yaml")
ml_config = config.get("machine_learning", {})
rf_config = ml_config["random_forest"]

MODEL_DIR = ROOT / ml_config["model_dir"]
MODEL_FILENAMES = ml_config["model_filenames"]

logger = logging.getLogger(__name__)


def to_matrix(x: pd.DataFrame, defaults: pd.Series) -> np.ndarray:
    """
    Convertir les features en une matrice complète, en une seule allocation.

    Parameters
    ----------
    x : pandas.DataFrame
        Features.
    defaults : pandas.Series
        Valeurs de remplacement, dans l'ordre des features du modèle.

    Returns
    -------
    numpy.ndarray
        Matrice float64.

    Raises
    ------
    KeyError
        Si une feature est absente.
    """
    missing = defaults.index.difference(x.columns)
    if not missing.empty:
        raise KeyError(f"Features manquantes : {list(missing)}")

    matrix = np.empty((len(x), len(defaults)), dtype=np.float64)
    for position, (column, default) in enumerate(defaults.items()):
        values = x[column].to_numpy(dtype=np.float64, na_value=np.nan)
        matrix[:, position] = np.where(np.isfinite(values), values, default)
    return matrix


def _save_model(model_number: int, artifact: dict) -> None:
    """
    Sauvegarder un modèle.

    Parameters
    ----------
    model_number : int
        Numéro du modèle (voir config.yaml).
    artifact : dict
        Contenu à sauvegarder.
    """
    filename = MODEL_FILENAMES[model_number]
    joblib.dump(artifact, MODEL_DIR / filename)
    logger.info("Modèle %d sauvegardé : %s", model_number, filename)


def fit_linear_regression(
    x: pd.DataFrame,
    y: np.ndarray,
    defaults: pd.Series,
) -> LinearRegression:
    """
    Ajuster une régression linéaire exacte, par lots (mémoire constante).

    Deux passes : moyennes, puis produits croisés centrés (équations normales).

    Parameters
    ----------
    x : pandas.DataFrame
        Features d'entraînement.
    y : numpy.ndarray
        Cible d'entraînement.
    defaults : pandas.Series
        Valeurs par défaut des features.

    Returns
    -------
    sklearn.linear_model.LinearRegression
        Modèle ajusté, utilisable comme après un fit classique.
    """
    batch_size = ml_config["prediction_batch_size"]
    starts = range(0, len(x), batch_size)
    n_features = len(defaults)

    # passe 1 : moyennes
    x_sum = np.zeros(n_features)
    for start in starts:
        x_sum += to_matrix(x.iloc[start : start + batch_size], defaults).sum(axis=0)
    x_mean = x_sum / len(x)
    y_mean = float(y.mean())

    # passe 2 : produits croisés centrés
    xtx = np.zeros((n_features, n_features))
    xty = np.zeros(n_features)
    for start in starts:
        batch = to_matrix(x.iloc[start : start + batch_size], defaults) - x_mean
        xtx += batch.T @ batch
        xty += batch.T @ (y[start : start + batch_size] - y_mean)

    # moindres carrés (solution de norme minimale si features colinéaires)
    coefficients = np.linalg.lstsq(xtx, xty, rcond=None)[0]

    model = LinearRegression()
    model.coef_ = coefficients
    model.intercept_ = y_mean - float(x_mean @ coefficients)
    model.n_features_in_ = n_features
    return model


def train_all_models(x_train: pd.DataFrame, y_train: pd.Series) -> None:
    """
    Entraîner et sauvegarder tous les modèles, sans matrice complète en mémoire.

    Parameters
    ----------
    x_train : pandas.DataFrame
        Features d'entraînement.
    y_train : pandas.Series
        Cible d'entraînement.
    """
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    defaults = joblib.load(DEFAULTS_PATH)
    target = y_train.to_numpy(dtype=np.float64)

    _save_model(1, {"mean_value": float(target.mean())})
    _save_model(2, {})

    # forêt aléatoire : seul l'échantillon est converti en matrice
    rows = np.arange(len(x_train))
    if len(rows) > rf_config["max_train_rows"]:
        rng = np.random.default_rng(ml_config["random_state"])
        rows = np.sort(rng.choice(len(rows), size=rf_config["max_train_rows"], replace=False))

    forest = RandomForestRegressor(
        n_estimators=rf_config["n_estimators"],
        max_depth=rf_config["max_depth"],
        max_features=rf_config["max_features"],
        min_samples_leaf=rf_config["min_samples_leaf"],
        n_jobs=-1,
        random_state=ml_config["random_state"],
    )
    sample = to_matrix(x_train.iloc[rows], defaults).astype(np.float32)
    forest.fit(sample, target[rows])
    del sample
    _save_model(4, {"estimator": forest})

    _save_model(3, {"estimator": fit_linear_regression(x_train, target, defaults)})
