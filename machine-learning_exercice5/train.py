"""Entraîne le modèle de prédiction du prix d'une course.

Exemple ::

    python train.py --months 2025-01 2025-02 2026-10 --sample 2000000
"""

import argparse
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from sklearn.model_selection import train_test_split

from taxi_ml import config
from taxi_ml.data import build_features, load_clean_data
from taxi_ml.model import build_pipeline, evaluate, save_model
from taxi_ml.validation import validate_training_data

DEFAULT_OUTPUT = Path(__file__).parent / "models" / "model.joblib"


def parse_args(argv=None):
    """Lit les options de la ligne de commande.

    Parameters
    ----------
    argv : list of str or None, optional
        Arguments à analyser ; ``None`` pour ceux de ``sys.argv``.

    Returns
    -------
    argparse.Namespace
        Options ``months``, ``target``, ``sample``, ``test_size`` et
        ``output``.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--months", nargs="+",
                        default=list(config.DEFAULT_MONTHS),
                        help="mois à utiliser, au format AAAA-MM")
    parser.add_argument("--target", choices=config.TARGETS,
                        default=config.DEFAULT_TARGET,
                        help="colonne à prédire")
    parser.add_argument("--sample", type=int, default=2_000_000,
                        help="nombre de courses tirées (0 = toutes)")
    parser.add_argument("--test-size", type=float, default=0.2,
                        help="part des courses gardée pour le test")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT,
                        help="fichier .joblib du modèle entraîné")
    return parser.parse_args(argv)


def main(argv=None):
    """Charge, contrôle, entraîne, évalue et enregistre le modèle.

    Parameters
    ----------
    argv : list of str or None, optional
        Arguments de la ligne de commande.

    Returns
    -------
    int
        0 si le RMSE de test respecte l'objectif du sujet, 1 sinon.
    """
    args = parse_args(argv)
    start = time.time()

    print("Lecture de nyc_clean ({}) ...".format(", ".join(args.months)))
    df = load_clean_data(args.months, args.target, args.sample or None)
    print("  {:,} courses chargées".format(len(df)))

    validate_training_data(df, args.target)
    print("  contrôle des données : OK")

    X = build_features(df)
    y = df[args.target].astype("float64")
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=args.test_size, random_state=config.RANDOM_STATE
    )

    print("Entraînement sur {:,} courses ...".format(len(X_train)))
    pipeline = build_pipeline()
    pipeline.fit(X_train, y_train)

    metrics = {
        "train": evaluate(y_train, pipeline.predict(X_train)),
        "test": evaluate(y_test, pipeline.predict(X_test)),
    }
    print("\n{:<8}{:>10}{:>10}{:>8}".format("", "RMSE $", "MAE $", "R2"))
    for name, m in metrics.items():
        print("{:<8}{:>10.3f}{:>10.3f}{:>8.4f}".format(
            name, m["rmse"], m["mae"], m["r2"]))

    args.output.parent.mkdir(parents=True, exist_ok=True)
    save_model(pipeline, args.output, {
        "target": args.target,
        "months": args.months,
        "n_train": len(X_train),
        "n_test": len(X_test),
        "metrics": metrics,
        "trained_at": datetime.now(timezone.utc).isoformat(),
    })
    print("\nModèle enregistré : {}".format(args.output))
    print("Durée : {:.0f} s".format(time.time() - start))

    rmse = metrics["test"]["rmse"]
    if rmse >= config.RMSE_THRESHOLD:
        print("ATTENTION : RMSE de test {:.2f} >= objectif {:.0f}".format(
            rmse, config.RMSE_THRESHOLD))
        return 1
    print("Objectif atteint : RMSE de test {:.2f} < {:.0f}".format(
        rmse, config.RMSE_THRESHOLD))
    return 0


if __name__ == "__main__":
    sys.exit(main())
