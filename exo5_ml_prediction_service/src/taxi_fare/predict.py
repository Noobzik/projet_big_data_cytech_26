"""Devis : prix estimé de courses à venir, ``uv run python predict.py``.

Deux usages ::

    # une course
    uv run python predict.py --pickup "2025-03-14 18:30" --pu 161 --do 132 \
        --distance 17.5 --ratecode 2

    # un fichier de demandes (CSV ou parquet) -> CSV avec prix_estime
    uv run python predict.py --input demandes.csv --output devis.csv

Les demandes sont validées par
:class:`~taxi_fare.schema.TripRequestSchema`, le même schéma qu'à
l'entraînement : une colonne manquante ou une valeur hors contrat est
refusée avec un message explicite.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pandera.errors

from taxi_fare.features import build_features
from taxi_fare.train import DEFAULT_OUTPUT, MODEL_FILE

PREDICTION = "prix_estime"
_TRUE = {"true", "1", "yes", "oui", "vrai"}


def load_bundle(path: Path = DEFAULT_OUTPUT / MODEL_FILE) -> dict:
    """Charge le modèle enregistré par ``train.py``.

    Parameters
    ----------
    path : pathlib.Path, optional
        Fichier ``model.joblib`` (défaut : ``artifacts/model.joblib``).

    Returns
    -------
    dict
        ``{"model": estimateur, "metadata": dict}``.

    Raises
    ------
    FileNotFoundError
        Si le modèle n'a pas encore été entraîné.
    """
    if not Path(path).is_file():
        raise FileNotFoundError(
            f"Modèle introuvable : {path}. Lancer d'abord "
            "« uv run python train.py ».")
    return joblib.load(path)


def predict_prices(requests: pd.DataFrame, bundle: dict) -> pd.Series:
    """Estime le prix hors pourboire de chaque demande.

    Parameters
    ----------
    requests : pandas.DataFrame
        Demandes au format :class:`~taxi_fare.schema.TripRequestSchema`.
    bundle : dict
        Modèle chargé par :func:`load_bundle`.

    Returns
    -------
    pandas.Series
        Prix estimés en dollars (arrondis au centime, jamais négatifs),
        même index que ``requests``.
    """
    requests = requests.copy()
    if requests.get("flex_fare") is not None \
            and requests["flex_fare"].dtype == object:
        requests["flex_fare"] = (requests["flex_fare"].astype(str)
                                 .str.strip().str.lower().isin(_TRUE))
    features = build_features(requests)
    prices = np.clip(bundle["model"].predict(features), 0, None)
    return pd.Series(prices, index=requests.index, name=PREDICTION).round(2)


def read_requests(path: Path) -> pd.DataFrame:
    """Lit un fichier de demandes (CSV ou parquet).

    Parameters
    ----------
    path : pathlib.Path
        Fichier ``.csv`` ou ``.parquet``.

    Returns
    -------
    pandas.DataFrame
        Demandes, ``pickup_datetime`` converti en date.
    """
    if path.suffix.lower() == ".parquet":
        frame = pd.read_parquet(path)
    else:
        frame = pd.read_csv(path)
    frame["pickup_datetime"] = pd.to_datetime(frame["pickup_datetime"])
    return frame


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
        description="Estime le prix d'une course de taxi jaune avant le "
                    "départ.")
    parser.add_argument("--model", type=Path,
                        default=DEFAULT_OUTPUT / MODEL_FILE,
                        help="modèle entraîné (défaut : artifacts/)")
    parser.add_argument("--input", type=Path,
                        help="fichier de demandes (.csv ou .parquet)")
    parser.add_argument("--output", type=Path,
                        help="CSV de sortie (défaut : affichage)")
    single = parser.add_argument_group("course unique")
    single.add_argument("--pickup", help="date et heure, AAAA-MM-JJ HH:MM")
    single.add_argument("--pu", type=int, help="zone TLC de départ")
    single.add_argument("--do", type=int, help="zone TLC d'arrivée")
    single.add_argument("--distance", type=float, help="distance en miles")
    single.add_argument("--ratecode", type=int, default=1,
                        help="code tarifaire (défaut 1 : standard)")
    single.add_argument("--vendor", type=int, default=2,
                        help="fournisseur (défaut 2 : Curb)")
    single.add_argument("--passengers", type=int, default=1,
                        help="nombre de passagers (défaut 1)")
    single.add_argument("--flex", action="store_true",
                        help="course Flex Fare (prix fixé à la réservation)")
    args = parser.parse_args(argv)
    one = [args.pickup, args.pu, args.do, args.distance]
    if args.input is None and None in one:
        parser.error("donner --input, ou --pickup, --pu, --do et "
                     "--distance pour une course")
    return args


def single_request(args: argparse.Namespace) -> pd.DataFrame:
    """Construit une demande à partir des options d'une course unique.

    Parameters
    ----------
    args : argparse.Namespace
        Options produites par :func:`parse_args`.

    Returns
    -------
    pandas.DataFrame
        Une ligne au format de la demande.
    """
    return pd.DataFrame({
        "pickup_datetime": [pd.Timestamp(args.pickup)],
        "pu_location_id": [args.pu],
        "do_location_id": [args.do],
        "trip_distance": [args.distance],
        "passenger_count": [args.passengers],
        "ratecode_id": [args.ratecode],
        "vendor_id": [args.vendor],
        "flex_fare": [args.flex],
    })


def main(argv: Sequence[str] | None = None) -> int:
    """Point d'entrée de ``predict.py``.

    Parameters
    ----------
    argv : sequence of str, optional
        Arguments de la ligne de commande.

    Returns
    -------
    int
        0 si tout s'est bien passé, 1 si le modèle manque ou si les
        demandes sont invalides.
    """
    args = parse_args(argv)
    try:
        bundle = load_bundle(args.model)
        requests = (read_requests(args.input) if args.input is not None
                    else single_request(args))
        prices = predict_prices(requests, bundle)
    except (FileNotFoundError, pandera.errors.SchemaError) as error:
        print(f"Erreur : {error}", file=sys.stderr)
        return 1

    if args.input is None:
        print(f"Prix estimé (hors pourboire) : {prices.iloc[0]:.2f} $")
        return 0
    result = requests.assign(**{PREDICTION: prices})
    if args.output is None:
        print(result.to_string(index=False))
    else:
        result.to_csv(args.output, index=False)
        print(f"{len(result)} devis écrits dans {args.output}")
    return 0
