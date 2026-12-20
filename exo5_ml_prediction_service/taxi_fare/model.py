"""Modèle de prédiction du prix (construction, évaluation, sauvegarde).

Le modèle est un gradient boosting d'arbres (``HistGradientBoostingRegressor``
de scikit-learn), précédé d'un encodage par la cible des zones et du trajet
(``TargetEncoder``, avec validation croisée pour ne pas apprendre sur la
réponse). Les variables catégorielles à peu de valeurs (fournisseur, code
tarifaire, paiement, arrondissement) sont traitées telles quelles par les
arbres.
"""
from dataclasses import dataclass, field

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import (mean_absolute_error, mean_squared_error,
                             r2_score)
from sklearn.model_selection import KFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import TargetEncoder

from taxi_fare.features import ZONE_COLUMNS, build_features
from taxi_fare.validation import TARGET, validate_inputs


def make_pipeline(max_iter=500, random_state=0):
    """Assemble l'encodage des zones et le gradient boosting.

    Parameters
    ----------
    max_iter : int, default 500
        Nombre maximal d'arbres ; l'arrêt précoce arrête souvent avant,
        quand l'erreur de validation ne baisse plus.
    random_state : int, default 0
        Graine des tirages (plis de l'encodage, validation interne), pour
        un entraînement reproductible.

    Returns
    -------
    sklearn.pipeline.Pipeline
        Les étapes ``encode`` puis ``model``, pas encore entraînées.
    """
    encoder = ColumnTransformer(
        [("zones", TargetEncoder(
            target_type="continuous",
            cv=KFold(n_splits=5, shuffle=True, random_state=random_state)),
          ZONE_COLUMNS)],
        remainder="passthrough",
        verbose_feature_names_out=False,
    ).set_output(transform="pandas")
    model = HistGradientBoostingRegressor(
        loss="squared_error",
        learning_rate=0.1,
        max_iter=max_iter,
        max_leaf_nodes=63,
        min_samples_leaf=100,
        l2_regularization=1.0,
        categorical_features="from_dtype",
        early_stopping=True,
        validation_fraction=0.1,
        n_iter_no_change=20,
        random_state=random_state,
    )
    return Pipeline([("encode", encoder), ("model", model)])


def regression_metrics(y_true, y_pred):
    """Calcule le RMSE, le MAE et le R² d'une prédiction.

    Parameters
    ----------
    y_true : array-like of float
        Les prix réellement payés.
    y_pred : array-like of float
        Les prix prédits, dans le même ordre.

    Returns
    -------
    dict
        ``rmse`` et ``mae`` en dollars, ``r2`` sans unité (``None`` pour
        moins de deux courses) et ``rows``, le nombre de courses.
    """
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    return {
        "rmse": float(np.sqrt(mean_squared_error(y_true, y_pred))),
        "mae": float(mean_absolute_error(y_true, y_pred)),
        "r2": float(r2_score(y_true, y_pred)) if len(y_true) > 1 else None,
        "rows": int(len(y_true)),
    }


@dataclass
class FareModel:
    """Modèle entraîné, avec la table des zones et ses métadonnées.

    Attributes
    ----------
    pipeline : sklearn.pipeline.Pipeline
        L'encodage des zones et le gradient boosting, entraînés.
    zones : pandas.DataFrame
        La table des zones qui sert à construire les variables.
    metadata : dict
        Mois d'entraînement et de test, mesures, remplis par
        ``train.py``.
    """

    pipeline: Pipeline
    zones: pd.DataFrame
    metadata: dict = field(default_factory=dict)

    def predict(self, trips):
        """Prédit le prix payé de courses respectant le contrat d'entrée.

        Parameters
        ----------
        trips : pandas.DataFrame
            Les courses, avec les colonnes ``INPUT_COLUMNS`` ; la cible
            n'est pas nécessaire.

        Returns
        -------
        numpy.ndarray of float
            Le prix prédit de chaque course, en dollars.

        Raises
        ------
        InputDataError
            Si une course ne respecte pas le contrat d'entrée.
        """
        validate_inputs(trips)
        return self.pipeline.predict(build_features(trips, self.zones))

    def predict_one(self, trip):
        """Prédit le prix payé d'une course décrite par un dictionnaire.

        Parameters
        ----------
        trip : dict
            Une valeur par colonne de ``INPUT_COLUMNS``, par exemple
            ``{"tpep_pickup_datetime": "2026-10-15 08:00", ...}``.

        Returns
        -------
        float
            Le prix prédit, en dollars.

        Raises
        ------
        InputDataError
            Si la course ne respecte pas le contrat d'entrée.
        """
        return float(self.predict(pd.DataFrame([trip]))[0])

    def save(self, path):
        """Enregistre le modèle dans un fichier joblib.

        La version de scikit-learn est enregistrée avec lui, car un fichier
        joblib ne se relit de façon sûre qu'avec la même version.

        Parameters
        ----------
        path : pathlib.Path
            Le fichier à écrire ; son dossier est créé au besoin.
        """
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump({"pipeline": self.pipeline, "zones": self.zones,
                     "metadata": self.metadata,
                     "sklearn_version": sklearn.__version__}, path)

    @classmethod
    def load(cls, path):
        """Charge un modèle enregistré par ``save``.

        joblib repose sur pickle, qui peut exécuter du code. Ne charger
        qu'un fichier produit par ``train.py``.

        Parameters
        ----------
        path : pathlib.Path
            Le fichier joblib écrit par ``train.py``.

        Returns
        -------
        FareModel
            Le modèle, prêt à prédire.

        Raises
        ------
        FileNotFoundError
            Si le fichier n'existe pas.
        RuntimeError
            Si le modèle vient d'une autre version de scikit-learn.
        """
        if not path.exists():
            raise FileNotFoundError(
                f"modèle introuvable : {path} (lancer d'abord train.py)")
        bundle = joblib.load(path)
        if bundle.get("sklearn_version") != sklearn.__version__:
            raise RuntimeError(
                f"modèle entraîné avec scikit-learn "
                f"{bundle.get('sklearn_version')}, installé : "
                f"{sklearn.__version__} ; relancer train.py")
        return cls(bundle["pipeline"], bundle["zones"], bundle["metadata"])


def train(trips, zones, max_iter=500, random_state=0):
    """Entraîne le modèle sur des courses validées du périmètre.

    Parameters
    ----------
    trips : pandas.DataFrame
        Les courses d'entraînement, colonnes ``INPUT_COLUMNS`` et cible
        ``total_amount``.
    zones : pandas.DataFrame
        La table des zones lue par ``load_zone_lookup``.
    max_iter : int, default 500
        Nombre maximal d'arbres.
    random_state : int, default 0
        Graine, pour un entraînement reproductible.

    Returns
    -------
    FareModel
        Le modèle entraîné, sans métadonnées.

    Raises
    ------
    InputDataError
        Si les courses ne respectent pas le contrat, cible comprise.
    """
    validate_inputs(trips, require_target=True)
    pipeline = make_pipeline(max_iter=max_iter, random_state=random_state)
    pipeline.fit(build_features(trips, zones), trips[TARGET])
    return FareModel(pipeline, zones)
