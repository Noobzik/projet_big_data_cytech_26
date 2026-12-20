"""Prédiction et évaluation des modèles."""

from __future__ import annotations

import logging
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import mean_squared_error

from machine_learning_exercice5.config import ROOT, ConfigController
from machine_learning_exercice5.data_splitting import DEFAULTS_PATH
from machine_learning_exercice5.model_training import MODEL_DIR, MODEL_FILENAMES, to_matrix

config = ConfigController.get_config(ROOT / "config.yaml")
ml_config = config.get("machine_learning", {})
fare_config = ml_config["standard_metered_fare"]

OUTPUT_DIR = ROOT / ml_config["output_dir"]

logger = logging.getLogger(__name__)


def predict_standard_taxi_fare(x: pd.DataFrame) -> np.ndarray:
    """
    Estimer le tarif standard à partir de la distance, la durée et l'horaire.

    Parameters
    ----------
    x : pandas.DataFrame
        Features complètes.

    Returns
    -------
    numpy.ndarray
        Tarifs estimés.

    Raises
    ------
    KeyError
        Si une feature nécessaire est absente.
    """
    required = {"trip_distance", "duration", "mean_speed", "hour", "weekday"}
    missing = required.difference(x.columns)
    if missing:
        raise KeyError(f"Features manquantes pour taxi_rules : {sorted(missing)}")

    distance_units = np.ceil(x["trip_distance"].clip(lower=0) / fare_config["distance_unit_miles"])
    time_units = np.ceil(x["duration"].clip(lower=0) / fare_config["time_unit_minutes"])
    speed_mph = x["mean_speed"] * 60
    meter_units = np.where(
        speed_mph >= fare_config["speed_threshold_mph"], distance_units, time_units
    )

    hour = x["hour"]
    night = (hour >= fare_config["night_start_hour"]) | (hour < fare_config["night_end_hour"])
    rush = (
        (x["weekday"] < 5)
        & (hour >= fare_config["rush_start_hour"])
        & (hour < fare_config["rush_end_hour"])
    )

    fare = (
        fare_config["intercept"]
        + fare_config["slope"] * meter_units
        + fare_config["improvement_surcharge"]
        + fare_config["mta_tax"]
        + fare_config["night_surcharge"] * night
        + fare_config["rush_surcharge"] * rush
    )
    return fare.to_numpy(dtype=np.float64)


def predict_batches(
    model_number: int,
    x: pd.DataFrame,
    artifact: dict,
    defaults: pd.Series,
) -> pd.Series:
    """
    Prédire par lots à partir d'un modèle déjà chargé, sans sauvegarde.

    Parameters
    ----------
    model_number : int
        1 moyenne, 2 règles taxi, 3 linéaire, 4 forêt aléatoire.
    x : pandas.DataFrame
        Features.
    artifact : dict
        Contenu du fichier du modèle.
    defaults : pandas.Series
        Valeurs par défaut des features.

    Returns
    -------
    pandas.Series
        Prédictions.
    """
    batch_size = ml_config["prediction_batch_size"]
    predictions = np.empty(len(x), dtype=np.float64)

    for start in range(0, len(x), batch_size):
        batch = x.iloc[start : start + batch_size]
        end = start + len(batch)

        match model_number:
            case 1:
                predictions[start:end] = artifact["mean_value"]
            case 2:
                frame = pd.DataFrame(to_matrix(batch, defaults), columns=defaults.index)
                predictions[start:end] = predict_standard_taxi_fare(frame)
            case 3:
                matrix = to_matrix(batch, defaults)
                predictions[start:end] = artifact["estimator"].predict(matrix)
            case 4:
                matrix = to_matrix(batch, defaults).astype(np.float32)
                predictions[start:end] = artifact["estimator"].predict(matrix)

    return pd.Series(predictions, index=x.index, name="prediction")


def predict_model(model_number: int, x: pd.DataFrame) -> pd.Series:
    """
    Charger un modèle, prédire et sauvegarder les résultats.

    Parameters
    ----------
    model_number : int
        1 moyenne, 2 règles taxi, 3 linéaire, 4 forêt aléatoire.
    x : pandas.DataFrame
        Features.

    Returns
    -------
    pandas.Series
        Prédictions.

    Raises
    ------
    ValueError
        Si le numéro de modèle est inconnu.
    """
    if model_number not in MODEL_FILENAMES:
        raise ValueError(f"Numéro de modèle inconnu : {model_number}")

    filename = MODEL_FILENAMES[model_number]
    artifact = joblib.load(MODEL_DIR / filename)
    defaults = joblib.load(DEFAULTS_PATH)
    result = predict_batches(model_number, x, artifact, defaults)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    result.to_frame().to_parquet(OUTPUT_DIR / f"{Path(filename).stem}_predictions.parquet", index=True)
    return result


def evaluate_all_models(x_test: pd.DataFrame, y_test: pd.Series) -> dict[int, float]:
    """
    Prédire sur le test et calculer le RMSE de chaque modèle.

    Parameters
    ----------
    x_test : pandas.DataFrame
        Features de test.
    y_test : pandas.Series
        Cible de test.

    Returns
    -------
    dict
        RMSE par numéro de modèle.
    """
    scores = {}
    for number, filename in MODEL_FILENAMES.items():
        predictions = predict_model(number, x_test)
        scores[number] = float(np.sqrt(mean_squared_error(y_test, predictions)))
        logger.info("RMSE test modèle %d (%s) : %.4f", number, filename, scores[number])
    return scores
