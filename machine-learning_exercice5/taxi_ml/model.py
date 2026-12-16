"""Définition, évaluation, sauvegarde et chargement du modèle."""

import joblib
import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import KFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import TargetEncoder

from taxi_ml import config


def build_pipeline(random_state=config.RANDOM_STATE):
    """Construit le pipeline d'encodage et de régression.

    Les zones de départ et d'arrivée ont 265 valeurs possibles, plus que
    les 255 catégories que le gradient boosting gère nativement : elles
    sont remplacées par le prix moyen observé dans la zone
    (``TargetEncoder``, calculé en validation croisée pour éviter la
    fuite de la cible). Les autres variables catégorielles, peu
    nombreuses, restent des catégories natives du modèle.

    Parameters
    ----------
    random_state : int, optional
        Graine pour des résultats reproductibles.

    Returns
    -------
    sklearn.pipeline.Pipeline
        Pipeline non entraîné, à appliquer sur la sortie de
        ``taxi_ml.data.build_features``.
    """
    encoder = ColumnTransformer(
        [
            (
                "zones",
                TargetEncoder(
                    target_type="continuous",
                    cv=KFold(n_splits=5, shuffle=True,
                             random_state=random_state),
                ),
                list(config.HIGH_CARDINALITY_FEATURES),
            ),
        ],
        remainder="passthrough",
        verbose_feature_names_out=False,
    )
    encoder.set_output(transform="pandas")
    regressor = HistGradientBoostingRegressor(
        loss="squared_error",
        learning_rate=0.1,
        max_iter=500,
        max_leaf_nodes=63,
        min_samples_leaf=50,
        l2_regularization=1.0,
        categorical_features=list(config.LOW_CARDINALITY_FEATURES),
        early_stopping=True,
        validation_fraction=0.1,
        n_iter_no_change=20,
        random_state=random_state,
    )
    return Pipeline([("encodage", encoder), ("modele", regressor)])


def evaluate(y_true, y_pred):
    """Calcule les métriques de régression.

    Parameters
    ----------
    y_true : array-like
        Prix réellement payés.
    y_pred : array-like
        Prix prédits par le modèle.

    Returns
    -------
    dict
        ``rmse`` et ``mae`` en dollars, et ``r2`` (sans unité).
    """
    return {
        "rmse": float(np.sqrt(mean_squared_error(y_true, y_pred))),
        "mae": float(mean_absolute_error(y_true, y_pred)),
        "r2": float(r2_score(y_true, y_pred)),
    }


def save_model(pipeline, path, metadata):
    """Enregistre le modèle entraîné et ses informations.

    Parameters
    ----------
    pipeline : sklearn.pipeline.Pipeline
        Pipeline entraîné.
    path : str or pathlib.Path
        Fichier de destination (``.joblib``).
    metadata : dict
        Cible, mois utilisés, métriques, etc., relus à l'inférence.

    Returns
    -------
    None
    """
    joblib.dump({"pipeline": pipeline, "metadata": metadata}, path)


def load_model(path):
    """Charge un modèle enregistré par ``save_model``.

    Parameters
    ----------
    path : str or pathlib.Path
        Fichier ``.joblib`` produit par l'entraînement.

    Returns
    -------
    tuple
        ``(pipeline, metadata)``.
    """
    bundle = joblib.load(path)
    return bundle["pipeline"], bundle["metadata"]
