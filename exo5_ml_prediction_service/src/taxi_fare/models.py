"""Modèles candidats, tous au format scikit-learn (``fit`` / ``predict``).

Chaque modèle prend en entrée les variables de
:func:`taxi_fare.features.build_features` et prédit le prix hors pourboire.

- ``baseline`` : grille tarifaire TLC, sans apprentissage (référence) ;
- ``ridge`` : régression linéaire régularisée, variables catégorielles en
  indicatrices ; simple et lisible, mais un prix au mile unique ;
- ``hgb`` : gradient boosting sur histogrammes ; il apprend les
  interactions (forfait JFK, trafic selon l'heure et la zone, péages
  probables) et gère nativement les valeurs manquantes.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder

from taxi_fare.baseline import TlcFareBaseline
from taxi_fare.features import (
    BOOLEAN_FEATURES,
    CATEGORICAL_FEATURES,
    NUMERIC_FEATURES,
)

RANDOM_STATE = 42

# Variables numériques traitées comme catégorielles par le modèle linéaire :
# l'effet de l'heure n'est pas linéaire (pointe, nuit).
_CALENDAR = ("hour", "day_of_week")


def make_ridge(alpha: float = 1.0) -> Pipeline:
    """Régression ridge sur indicatrices.

    Parameters
    ----------
    alpha : float, default 1.0
        Force de la régularisation L2.

    Returns
    -------
    sklearn.pipeline.Pipeline
        Prétraitement (imputation, indicatrices) puis ``Ridge``.
    """
    numeric = [c for c in NUMERIC_FEATURES if c not in _CALENDAR]
    categorical = list(CATEGORICAL_FEATURES) + list(_CALENDAR)
    preprocess = ColumnTransformer(
        [
            ("num", SimpleImputer(strategy="median", add_indicator=True),
             numeric),
            ("cat", OneHotEncoder(handle_unknown="infrequent_if_exist",
                                  min_frequency=20), categorical),
            ("bool", "passthrough", list(BOOLEAN_FEATURES)),
        ]
    )
    return make_pipeline(preprocess, Ridge(alpha=alpha))


def make_hgb(
    learning_rate: float = 0.1,
    max_leaf_nodes: int = 127,
    max_iter: int = 500,
    min_samples_leaf: int = 50,
    l2_regularization: float = 0.0,
) -> Pipeline:
    """Gradient boosting sur histogrammes, catégories natives.

    Les catégories sont codées en entiers. Les zones TLC (jusqu'à 265
    valeurs) dépassent la limite de 255 catégories du modèle : les zones
    les plus rares sont regroupées en une catégorie « autre ». Une zone
    jamais vue à l'entraînement est traitée comme valeur manquante.

    Parameters
    ----------
    learning_rate : float, default 0.1
        Pas d'apprentissage.
    max_leaf_nodes : int, default 127
        Nombre maximal de feuilles par arbre. Choisi sur février 2025
        (entraînement octobre-janvier) : 63, 127 et 255 feuilles donnent
        un RMSE de 3,64, 3,62 et 3,64 $.
    max_iter : int, default 500
        Nombre maximal d'arbres (arrêt anticipé sur 10 % des données).
    min_samples_leaf : int, default 50
        Nombre minimal de courses par feuille.
    l2_regularization : float, default 0.0
        Régularisation L2 des feuilles.

    Returns
    -------
    sklearn.pipeline.Pipeline
        Codage des catégories puis ``HistGradientBoostingRegressor``.
    """
    categorical = list(CATEGORICAL_FEATURES)
    preprocess = ColumnTransformer(
        [
            ("cat", OrdinalEncoder(
                handle_unknown="use_encoded_value", unknown_value=np.nan,
                max_categories=250, dtype=float,
            ), categorical),
        ],
        remainder="passthrough",
        verbose_feature_names_out=False,
    ).set_output(transform="pandas")
    model = HistGradientBoostingRegressor(
        loss="squared_error",
        learning_rate=learning_rate,
        max_leaf_nodes=max_leaf_nodes,
        max_iter=max_iter,
        min_samples_leaf=min_samples_leaf,
        l2_regularization=l2_regularization,
        categorical_features=categorical,
        early_stopping=True,
        validation_fraction=0.1,
        n_iter_no_change=20,
        random_state=RANDOM_STATE,
    )
    return Pipeline([("preprocess", preprocess), ("model", model)])


MODELS: dict[str, Callable] = {
    "baseline": TlcFareBaseline,
    "ridge": make_ridge,
    "hgb": make_hgb,
}
"""Constructeurs des modèles comparés, par nom."""


def make_model(name: str, **params):
    """Construit un modèle par son nom.

    Parameters
    ----------
    name : str
        Clé de :data:`MODELS` (``baseline``, ``ridge`` ou ``hgb``).
    **params
        Hyperparamètres transmis au constructeur.

    Returns
    -------
    sklearn.base.BaseEstimator
        Modèle non entraîné.

    Raises
    ------
    KeyError
        Si le nom est inconnu.
    """
    if name not in MODELS:
        raise KeyError(f"Modèle inconnu : {name!r} (choix : {list(MODELS)})")
    return MODELS[name](**params)
