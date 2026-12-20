"""Rapport de dérive (Evidently) : ``uv run python drift.py``.

Compare la période **avant le péage urbain** (octobre → décembre 2024,
référence) à la période **après** (janvier → mars 2025, courante). Le
péage de Manhattan (CBD, 0,75 $ par course en taxi) démarre le 5 janvier
2025.

Les colonnes comparées sont les 19 variables du modèle, la cible ``prix``
et les principaux montants de la course (dont ``cbd_congestion_fee``).
Les montants ne sont pas des variables du modèle : ils expliquent d'où
vient la dérive.

Sorties, dans ``reports/`` à la racine du dépôt :

- ``exo5-derive-peage.html`` : rapport Evidently interactif ;
- ``exo5-derive-peage.json`` : résumé (score et dérive par colonne).

Evidently choisit le test selon le type de colonne et la taille des
échantillons. Au-delà de 1000 lignes : distance de Wasserstein normée
pour les colonnes numériques, distance de Jensen-Shannon pour les
catégorielles, avec un seuil de 0,1. Une colonne est « en dérive » quand
la distance dépasse ce seuil.
"""

from __future__ import annotations

import argparse
import json
import logging
from collections.abc import Sequence
from pathlib import Path

import pandas as pd

from taxi_fare.config import REPO_ROOT
from taxi_fare.features import (
    BOOLEAN_FEATURES,
    CATEGORICAL_FEATURES,
    NUMERIC_FEATURES,
    TARGET,
    build_features,
    clean_training_rows,
    compute_target,
    to_requests,
)
from taxi_fare.loader import load_clean_trips

REFERENCE_MONTHS = ("2024-10", "2024-11", "2024-12")
CURRENT_MONTHS = ("2025-01", "2025-02", "2025-03")
AMOUNT_COLUMNS = ("fare_amount", "congestion_surcharge", "airport_fee",
                  "cbd_congestion_fee", "tolls_amount")
NUMERIC_COLUMNS = NUMERIC_FEATURES + (TARGET,) + AMOUNT_COLUMNS
CATEGORICAL_COLUMNS = CATEGORICAL_FEATURES + BOOLEAN_FEATURES
DEFAULT_OUTPUT = REPO_ROOT / "reports"
REPORT_NAME = "exo5-derive-peage"

log = logging.getLogger("taxi_fare.drift")


def drift_frame(trips: pd.DataFrame) -> pd.DataFrame:
    """Prépare les colonnes comparées par le rapport.

    Les courses aberrantes sont retirées (mêmes règles qu'à
    l'entraînement) pour que la dérive mesurée soit celle des courses
    normales.

    Parameters
    ----------
    trips : pandas.DataFrame
        Courses de ``nyc_clean``.

    Returns
    -------
    pandas.DataFrame
        Variables du modèle, cible et montants. Colonnes numériques en
        ``float``, catégorielles et booléennes en texte (types
        qu'Evidently traite sans ambiguïté).
    """
    kept = clean_training_rows(trips)
    frame = build_features(to_requests(kept))
    frame[TARGET] = compute_target(kept).to_numpy()
    for column in AMOUNT_COLUMNS:
        frame[column] = kept[column].to_numpy()
    for column in NUMERIC_COLUMNS:
        frame[column] = frame[column].astype(float)
    for column in CATEGORICAL_COLUMNS:
        frame[column] = frame[column].astype(str)
    return frame.loc[:, list(NUMERIC_COLUMNS + CATEGORICAL_COLUMNS)]


def run_report(reference: pd.DataFrame, current: pd.DataFrame):
    """Calcule le rapport de dérive Evidently.

    Parameters
    ----------
    reference, current : pandas.DataFrame
        Sorties de :func:`drift_frame` pour les deux périodes.

    Returns
    -------
    evidently.core.report.Snapshot
        Résultat du rapport (``save_html``, ``dict``).
    """
    from evidently import DataDefinition, Dataset, Report
    from evidently.presets import DataDriftPreset

    definition = DataDefinition(
        numerical_columns=list(NUMERIC_COLUMNS),
        categorical_columns=list(CATEGORICAL_COLUMNS))
    report = Report([DataDriftPreset()])
    return report.run(
        Dataset.from_pandas(current, data_definition=definition),
        Dataset.from_pandas(reference, data_definition=definition))


def _is_drift(method: str, score: float, threshold: float) -> bool:
    """Applique le seuil : distance au-dessus, ou p-value en dessous."""
    if "p_value" in method.lower() or "test" in method.lower():
        return score < threshold
    return score >= threshold


def summarize(snapshot) -> dict:
    """Extrait le résumé du rapport.

    Parameters
    ----------
    snapshot : evidently.core.report.Snapshot
        Résultat de :func:`run_report`.

    Returns
    -------
    dict
        ``share_drifted`` (part des colonnes en dérive) et ``columns`` :
        une entrée par colonne (méthode, score, seuil, dérive), triées
        par score décroissant.
    """
    columns, share = [], None
    for metric in snapshot.dict()["metrics"]:
        config = metric["config"]
        if config["type"].endswith("DriftedColumnsCount"):
            share = metric["value"]["share"]
        elif config["type"].endswith("ValueDrift"):
            score = float(metric["value"])
            columns.append({
                "column": config["column"],
                "method": config["method"],
                "score": round(score, 4),
                "threshold": config["threshold"],
                "drift": _is_drift(config["method"], score,
                                   config["threshold"]),
            })
    columns.sort(key=lambda c: c["score"], reverse=True)
    return {"share_drifted": share, "columns": columns}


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
        description="Rapport de dérive avant / après le péage urbain.")
    parser.add_argument("--reference-months", nargs="+",
                        default=REFERENCE_MONTHS, metavar="AAAA-MM",
                        help="période de référence (défaut : oct.-déc. 2024)")
    parser.add_argument("--current-months", nargs="+",
                        default=CURRENT_MONTHS, metavar="AAAA-MM",
                        help="période comparée (défaut : janv.-mars 2025)")
    parser.add_argument("--fraction", type=float, default=0.02,
                        help="part des courses lues (défaut 0.02)")
    parser.add_argument("--seed", type=int, default=1,
                        help="graine de l'échantillonnage")
    parser.add_argument("--source", type=Path, default=None,
                        help="dossier nyc_clean local (défaut : RustFS)")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT,
                        help="dossier de sortie (défaut : reports/)")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Point d'entrée de ``drift.py``.

    Parameters
    ----------
    argv : sequence of str, optional
        Arguments de la ligne de commande.

    Returns
    -------
    int
        Code de sortie (0 si tout s'est bien passé).
    """
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s",
                        datefmt="%H:%M:%S")
    args = parse_args(argv)

    frames = {}
    for name, months in (("reference", args.reference_months),
                         ("current", args.current_months)):
        trips = load_clean_trips(months, sample_fraction=args.fraction,
                                 seed=args.seed, source=args.source)
        frames[name] = drift_frame(trips)
        log.info("%s : %d courses (%s)", name, len(frames[name]),
                 ", ".join(months))

    snapshot = run_report(frames["reference"], frames["current"])
    summary = {
        "reference_months": list(args.reference_months),
        "current_months": list(args.current_months),
        "n_reference": len(frames["reference"]),
        "n_current": len(frames["current"]),
        "fraction": args.fraction,
        **summarize(snapshot),
    }

    args.output.mkdir(parents=True, exist_ok=True)
    html = args.output / f"{REPORT_NAME}.html"
    snapshot.save_html(str(html))
    (args.output / f"{REPORT_NAME}.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    drifted = [c for c in summary["columns"] if c["drift"]]
    log.info("%d colonnes sur %d en dérive : %s", len(drifted),
             len(summary["columns"]),
             ", ".join(f"{c['column']} ({c['score']:.2f})" for c in drifted))
    log.info("Rapport : %s", html)
    return 0
