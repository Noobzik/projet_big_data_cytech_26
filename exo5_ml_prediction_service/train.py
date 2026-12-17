"""Train, compare, and test the fare models of the prediction specification.

Run ``uv run --locked python train.py [--report PATH]`` from this
directory. The script reads the May and June 2026 cleaned months through
interface I9, fits the baselines and the candidates on May, applies the three
June steps, measures the value of the destination, and freezes one
selection. It then tests the frozen model once on July and writes the JSON
report, by default ``build/m6-2-evaluation.json``. The months are fixed by
the specification. The RustFS settings come from the ``S3_*`` variables.
No model is saved.
"""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import sys
import time

import numpy
import pyarrow
import sklearn

import candidates
import cleaned_months
import datasets
import evaluation

REPORT = Path("build") / "m6-2-evaluation.json"


def choose(filesystem, bucket):
    """Run the June protocol and freeze one selection.

    Parameters
    ----------
    filesystem : pyarrow.fs.FileSystem
        Filesystem that holds the bucket.
    bucket : str
        Bucket of the data lake.

    Returns
    -------
    report : dict
        Receipts, reads, datasets, baselines, Steps 1 to 3, the selection,
        and the value of the destination.
    selection : evaluation.Selection
        The frozen selection.
    """
    months = (datasets.TRAINING, datasets.VALIDATION)
    receipts, reads, trips = datasets.read(months, months, filesystem,
                                           bucket)
    may, june = trips[datasets.TRAINING], trips[datasets.VALIDATION]
    counts = evaluation.direction_counts(june)
    baselines = candidates.baselines(may)
    step1, step2, served = {}, {}, {}
    for candidate in candidates.PREFERENCE:
        step1[candidate], reference, keep = evaluation.step1(
            candidate, may, june)
        step2[candidate], model, directions = evaluation.step2(
            candidate, may, june, reference, keep, baselines, counts)
        served[candidate] = (model, keep, directions)
    step3 = evaluation.step3(served, june, baselines)
    chosen = step3["selection"]["selected"]
    model, keep, directions = served[chosen]
    selection = evaluation.freeze(chosen, keep, directions, may, baselines,
                                  receipts)
    report = {
        "receipts": {month: datasets.inputs(receipt)
                     for month, receipt in receipts.items()},
        "reads": reads,
        "datasets": datasets.summary(reads, trips),
        "preferenceOrder": list(candidates.PREFERENCE),
        "settings": candidates.SETTINGS,
        "baselines": baselines,
        "step1": step1,
        "step2": {"minimums": {"trips": evaluation.MINIMUM_TRIPS,
                               "dates": evaluation.MINIMUM_DATES},
                  "counts": counts, "candidates": step2},
        "step3": step3,
        "selection": selection.as_dict(),
        "destinationValue": evaluation.destination_value(
            selection, may, june, model),
    }
    return report, selection


def run(filesystem, bucket):
    """Run the June protocol, then the July test of the frozen selection.

    Parameters
    ----------
    filesystem : pyarrow.fs.FileSystem
        Filesystem that holds the bucket.
    bucket : str
        Bucket of the data lake.

    Returns
    -------
    dict
        The report of the June protocol, with the July test under ``july``.

    Raises
    ------
    ValueError
        From ``evaluation.july_test``, if a receipt of May or June or the
        May training trips changed between the June protocol and the July
        test. The July partition is then never opened.
    """
    report, selection = choose(filesystem, bucket)
    report["july"] = evaluation.july_test(selection, filesystem, bucket)
    return report


def versions():
    """Return the versions of Python and of the runtime libraries.

    Returns
    -------
    dict of str to str
        Version by name.
    """
    return {"python": platform.python_version(), "numpy": numpy.__version__,
            "pyarrow": pyarrow.__version__,
            "scikit-learn": sklearn.__version__}


def summary(report, path):
    """Describe the outcome of a run in a few lines.

    Parameters
    ----------
    report : dict
        Report of the run.
    path : pathlib.Path
        Where the report was written.

    Returns
    -------
    str
        The lines to print. An undefined July score is printed ``n/a``.
    """
    selection = report["selection"]
    july = report["july"]["overall"]
    shown = {name: "n/a" if july[name] is None else f"{july[name]:.4f}"
             for name in ("rmse", "mae", "r2")}
    directions = ", ".join(selection["directions"]) or "none"
    count = "kept" if selection["passengerCount"] else "not kept"
    return "\n".join([
        f"Selected {selection['candidate']}, passenger count {count}, "
        f"directions enabled: {directions}.",
        f"July: {july['servedTrips']} served trips, RMSE {shown['rmse']},"
        f" MAE {shown['mae']}, R2 {shown['r2']}.",
        f"Report written to {path} in {report['runSeconds']:.0f} s.",
    ])


def main(argv=None):
    """Run the evaluation and write its report.

    Parameters
    ----------
    argv : list of str, optional
        Command line arguments. ``sys.argv`` is used when omitted.

    Returns
    -------
    int
        Exit status 0.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--report", type=Path, default=REPORT,
                        help=f"JSON report to write (default: {REPORT})")
    arguments = parser.parse_args(argv)
    started = time.perf_counter()
    report = {"task": "M6.2",
              "runDate": datetime.now(timezone.utc).isoformat(
                  timespec="seconds"),
              "versions": versions()}
    report.update(run(*cleaned_months.from_environment()))
    report["runSeconds"] = time.perf_counter() - started
    arguments.report.parent.mkdir(parents=True, exist_ok=True)
    arguments.report.write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(summary(report, arguments.report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
