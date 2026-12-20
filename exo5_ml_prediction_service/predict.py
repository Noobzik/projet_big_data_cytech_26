"""Ex 5, script d'inférence avec le modèle entraîné par train.py.

Deux usages, depuis ``exo5_ml_prediction_service/``

    # une course, décrite en JSON
    uv run python predict.py --trip '{"tpep_pickup_datetime":
        "2026-10-15 08:00", "PULocationID": 161, "DOLocationID": 237,
        "trip_distance": 3.2, "passenger_count": 1, "VendorID": 2,
        "RatecodeID": 1, "payment_type": 1}'

    # les courses d'un mois du Data Lake, avec mesure de l'erreur
    uv run python predict.py --month 2026-10 --limit 100000 \\
        --output predictions.parquet
"""
import argparse
import json
import sys
from pathlib import Path

from taxi_fare import data
from taxi_fare.config import Config
from taxi_fare.model import FareModel, regression_metrics
from taxi_fare.validation import TARGET, InputDataError, in_scope


def parse_args(argv):
    """Lit les options de la ligne de commande.

    Parameters
    ----------
    argv : list of str or None
        Les arguments ; ``None`` lit ceux du programme (``sys.argv``).

    Returns
    -------
    argparse.Namespace
        Les options ``trip`` ou ``month``, puis ``limit`` et ``output``.
    """
    parser = argparse.ArgumentParser(
        description="Prédit le prix payé de courses de taxi jaune.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--trip", help="une course, en JSON")
    source.add_argument("--month", type=data.parse_month,
                        help="un mois du Data Lake, AAAA-MM")
    parser.add_argument("--limit", type=int, default=None,
                        help="nombre maximal de courses du mois")
    parser.add_argument("--output", type=Path,
                        help="fichier Parquet où écrire les prédictions")
    return parser.parse_args(argv)


def predict_trip(model, text):
    """Prédit le prix d'une course décrite en JSON et l'affiche.

    Parameters
    ----------
    model : taxi_fare.model.FareModel
        Le modèle entraîné.
    text : str
        La course en JSON, une clé par colonne de ``INPUT_COLUMNS``.

    Returns
    -------
    float
        Le prix prédit, en dollars.

    Raises
    ------
    InputDataError
        Si le JSON n'est pas un objet ou si la course sort du contrat.
    """
    trip = json.loads(text)
    if not isinstance(trip, dict):
        raise InputDataError("la course doit être un objet JSON {...}")
    price = model.predict_one(trip)
    print(f"Prix estimé : {price:.2f} $")
    return price


def predict_month(model, config, month, limit=None, output=None):
    """Prédit les courses d'un mois du Data Lake et mesure l'erreur.

    Parameters
    ----------
    model : taxi_fare.model.FareModel
        Le modèle entraîné.
    config : taxi_fare.config.Config
        L'accès au Data Lake.
    month : tuple of int
        Le mois ``(année, mois)`` à prédire.
    limit : int, optional
        Nombre maximal de courses, tirées au hasard ; par défaut tout le
        mois.
    output : pathlib.Path, optional
        Fichier Parquet où écrire les courses et leur prix prédit.

    Returns
    -------
    dict
        Les mesures ``regression_metrics`` des prédictions.

    Raises
    ------
    RuntimeError
        Si le mois n'a aucune course du périmètre dans le Data Lake.
    """
    dataset = data.clean_dataset(config)
    trips = data.load_month(dataset, month, sample_size=limit)
    trips = trips[in_scope(trips)].reset_index(drop=True)
    if trips.empty:
        raise RuntimeError(f"aucune course pour {data.format_month(month)} "
                           f"dans s3://{config.clean_dataset_path}")
    trips["predicted_total_amount"] = model.predict(trips).round(2)
    scores = regression_metrics(trips[TARGET],
                                trips["predicted_total_amount"])
    print(f"{data.format_month(month)} : {scores['rows']} courses, "
          f"RMSE {scores['rmse']:.2f}, MAE {scores['mae']:.2f}, "
          f"R² {scores['r2']:.3f}")
    print(trips[["PULocationID", "DOLocationID", "trip_distance",
                 TARGET, "predicted_total_amount"]].head(10)
          .to_string(index=False))
    if output is not None:
        trips.to_parquet(output, index=False)
        print(f"Prédictions écrites dans {output}")
    return scores


def main(argv=None):
    """Charge le modèle, prédit et renvoie le code de sortie.

    Parameters
    ----------
    argv : list of str, optional
        Les arguments ; par défaut ceux du programme.

    Returns
    -------
    int
        0 si tout va bien, 1 si le modèle ou les données manquent, 2 si
        l'entrée sort du contrat.
    """
    args = parse_args(argv)
    config = Config.from_env()
    try:
        model = FareModel.load(config.model_path)
        if args.trip is not None:
            predict_trip(model, args.trip)
        else:
            predict_month(model, config, args.month, args.limit,
                          args.output)
    except (InputDataError, json.JSONDecodeError) as error:
        print(f"Entrée invalide : {error}", file=sys.stderr)
        return 2
    except (OSError, RuntimeError) as error:
        print(f"Erreur : {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
