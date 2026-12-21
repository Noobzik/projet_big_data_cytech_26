"""Entraînement du modèle de prédiction du prix payé (``total_amount``).

Usage ::

    uv run taxi-train --train-months 2025-01 --test-months 2025-02

Le découpage est temporel : on entraîne sur les mois passés et on évalue
sur un mois plus récent, comme en production.
"""

import argparse
import json
import time

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from taxi_fare.config import Settings
from taxi_fare.data import TARGET, load_clean_trips, validate_training_data
from taxi_fare.features import CATEGORICAL_FEATURES, FEATURES, build_features

RANDOM_STATE = 42


def build_model():
    """Crée le modèle de régression (gradient boosting sur histogrammes).

    Returns
    -------
    sklearn.ensemble.HistGradientBoostingRegressor
        Modèle non entraîné.
    """
    return HistGradientBoostingRegressor(
        loss="squared_error",
        max_iter=300,
        learning_rate=0.1,
        max_leaf_nodes=63,
        min_samples_leaf=50,
        categorical_features=CATEGORICAL_FEATURES,
        early_stopping=True,
        validation_fraction=0.1,
        random_state=RANDOM_STATE,
    )


def evaluate(y_true, y_pred):
    """Calcule les métriques de régression.

    Parameters
    ----------
    y_true : array-like
        Prix réellement payés.
    y_pred : array-like
        Prix prédits.

    Returns
    -------
    dict
        ``rmse``, ``mae`` et ``r2`` arrondis à 4 décimales.
    """
    return {
        "rmse": round(float(np.sqrt(mean_squared_error(y_true, y_pred))), 4),
        "mae": round(float(mean_absolute_error(y_true, y_pred)), 4),
        "r2": round(float(r2_score(y_true, y_pred)), 4),
    }


def train(settings, train_months, test_months, sample=None):
    """Entraîne, évalue et sauvegarde le modèle.

    Parameters
    ----------
    settings : taxi_fare.config.Settings
        Paramètres d'accès au Data Lake et chemin du modèle.
    train_months : list of str
        Mois d'entraînement (``yyyy-MM``).
    test_months : list of str
        Mois de test (``yyyy-MM``), postérieurs aux mois d'entraînement.
    sample : int, optional
        Nombre maximal de courses d'entraînement (échantillon aléatoire).

    Returns
    -------
    dict
        Métriques du modèle et de la référence naïve sur le jeu de test.
    """
    train_df = validate_training_data(load_clean_trips(settings, train_months))
    test_df = validate_training_data(load_clean_trips(settings, test_months))
    if sample and len(train_df) > sample:
        train_df = train_df.sample(sample, random_state=RANDOM_STATE)

    x_train, y_train = build_features(train_df), train_df[TARGET]
    x_test, y_test = build_features(test_df), test_df[TARGET]

    start = time.time()
    model = build_model().fit(x_train, y_train)
    duration = time.time() - start

    metrics = {
        "train_months": train_months,
        "test_months": test_months,
        "train_rows": len(x_train),
        "test_rows": len(x_test),
        "training_seconds": round(duration, 1),
        "features": FEATURES,
        # Référence naïve : prédire toujours le prix moyen
        "baseline_mean": evaluate(
            y_test, np.full(len(y_test), y_train.mean())
        ),
        "model": evaluate(y_test, model.predict(x_test)),
    }

    settings.model_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {"model": model, "features": FEATURES, "metrics": metrics},
        settings.model_path,
    )
    settings.model_path.with_suffix(".metrics.json").write_text(
        json.dumps(metrics, indent=2), encoding="utf-8"
    )
    return metrics


def main():
    """Point d'entrée en ligne de commande."""
    parser = argparse.ArgumentParser(
        description="Entraîne le modèle de prix des taxis NYC"
    )
    parser.add_argument("--train-months", nargs="+", default=["2025-01"])
    parser.add_argument("--test-months", nargs="+", default=["2025-02"])
    parser.add_argument(
        "--sample",
        type=int,
        default=None,
        help="nombre max de courses d'entraînement",
    )
    args = parser.parse_args()

    settings = Settings()
    metrics = train(settings, args.train_months, args.test_months, args.sample)
    print(json.dumps(metrics, indent=2))
    print(f"Modèle sauvegardé : {settings.model_path}")


if __name__ == "__main__":
    main()
