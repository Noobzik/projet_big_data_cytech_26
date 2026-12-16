"""Entraînement du modèle de prix : ``uv run python train.py``.

1. charge les mois d'entraînement de ``nyc_clean`` (échantillon) ;
2. nettoie, construit les variables et entraîne le modèle ;
3. l'évalue sur les mois de test, à côté de la baseline TLC ;
4. enregistre le modèle et ses métriques dans ``artifacts/`` ;
5. enregistre le run dans MLflow (désactivable avec ``--no-mlflow``).
"""

from __future__ import annotations

import argparse
import json
import logging
import platform
import sys
import time
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path

import joblib
import sklearn

from taxi_fare.baseline import TlcFareBaseline
from taxi_fare.evaluation import (
    TARGET_RMSE,
    TEST_MONTHS,
    TRAIN_MONTHS,
    regression_metrics,
)
from taxi_fare.features import FEATURES, TARGET, make_training_set
from taxi_fare.loader import load_clean_trips
from taxi_fare.models import MODELS, make_model

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT = PROJECT_ROOT / "artifacts"
MODEL_FILE = "model.joblib"
METRICS_FILE = "metrics.json"

log = logging.getLogger("taxi_fare.train")


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Lit les options de la ligne de commande.

    Parameters
    ----------
    argv : sequence of str, optional
        Arguments (par défaut ceux du processus).

    Returns
    -------
    argparse.Namespace
        Options lues.
    """
    parser = argparse.ArgumentParser(
        description="Entraîne le modèle de prix des taxis jaunes.")
    parser.add_argument("--model", choices=sorted(MODELS), default="hgb",
                        help="modèle à entraîner (défaut : hgb)")
    parser.add_argument("--train-months", nargs="+", default=TRAIN_MONTHS,
                        metavar="AAAA-MM", help="mois d'entraînement")
    parser.add_argument("--test-months", nargs="+", default=TEST_MONTHS,
                        metavar="AAAA-MM", help="mois de test")
    parser.add_argument("--fraction", type=float, default=0.20,
                        help="part des courses d'entraînement (défaut 0.20)")
    parser.add_argument("--seed", type=int, default=1,
                        help="graine de l'échantillonnage")
    parser.add_argument("--source", type=Path, default=None,
                        help="dossier nyc_clean local (défaut : RustFS)")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT,
                        help="dossier de sortie (défaut : artifacts/)")
    parser.add_argument("--no-mlflow", action="store_true",
                        help="ne pas enregistrer le run dans MLflow")
    parser.add_argument("--mlflow-uri", default=None,
                        help="stockage MLflow (défaut : MLFLOW_TRACKING_URI "
                             "ou mlruns/ local)")
    return parser.parse_args(argv)


def train(args: argparse.Namespace) -> dict:
    """Entraîne, évalue et enregistre le modèle.

    Parameters
    ----------
    args : argparse.Namespace
        Options produites par :func:`parse_args`.

    Returns
    -------
    dict
        Métadonnées enregistrées dans ``metrics.json``.

    Raises
    ------
    ValueError
        Si un mois de test précède ou recoupe un mois d'entraînement.
    """
    if min(args.test_months) <= max(args.train_months):
        raise ValueError("Les mois de test doivent suivre les mois "
                         "d'entraînement (validation temporelle)")

    start = time.time()
    trips = load_clean_trips(args.train_months, sample_fraction=args.fraction,
                             seed=args.seed, source=args.source)
    X_train, y_train = make_training_set(trips)
    del trips
    log.info("Entraînement : %d courses (%s)", len(X_train),
             ", ".join(args.train_months))

    model = make_model(args.model).fit(X_train, y_train)
    fit_seconds = time.time() - start
    log.info("Modèle %s entraîné en %.0f s", args.model, fit_seconds)

    test = load_clean_trips(args.test_months, source=args.source)
    X_test, y_test = make_training_set(test)
    del test
    X_example = X_test.head(5)
    metrics = regression_metrics(y_test, model.predict(X_test))
    baseline = regression_metrics(
        y_test, TlcFareBaseline().fit(X_test).predict(X_test))
    log.info("Test %s (%d courses) : RMSE %.2f $ (baseline %.2f $), "
             "MAE %.2f $", ", ".join(args.test_months), len(X_test),
             metrics["rmse"], baseline["rmse"], metrics["mae"])

    report = {
        "model": args.model,
        "target": f"{TARGET} = total_amount - tip_amount",
        "features": list(FEATURES),
        "train_months": list(args.train_months),
        "test_months": list(args.test_months),
        "train_fraction": args.fraction,
        "seed": args.seed,
        "n_train": len(X_train),
        "n_test": len(X_test),
        "test_metrics": metrics,
        "baseline_test_metrics": baseline,
        "target_rmse": TARGET_RMSE,
        "fit_seconds": round(fit_seconds, 1),
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "versions": {"python": platform.python_version(),
                     "scikit-learn": sklearn.__version__},
    }
    if not args.no_mlflow:
        from taxi_fare.tracking import log_training_run, tracking_uri

        report["mlflow_run_id"] = log_training_run(
            model, report, X_example, uri=args.mlflow_uri)
        log.info("Run MLflow %s enregistré dans %s",
                 report["mlflow_run_id"], tracking_uri(args.mlflow_uri))
    args.output.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": model, "metadata": report},
                args.output / MODEL_FILE, compress=3)
    (args.output / METRICS_FILE).write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    log.info("Enregistré dans %s", args.output)
    return report


def tolerant_output() -> None:
    """Évite qu'un caractère non affichable fasse planter l'entraînement.

    Avec un serveur MLflow, la fin d'un run affiche un emoji (lien vers le
    run). Sous Windows, quand la sortie est redirigée (fichier, tube), son
    encodage (cp1252) ne le connaît pas : sans ce réglage, ``train.py``
    s'arrête sur une ``UnicodeEncodeError`` et le run reste « RUNNING ».
    Le caractère est alors écrit sous la forme ``\\U0001f3c3``.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="backslashreplace")


def main(argv: Sequence[str] | None = None) -> int:
    """Point d'entrée de ``train.py``.

    Parameters
    ----------
    argv : sequence of str, optional
        Arguments de la ligne de commande.

    Returns
    -------
    int
        Code de sortie (0 si tout s'est bien passé).
    """
    tolerant_output()
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s",
                        datefmt="%H:%M:%S")
    train(parse_args(argv))
    return 0
