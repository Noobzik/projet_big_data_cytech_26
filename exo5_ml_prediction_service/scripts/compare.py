"""Show every training run of results/ in one table, best validation RMSE first.

Example
-------
    uv run python scripts/compare.py
    uv run python scripts/compare.py --model route_linear --sort test_rmse
"""

import argparse
from pathlib import Path

import pandas as pd

from taxi_fare import config, evaluation


def parse_args():
    """Read the command line.

    Returns
    -------
    argparse.Namespace
        Parsed arguments.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--results-dir", type=Path, default=config.RESULTS_DIR)
    parser.add_argument("--sort", default="val_rmse",
                        choices=["val_rmse", "val_mae", "test_rmse", "test_mae",
                                 "test_r2", "fit_seconds", "run"])
    parser.add_argument("--model", help="only show the runs of this model")
    return parser.parse_args()


def main():
    """Print the comparison table."""
    args = parse_args()
    table = evaluation.load_results(args.results_dir)
    if table.empty:
        print(f"no results in {args.results_dir}: run scripts/train.py first")
        return
    if args.model:
        table = table[table["model"] == args.model]
    table = table.sort_values(args.sort, ascending=args.sort != "test_r2")
    with pd.option_context("display.max_columns", None, "display.width", 250,
                           "display.float_format", "{:.3f}".format):
        print(table.to_string(index=False))


if __name__ == "__main__":
    main()
