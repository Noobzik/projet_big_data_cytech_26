"""Prédit le prix d'une ou plusieurs courses avec le modèle entraîné.

Une course décrite en ligne de commande ::

    python predict.py --pickup "2025-02-14 18:30" --pu 161 --do 132 \\
        --distance 17.5 --passengers 1 --ratecode 2 --payment 1

Un fichier CSV de courses (une ligne par course, colonnes de
``config.INPUT_COLUMNS``), résultat écrit dans un autre CSV ::

    python predict.py --input courses.csv --output predictions.csv
"""

import argparse
import sys
from pathlib import Path

import pandas as pd

from taxi_ml.data import build_features
from taxi_ml.model import load_model
from taxi_ml.validation import validate_inference_input

DEFAULT_MODEL = Path(__file__).parent / "models" / "model.joblib"


def parse_args(argv=None):
    """Lit les options de la ligne de commande.

    Parameters
    ----------
    argv : list of str or None, optional
        Arguments à analyser ; ``None`` pour ceux de ``sys.argv``.

    Returns
    -------
    argparse.Namespace
        Options de la course (ou du fichier) à prédire.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL,
                        help="modèle produit par train.py")
    parser.add_argument("--input", type=Path,
                        help="CSV de courses à prédire")
    parser.add_argument("--output", type=Path,
                        help="CSV où écrire les prédictions")
    course = parser.add_argument_group("course unique")
    course.add_argument("--pickup", help="date et heure, AAAA-MM-JJ HH:MM")
    course.add_argument("--pu", type=int, help="zone de départ (1 à 265)")
    course.add_argument("--do", type=int, help="zone d'arrivée (1 à 265)")
    course.add_argument("--distance", type=float, help="distance en miles")
    course.add_argument("--passengers", type=int,
                        help="nombre de passagers (vide = inconnu)")
    course.add_argument("--ratecode", type=int, default=1,
                        help="RatecodeID (1 = standard, 2 = JFK...)")
    course.add_argument("--payment", type=int, default=1,
                        help="payment_type (1 = carte, 2 = espèces...)")
    course.add_argument("--vendor", type=int, default=2,
                        help="VendorID (1, 2, 6 ou 7)")
    return parser.parse_args(argv)


def course_from_args(args):
    """Construit une course unique à partir des options.

    Parameters
    ----------
    args : argparse.Namespace
        Options lues par ``parse_args``.

    Returns
    -------
    pandas.DataFrame
        Une ligne avec les colonnes de ``config.INPUT_COLUMNS``.

    Raises
    ------
    ValueError
        Si une option obligatoire de la course manque.
    """
    required = {"--pickup": args.pickup, "--pu": args.pu,
                "--do": args.do, "--distance": args.distance}
    missing = [name for name, value in required.items() if value is None]
    if missing:
        raise ValueError("options manquantes : " + ", ".join(missing))
    return pd.DataFrame([{
        "tpep_pickup_datetime": args.pickup,
        "VendorID": args.vendor,
        "RatecodeID": args.ratecode,
        "payment_type": args.payment,
        "PULocationID": args.pu,
        "DOLocationID": args.do,
        "passenger_count": args.passengers,
        "trip_distance": args.distance,
    }])


def predict(pipeline, courses):
    """Contrôle les courses puis prédit leur prix.

    Parameters
    ----------
    pipeline : sklearn.pipeline.Pipeline
        Modèle chargé par ``taxi_ml.model.load_model``.
    courses : pandas.DataFrame
        Une ligne par course, colonnes de ``config.INPUT_COLUMNS``.

    Returns
    -------
    numpy.ndarray
        Prix prédit pour chaque course, en dollars, jamais négatif.

    Raises
    ------
    ValueError
        Si les courses ne passent pas le contrôle des entrées.
    """
    validate_inference_input(courses)
    return pipeline.predict(build_features(courses)).clip(min=0)


def main(argv=None):
    """Point d'entrée de l'inférence.

    Parameters
    ----------
    argv : list of str or None, optional
        Arguments de la ligne de commande.

    Returns
    -------
    int
        0 si la prédiction a réussi, 2 si l'entrée est invalide.
    """
    args = parse_args(argv)
    pipeline, meta = load_model(args.model)
    try:
        if args.input:
            courses = pd.read_csv(args.input)
        else:
            courses = course_from_args(args)
        prices = predict(pipeline, courses)
    except ValueError as err:
        print("Erreur : {}".format(err), file=sys.stderr)
        return 2

    column = "predicted_" + meta["target"]
    result = courses.assign(**{column: prices.round(2)})
    if args.output:
        result.to_csv(args.output, index=False)
        print("{} prédictions écrites dans {}".format(len(result),
                                                      args.output))
    elif len(result) == 1:
        print("Prix estimé ({}) : {:.2f} $".format(meta["target"],
                                                   prices[0]))
    else:
        print(result.to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
