"""Train, compare, and test the fare models of the prediction specification.

Run ``uv run --locked python train.py [--report PATH] [--save-model [PATH]]``
from this directory. The script reads the May and June 2026 cleaned months
through interface I9, fits the baselines and the candidates on May, applies
the three June steps, measures the value of the destination, and freezes one
selection. It then tests the frozen model once on July and writes the JSON
report, by default ``build/m6-2-evaluation.json``. With ``--save-model``, it
then saves the model that July scored as the artifact of interface I10, by
default ``build/fare-v1.zip``. The versioned model ``models/fare-v1.zip``
changes only when that path is given. The months are fixed by the
specification. The RustFS settings come from the ``S3_*`` variables.
"""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

import artifacts
import candidates
import cleaned_months
import datasets
import evaluation

REPORT = Path("build") / "m6-2-evaluation.json"
# A run saves its model in the ignored build directory, so it never
# replaces the versioned artifacts.ARCHIVE unless that path is given.
SAVED_MODEL = Path("build") / "fare-v1.zip"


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


def evaluate(filesystem, bucket):
    """Run the June protocol, then the July test of the frozen selection.

    Parameters
    ----------
    filesystem : pyarrow.fs.FileSystem
        Filesystem that holds the bucket.
    bucket : str
        Bucket of the data lake.

    Returns
    -------
    report : dict
        The report of the June protocol, with the July test under ``july``.
    selection : evaluation.Selection
        The frozen selection.
    model : ZonePairMean or GradientBoosting
        The model that the July test fitted and scored.

    Raises
    ------
    ValueError
        From ``evaluation.july_test``, if a receipt of May or June or the
        May training trips changed between the June protocol and the July
        test. The July partition is then never opened.
    """
    report, selection = choose(filesystem, bucket)
    report["july"], model = evaluation.july_test(selection, filesystem,
                                                 bucket)
    return report, selection, model


def run(filesystem, bucket):
    """Run the June protocol, then the July test, and keep the report.

    Parameters
    ----------
    filesystem : pyarrow.fs.FileSystem
        Filesystem that holds the bucket.
    bucket : str
        Bucket of the data lake.

    Returns
    -------
    dict
        The report of ``evaluate``.

    Raises
    ------
    ValueError
        From ``evaluate``.
    """
    return evaluate(filesystem, bucket)[0]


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
    """Run the evaluation, write its report, and save the model on request.

    ``--save-model`` without a path writes ``SAVED_MODEL``, so the
    versioned model changes only when its path is given.

    Parameters
    ----------
    argv : list of str, optional
        Command line arguments. ``sys.argv`` is used when omitted.

    Returns
    -------
    int
        Exit status 0 of a complete run. A refused command line ends
        earlier through ``SystemExit``.

    Raises
    ------
    SystemExit
        From ``argparse``, with status 0 after ``--help``, or with status 2
        if the command line is invalid or if ``--report`` and
        ``--save-model`` name the same file. Nothing is read or written,
        except when only the written report shows that two spellings name
        one file, as on a disk that ignores case. The report is then kept
        and no archive is written.
    ValueError
        From ``cleaned_months.from_environment`` or ``evaluate``, before
        the report is written, or from ``artifacts.publish``, after it.
    OSError
        If the data cannot be read, or if the report or the archive cannot
        be written.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--report", type=Path, default=REPORT,
                        help=f"JSON report to write (default: {REPORT})")
    parser.add_argument("--save-model", type=Path, nargs="?",
                        const=SAVED_MODEL, metavar="PATH",
                        help="also save the model tested in July "
                        f"(default path: {SAVED_MODEL}, give "
                        f"{artifacts.ARCHIVE} to replace the versioned "
                        "model)")
    arguments = parser.parse_args(argv)
    # The report is written first, so one file for both would lose the
    # report to the archive, or an earlier archive to the report when the
    # publication fails.
    if arguments.save_model is not None and _same_file(
            arguments.report, arguments.save_model):
        parser.error("--report and --save-model name the same file")
    started = time.perf_counter()
    report = {"task": "M6.2",
              "runDate": datetime.now(timezone.utc).isoformat(
                  timespec="seconds"),
              "versions": artifacts.versions()}
    found, selection, model = evaluate(*cleaned_months.from_environment())
    report.update(found)
    report["runSeconds"] = time.perf_counter() - started
    arguments.report.parent.mkdir(parents=True, exist_ok=True)
    arguments.report.write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(summary(report, arguments.report))
    if arguments.save_model is not None:
        # On a disk that ignores case or Unicode normalization, two
        # spellings of a file not written yet can name one file. Only the
        # written report lets samefile see it, and the report is then kept.
        if _same_file(arguments.report, arguments.save_model):
            parser.error("--report and --save-model name the same file")
        artifacts.publish(arguments.save_model, model, selection, report)
        print(f"Model written to {arguments.save_model}.")
    return 0


def _same_file(first, second):
    # resolve makes both paths absolute and follows symbolic links, even
    # to a file not written yet. samefile also finds two hard links, but
    # only between existing files.
    if first.resolve() == second.resolve():
        return True
    try:
        return first.samefile(second)
    except OSError:
        return False


if __name__ == "__main__":
    sys.exit(main())
