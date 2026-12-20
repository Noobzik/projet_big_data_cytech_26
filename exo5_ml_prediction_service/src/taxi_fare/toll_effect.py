"""Effet du péage urbain sur le modèle : ``uv run python toll_effect.py``.

Le péage de Manhattan (CBD, 0,75 $ par course en taxi) démarre le
5 janvier 2025. Cette démo entraîne un modèle **avant le péage**
(octobre-novembre 2024) et suit, période par période et selon la zone de
la course, ce qui change ensuite :

- les **données** : péage payé, vitesse et durée des courses, prix ;
- l'**erreur du modèle** : RMSE et biais (positif si le modèle surestime).

Décembre 2024 sert de mois « avant » jamais vu par le modèle. Janvier est
coupé en deux au 5 : du 1er au 4 (avant le péage, semaine du Nouvel An)
et du 5 au 31. Octobre et novembre, mois d'entraînement, sont marqués
comme tels : leur erreur n'est pas une erreur de test.

Trois zones, selon les zones TLC de départ et d'arrivée
(:data:`~taxi_fare.features.CBD_ZONES`) :

- ``dans la zone`` : départ et arrivée dans la zone du péage ;
- ``entre ou sort`` : une seule des deux extrémités dans la zone ;
- ``hors zone`` : ni l'une ni l'autre.

Sorties, dans ``reports/`` à la racine du dépôt :

- ``exo5-effet-peage.csv`` : une ligne par zone et par période ;
- ``exo5-effet-peage.json`` : le même tableau et les chiffres clés.

Le run est aussi enregistré dans MLflow (expérience ``taxi-fare-peage``),
sans modèle ni version du registre : l'API ne le charge jamais.
"""

from __future__ import annotations

import argparse
import json
import logging
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from taxi_fare.config import REPO_ROOT
from taxi_fare.features import (
    CBD_START,
    CBD_ZONES,
    build_features,
    clean_training_rows,
    compute_target,
    make_training_set,
    to_requests,
)
from taxi_fare.loader import load_clean_trips
from taxi_fare.models import MODELS, make_model

TRAIN_MONTHS = ("2024-10", "2024-11")
EVAL_MONTHS = ("2024-10", "2024-11", "2024-12", "2025-01", "2025-02",
               "2025-03")
ZONES = ("dans la zone", "entre ou sort", "hors zone")
EXPERIMENT = "taxi-fare-peage"
DEFAULT_OUTPUT = REPO_ROOT / "reports"
REPORT_NAME = "exo5-effet-peage"

_START_MONTH = CBD_START.strftime("%Y-%m")
BEFORE_TOLL = f"{_START_MONTH} (1-{CBD_START.day - 1})"
"""Période de janvier 2025 avant le péage : ``2025-01 (1-4)``."""
AFTER_TOLL = f"{_START_MONTH} ({CBD_START.day}-31)"
"""Période de janvier 2025 après le péage : ``2025-01 (5-31)``."""

log = logging.getLogger("taxi_fare.toll_effect")


def toll_zone(trips: pd.DataFrame) -> pd.Series:
    """Classe chaque course selon sa position par rapport à la zone.

    Parameters
    ----------
    trips : pandas.DataFrame
        Courses avec ``pu_location_id`` et ``do_location_id``.

    Returns
    -------
    pandas.Series
        ``dans la zone``, ``entre ou sort`` ou ``hors zone``.
    """
    pu = trips["pu_location_id"].isin(CBD_ZONES)
    do = trips["do_location_id"].isin(CBD_ZONES)
    labels = np.select([pu & do, pu | do], ZONES[:2], ZONES[2])
    return pd.Series(labels, index=trips.index, name="zone")


def period(trips: pd.DataFrame) -> pd.Series:
    """Donne la période de chaque course : le mois, janvier coupé au 5.

    Parameters
    ----------
    trips : pandas.DataFrame
        Courses avec ``pickup_datetime``.

    Returns
    -------
    pandas.Series
        ``AAAA-MM``, ou :data:`BEFORE_TOLL` / :data:`AFTER_TOLL` pour le
        mois d'entrée en vigueur du péage. L'ordre alphabétique est
        l'ordre chronologique.
    """
    pickup = trips["pickup_datetime"]
    month = pickup.dt.strftime("%Y-%m")
    start_month = month == _START_MONTH
    labels = month.mask(start_month & (pickup < CBD_START), BEFORE_TOLL)
    labels = labels.mask(start_month & (pickup >= CBD_START), AFTER_TOLL)
    return labels.rename("periode")


def trip_frame(trips: pd.DataFrame, model,
               train_months: Sequence[str] = TRAIN_MONTHS) -> pd.DataFrame:
    """Décrit chaque course et l'erreur du modèle sur cette course.

    Parameters
    ----------
    trips : pandas.DataFrame
        Courses de ``nyc_clean``. Les aberrations sont retirées comme à
        l'entraînement.
    model : sklearn.base.RegressorMixin
        Modèle entraîné sur :data:`~taxi_fare.features.FEATURES`.
    train_months : sequence of str, default TRAIN_MONTHS
        Mois vus à l'entraînement, marqués dans la colonne ``jeu``.

    Returns
    -------
    pandas.DataFrame
        Une ligne par course : ``periode``, ``zone``, ``jeu``
        (``entrainement`` ou ``test``), ``prix``, ``peage``, ``vitesse``
        (mph), ``minutes``, ``prediction`` et ``erreur`` (prédiction moins
        prix).
    """
    kept = clean_training_rows(trips)
    prix = compute_target(kept)
    prediction = model.predict(build_features(to_requests(kept)))
    hours = (kept["dropoff_datetime"]
             - kept["pickup_datetime"]).dt.total_seconds() / 3600
    month = kept["pickup_datetime"].dt.strftime("%Y-%m")
    return pd.DataFrame({
        "periode": period(kept),
        "zone": toll_zone(kept),
        "jeu": np.where(month.isin(list(train_months)), "entrainement",
                        "test"),
        "prix": prix.astype(float),
        "peage": kept["cbd_congestion_fee"].fillna(0.0).astype(float),
        "vitesse": (kept["trip_distance"] / hours).astype(float),
        "minutes": (hours * 60).astype(float),
        "prediction": prediction,
        "erreur": prediction - prix.to_numpy(dtype=float),
    }, index=kept.index).reset_index(drop=True)


def period_table(frame: pd.DataFrame) -> pd.DataFrame:
    """Résume les courses par zone et par période.

    Parameters
    ----------
    frame : pandas.DataFrame
        Sortie de :func:`trip_frame`.

    Returns
    -------
    pandas.DataFrame
        Une ligne par zone et par période : ``courses``, ``jeu``,
        ``peage_moyen``, ``prix_moyen``, ``vitesse_mediane``,
        ``minutes_mediane``, ``rmse`` et ``biais`` du modèle.
    """
    grouped = frame.groupby(["zone", "periode"], sort=True)
    table = grouped.agg(
        courses=("prix", "size"),
        jeu=("jeu", "first"),
        peage_moyen=("peage", "mean"),
        prix_moyen=("prix", "mean"),
        vitesse_mediane=("vitesse", "median"),
        minutes_mediane=("minutes", "median"),
        biais=("erreur", "mean"),
    )
    table["rmse"] = grouped["erreur"].apply(
        lambda e: float(np.sqrt(np.mean(np.square(e)))))
    columns = ["courses", "jeu", "peage_moyen", "prix_moyen",
               "vitesse_mediane", "minutes_mediane", "rmse", "biais"]
    return table[columns].reset_index()


def key_figures(table: pd.DataFrame) -> dict:
    """Compare la zone du péage avant et après, à partir du tableau.

    « Avant » regroupe les mois de 2024, « après » les périodes à partir
    du 5 janvier 2025 (moyenne des périodes, pondérée par les courses).
    La semaine du 1er au 4 janvier, atypique, n'entre dans aucun des deux.

    Parameters
    ----------
    table : pandas.DataFrame
        Sortie de :func:`period_table`.

    Returns
    -------
    dict
        Par zone : vitesse, prix, péage et biais du modèle, avant et
        après. Le biais « avant » ne compte que les mois de test.
    """
    figures = {}
    after = table["periode"] >= AFTER_TOLL
    before = table["periode"] < _START_MONTH
    for zone, rows in table.groupby("zone"):
        zone_figures = {}
        for name, mask in (("avant", before), ("apres", after)):
            part = rows[mask.loc[rows.index]]
            weights = part["courses"]
            tested = part[part["jeu"] == "test"]
            zone_figures[name] = {
                "periodes": part["periode"].tolist(),
                "vitesse_mediane": _weighted(part["vitesse_mediane"],
                                             weights),
                "prix_moyen": _weighted(part["prix_moyen"], weights),
                "peage_moyen": _weighted(part["peage_moyen"], weights),
                "biais_test": _weighted(tested["biais"], tested["courses"]),
            }
        figures[zone] = zone_figures
    return figures


def _weighted(values: pd.Series, weights: pd.Series) -> float | None:
    """Moyenne pondérée, ``None`` si aucune ligne."""
    if weights.sum() == 0:
        return None
    return round(float(np.average(values, weights=weights)), 3)


def log_toll_run(summary: dict, table: pd.DataFrame,
                 uri: str | None = None) -> str:
    """Enregistre la démo dans MLflow (expérience ``taxi-fare-peage``).

    Les métriques par période sont enregistrées avec un ``step`` (0 pour
    la première période, etc.) : l'interface MLflow les trace en courbe.
    Aucun modèle n'est enregistré, le registre de l'API ne change pas.

    Parameters
    ----------
    summary : dict
        Contenu de ``exo5-effet-peage.json``.
    table : pandas.DataFrame
        Sortie de :func:`period_table`.
    uri : str, optional
        Adresse du stockage MLflow (voir
        :func:`~taxi_fare.tracking.tracking_uri`).

    Returns
    -------
    str
        Identifiant du run.
    """
    import mlflow

    from taxi_fare.tracking import _artifact_location, _git_commit
    from taxi_fare.tracking import tracking_uri as resolve

    uri = resolve(uri)
    mlflow.set_tracking_uri(uri)
    if mlflow.get_experiment_by_name(EXPERIMENT) is None:
        mlflow.create_experiment(EXPERIMENT,
                                 artifact_location=_artifact_location(uri))
    mlflow.set_experiment(EXPERIMENT)
    periods = sorted(table["periode"].unique())
    with mlflow.start_run(run_name=f"{summary['model']}-avant-peage") as run:
        mlflow.log_params({
            "model": summary["model"],
            "train_months": ",".join(summary["train_months"]),
            "eval_months": ",".join(summary["eval_months"]),
            "train_fraction": summary["train_fraction"],
            "eval_fraction": summary["eval_fraction"],
            "n_train": summary["n_train"],
            "periodes": " | ".join(periods),
        })
        slug = {"dans la zone": "zone", "entre ou sort": "entre_sort",
                "hors zone": "hors_zone"}
        for row in table.itertuples(index=False):
            step = periods.index(row.periode)
            prefix = slug[row.zone]
            mlflow.log_metrics({
                f"{prefix}_vitesse": row.vitesse_mediane,
                f"{prefix}_peage": row.peage_moyen,
                f"{prefix}_prix": row.prix_moyen,
                f"{prefix}_rmse": row.rmse,
                f"{prefix}_biais": row.biais,
            }, step=step)
        mlflow.set_tags({"git_commit": _git_commit(),
                         "peage_debut": CBD_START.date().isoformat()})
        mlflow.log_dict(summary, f"{REPORT_NAME}.json")
        return run.info.run_id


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
        description="Effet du péage urbain sur un modèle entraîné avant.")
    parser.add_argument("--model", choices=sorted(MODELS), default="hgb",
                        help="modèle à entraîner (défaut : hgb)")
    parser.add_argument("--train-months", nargs="+", default=TRAIN_MONTHS,
                        metavar="AAAA-MM",
                        help="mois d'entraînement (défaut : oct.-nov. 2024)")
    parser.add_argument("--eval-months", nargs="+", default=EVAL_MONTHS,
                        metavar="AAAA-MM",
                        help="mois décrits (défaut : oct. 2024-mars 2025)")
    parser.add_argument("--train-fraction", type=float, default=0.1,
                        help="part des courses d'entraînement (défaut 0.1)")
    parser.add_argument("--fraction", type=float, default=0.05,
                        help="part des courses décrites (défaut 0.05)")
    parser.add_argument("--seed", type=int, default=1,
                        help="graine des échantillons")
    parser.add_argument("--source", type=Path, default=None,
                        help="dossier nyc_clean local (défaut : RustFS)")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT,
                        help="dossier de sortie (défaut : reports/)")
    parser.add_argument("--no-mlflow", action="store_true",
                        help="ne pas enregistrer le run dans MLflow")
    parser.add_argument("--mlflow-uri", default=None,
                        help="stockage MLflow (défaut : MLFLOW_TRACKING_URI "
                             "ou mlruns/ local)")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Point d'entrée de ``toll_effect.py``.

    Parameters
    ----------
    argv : sequence of str, optional
        Arguments de la ligne de commande.

    Returns
    -------
    int
        Code de sortie (0 si tout s'est bien passé).
    """
    from taxi_fare.train import tolerant_output

    tolerant_output()
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s",
                        datefmt="%H:%M:%S")
    args = parse_args(argv)

    trips = load_clean_trips(args.train_months,
                             sample_fraction=args.train_fraction,
                             seed=args.seed, source=args.source)
    X, y = make_training_set(trips)
    del trips
    model = make_model(args.model).fit(X, y)
    log.info("Modèle %s entraîné avant le péage : %d courses (%s)",
             args.model, len(X), ", ".join(args.train_months))

    frames = []
    for month in args.eval_months:
        trips = load_clean_trips([month], sample_fraction=args.fraction,
                                 seed=args.seed + 1, source=args.source)
        frames.append(trip_frame(trips, model, args.train_months))
        log.info("%s : %d courses", month, len(frames[-1]))
    table = period_table(pd.concat(frames, ignore_index=True))

    summary = {
        "model": args.model,
        "train_months": list(args.train_months),
        "eval_months": list(args.eval_months),
        "train_fraction": args.train_fraction,
        "eval_fraction": args.fraction,
        "n_train": len(X),
        "toll_start": CBD_START.date().isoformat(),
        "chiffres_cles": key_figures(table),
        "periodes": table.round(3).to_dict(orient="records"),
    }
    if not args.no_mlflow:
        summary["mlflow_run_id"] = log_toll_run(summary, table,
                                                args.mlflow_uri)
        log.info("Run MLflow %s (expérience %s)", summary["mlflow_run_id"],
                 EXPERIMENT)

    args.output.mkdir(parents=True, exist_ok=True)
    table.round(3).to_csv(args.output / f"{REPORT_NAME}.csv", index=False)
    (args.output / f"{REPORT_NAME}.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    zone = summary["chiffres_cles"].get(ZONES[0])
    if zone is not None:
        log.info("Dans la zone : vitesse %s -> %s mph, prix %s -> %s $, "
                 "biais du modèle %s -> %s $",
                 zone["avant"]["vitesse_mediane"],
                 zone["apres"]["vitesse_mediane"],
                 zone["avant"]["prix_moyen"], zone["apres"]["prix_moyen"],
                 zone["avant"]["biais_test"], zone["apres"]["biais_test"])
    log.info("Rapport : %s", args.output / f"{REPORT_NAME}.csv")
    return 0
