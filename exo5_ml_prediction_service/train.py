"""Ex 5, script d'entraînement du modèle de prix (pas un notebook).

Entraîne sur un échantillon de chaque mois de la zone propre du Data Lake,
puis évalue sur un mois que le modèle n'a jamais vu (le plus récent par
défaut). Le modèle et ses mesures vont dans ``models/``.

Depuis ``exo5_ml_prediction_service/``

    uv run python train.py
    uv run python train.py --test-month 2026-10 --sample-per-month 200000
"""
import argparse
import json
import logging
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LinearRegression

from taxi_fare import data
from taxi_fare.config import SERVICE_DIR, Config
from taxi_fare.features import build_features, load_zone_lookup
from taxi_fare.model import regression_metrics, train
from taxi_fare.validation import TARGET, in_scope

LOG = logging.getLogger("train")
RMSE_TARGET = 10.0
"""Objectif du sujet : RMSE < 10 (Projet p. 3)."""
IMPORTANCE_ROWS = 100_000


def parse_args(argv):
    """Lit les options de la ligne de commande.

    Parameters
    ----------
    argv : list of str or None
        Les arguments ; ``None`` lit ceux du programme (``sys.argv``).

    Returns
    -------
    argparse.Namespace
        Les options ``test_month``, ``sample_per_month``, ``test_limit``,
        ``max_iter`` et ``metrics``.
    """
    parser = argparse.ArgumentParser(
        description="Entraîne et évalue le modèle de prix des courses.")
    parser.add_argument("--test-month", type=data.parse_month,
                        help="mois de test AAAA-MM (défaut : le plus récent)")
    parser.add_argument("--sample-per-month", type=int, default=200_000,
                        help="courses tirées au hasard dans chaque mois "
                             "d'entraînement (défaut : 200 000)")
    parser.add_argument("--test-limit", type=int, default=None,
                        help="nombre maximal de courses de test "
                             "(défaut : tout le mois)")
    parser.add_argument("--max-iter", type=int, default=500,
                        help="nombre maximal d'arbres (défaut : 500)")
    parser.add_argument("--metrics", type=Path,
                        default=SERVICE_DIR / "models" / "metrics.json",
                        help="fichier JSON des mesures")
    return parser.parse_args(argv)


def load_split(config, test_month, sample_per_month, test_limit):
    """Charge les courses d'entraînement et de test depuis le Data Lake.

    Le découpage est temporel. Le modèle apprend sur les mois qui précèdent
    le mois de test, comme en production où il prédit des courses futures.

    Parameters
    ----------
    config : taxi_fare.config.Config
        L'accès au Data Lake.
    test_month : tuple of int or None
        Le mois de test ``(année, mois)`` ; ``None`` prend le plus récent.
    sample_per_month : int
        Courses tirées au hasard dans chaque mois d'entraînement.
    test_limit : int or None
        Nombre maximal de courses de test ; ``None`` garde tout le mois.

    Returns
    -------
    train_trips : pandas.DataFrame
        Les courses d'entraînement du périmètre.
    test_trips : pandas.DataFrame
        Les courses de test du périmètre.
    split : dict
        Les mois d'entraînement, le mois de test et le nombre de courses de
        test lues avant le filtre du périmètre.

    Raises
    ------
    RuntimeError
        Si le Data Lake est vide, si le mois de test en est absent, ou si
        aucun mois ne le précède.
    """
    dataset = data.clean_dataset(config)
    months = data.available_months(dataset)
    if not months:
        raise RuntimeError(f"aucun mois dans s3://{config.clean_dataset_path}"
                           " : lancer d'abord l'Ex 2")
    test_month = test_month or months[-1]
    if test_month not in months:
        raise RuntimeError(f"{data.format_month(test_month)} absent du Data "
                           "Lake")
    train_months = [month for month in months if month < test_month]
    if not train_months:
        raise RuntimeError("aucun mois antérieur au mois de test")
    frames = []
    for index, month in enumerate(train_months):
        trips = data.load_month(dataset, month, sample_size=sample_per_month,
                                seed=index)
        frames.append(trips[in_scope(trips)])
        LOG.info("%s : %d courses d'entraînement", data.format_month(month),
                 len(frames[-1]))
    test_all = data.load_month(dataset, test_month, sample_size=test_limit)
    test_trips = test_all[in_scope(test_all)].reset_index(drop=True)
    LOG.info("%s (test) : %d courses, dont %d dans le périmètre",
             data.format_month(test_month), len(test_all), len(test_trips))
    split = {"train_months": [data.format_month(m) for m in train_months],
             "test_month": data.format_month(test_month),
             "test_rows_read": int(len(test_all))}
    return pd.concat(frames, ignore_index=True), test_trips, split


def baselines(train_trips, test_trips):
    """Mesure deux références naïves, la moyenne et une droite.

    Un modèle n'a d'intérêt que s'il fait nettement mieux qu'elles.

    Parameters
    ----------
    train_trips : pandas.DataFrame
        Les courses d'entraînement.
    test_trips : pandas.DataFrame
        Les courses de test.

    Returns
    -------
    dict
        Les mesures (``regression_metrics``) du prix moyen et de la droite
        prix = a × distance + b, apprise sur l'entraînement.
    """
    mean = np.full(len(test_trips), train_trips[TARGET].mean())
    line = LinearRegression().fit(train_trips[["trip_distance"]],
                                  train_trips[TARGET])
    return {
        "moyenne": regression_metrics(test_trips[TARGET], mean),
        "droite_distance": regression_metrics(
            test_trips[TARGET], line.predict(test_trips[["trip_distance"]])),
    }


def metrics_by(test_trips, predictions, column):
    """Mesure l'erreur pour chaque valeur d'une colonne.

    Parameters
    ----------
    test_trips : pandas.DataFrame
        Les courses de test, avec la cible.
    predictions : numpy.ndarray
        Les prix prédits, dans l'ordre des courses.
    column : str
        La colonne entière qui découpe les courses (mode de paiement, code
        tarifaire...).

    Returns
    -------
    dict
        Pour chaque valeur de la colonne (« absent » si elle manque), ses
        mesures ``regression_metrics``.
    """
    labels = (pd.to_numeric(test_trips[column], errors="coerce")
              .astype("Int64").astype("string").fillna("absent"))
    frame = pd.DataFrame({"group": labels, "true": test_trips[TARGET],
                          "pred": predictions})
    return {name: regression_metrics(group["true"], group["pred"])
            for name, group in frame.groupby("group")}


def importances(model, test_trips, seed=0):
    """Importance des variables, la hausse du RMSE quand on les mélange.

    Mélanger une variable casse son lien avec le prix. Plus le RMSE monte,
    plus le modèle s'appuie sur elle.

    Parameters
    ----------
    model : taxi_fare.model.FareModel
        Le modèle entraîné.
    test_trips : pandas.DataFrame
        Les courses de test, avec la cible.
    seed : int, default 0
        Graine du tirage et des mélanges.

    Returns
    -------
    dict
        La hausse moyenne du RMSE, en dollars, pour chaque variable, de la
        plus importante à la moins importante.
    """
    sample = test_trips.sample(n=min(IMPORTANCE_ROWS, len(test_trips)),
                               random_state=seed)
    features = build_features(sample, model.zones)
    result = permutation_importance(
        model.pipeline, features, sample[TARGET],
        scoring="neg_root_mean_squared_error", n_repeats=3,
        random_state=seed)
    ranking = pd.Series(result.importances_mean, index=features.columns)
    return ranking.sort_values(ascending=False).round(3).to_dict()


def main(argv=None):
    """Entraîne, évalue, enregistre et renvoie le code de sortie.

    Parameters
    ----------
    argv : list of str, optional
        Les arguments ; par défaut ceux du programme.

    Returns
    -------
    int
        0 si le RMSE de test passe sous l'objectif de 10 $, 1 sinon ou si
        le Data Lake est injoignable.
    """
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s",
                        datefmt="%H:%M:%S")
    args = parse_args(argv)
    config = Config.from_env()
    LOG.info("Configuration : %s", config.describe())
    started = time.monotonic()

    try:
        train_trips, test_trips, split = load_split(
            config, args.test_month, args.sample_per_month, args.test_limit)
    except (OSError, RuntimeError) as error:
        LOG.error("Lecture du Data Lake impossible : %s", error)
        LOG.error("RustFS tourne-t-il (docker compose up -d) et l'Ex 2 "
                  "a-t-il rempli s3://%s ?", config.clean_dataset_path)
        return 1
    zones = load_zone_lookup(config.zone_lookup_path)
    reference = baselines(train_trips, test_trips)

    fit_started = time.monotonic()
    model = train(train_trips, zones, max_iter=args.max_iter)
    fit_seconds = time.monotonic() - fit_started
    predictions = model.predict(test_trips)
    scores = regression_metrics(test_trips[TARGET], predictions)

    metrics = {
        **split,
        "train_rows": int(len(train_trips)),
        "test_rows": int(len(test_trips)),
        "scope": "0 < trip_distance <= 100 et 0 < total_amount <= 1000",
        "rmse_target": RMSE_TARGET,
        "rmse_ok": scores["rmse"] < RMSE_TARGET,
        "model": scores,
        "baselines": reference,
        "trees": int(model.pipeline.named_steps["model"].n_iter_),
        "by_payment_type": metrics_by(test_trips, predictions,
                                      "payment_type"),
        "by_rate_code": metrics_by(test_trips, predictions, "RatecodeID"),
        "permutation_importance_rmse": importances(model, test_trips),
        "fit_seconds": round(fit_seconds, 1),
        "total_seconds": round(time.monotonic() - started, 1),
    }
    model.metadata = metrics
    model.save(config.model_path)
    args.metrics.parent.mkdir(parents=True, exist_ok=True)
    args.metrics.write_text(json.dumps(metrics, indent=2,
                                       ensure_ascii=False) + "\n")

    for name, values in [("moyenne", reference["moyenne"]),
                         ("droite (distance)", reference["droite_distance"]),
                         ("modèle", scores)]:
        LOG.info("%-18s RMSE %6.2f  MAE %6.2f  R² %.3f", name,
                 values["rmse"], values["mae"], values["r2"])
    LOG.info("Modèle : %s ; mesures : %s", config.model_path, args.metrics)
    if not metrics["rmse_ok"]:
        LOG.error("Objectif non atteint : RMSE %.2f >= %.0f", scores["rmse"],
                  RMSE_TARGET)
        return 1
    LOG.info("Objectif atteint : RMSE %.2f < %.0f", scores["rmse"],
             RMSE_TARGET)
    return 0


if __name__ == "__main__":
    sys.exit(main())
