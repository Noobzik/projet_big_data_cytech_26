"""Estimate the total amount of one request with the saved model.

Run ``uv run --locked python predict.py --input PATH [--model PATH]`` from
this directory. The input is a JSON request, such as
``examples/internal.json``, and the model is the archive that
``train.py --save-model`` wrote, by default ``models/fare-v1.zip``. The
script prints only the result as JSON on standard output, with
``estimate_usd`` rounded to the cent, and its messages on standard error.
It never fits a model and opens no connection.

Exit status 0 means a handled request, estimated or refused. Status 2 means
an invalid command line, an input that is not readable strict JSON, or a
document that is not a request, all checked before the model loads. Status
1 means a missing, damaged, or incompatible artifact, or no time zone data
for a pickup date and time that passed its other checks.
"""

import argparse
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfoNotFoundError

import artifacts
import inference


def main(argv=None):
    """Estimate one request and print the result.

    Parameters
    ----------
    argv : list of str, optional
        Command line arguments. ``sys.argv`` is used when omitted.

    Returns
    -------
    int
        Exit status 0, 1, or 2.

    Raises
    ------
    SystemExit
        Raised by argparse, which ends the process with status 2 on an
        invalid command line, so no status is returned for it. ``--help``
        also raises it, with status 0.
    ValueError
        Raised by the model, or by ``json.dumps`` for an estimate that is
        not finite, and left as a traceback with status 1.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--input", type=Path, required=True,
                        help="JSON request to estimate")
    parser.add_argument("--model", type=Path, default=artifacts.ARCHIVE,
                        help=f"saved model (default: {artifacts.ARCHIVE})")
    arguments = parser.parse_args(argv)
    try:
        request = inference.decode(
            arguments.input.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print(f"predict.py: cannot read {arguments.input}: {error}",
              file=sys.stderr)
        return 2
    # The document is checked before the model loads, so an invalid
    # document exits with 2 whatever the artifact, and estimate raises no
    # ValueError for the document.
    try:
        inference.check_request(request)
    except ValueError as error:
        print(f"predict.py: not a request: {error}", file=sys.stderr)
        return 2
    try:
        model, manifest = artifacts.load(arguments.model)
    except (OSError, ValueError) as error:
        print(f"predict.py: cannot load the model: {error}", file=sys.stderr)
        return 1
    try:
        result = inference.estimate(request, model,
                                    manifest["selection"]["directions"])
    except ZoneInfoNotFoundError:
        print(f"predict.py: no time zone data holds {inference.NEW_YORK}",
              file=sys.stderr)
        return 1
    if result["estimate_usd"] is not None:
        result["estimate_usd"] = round(result["estimate_usd"], 2)
    print(json.dumps(result, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
