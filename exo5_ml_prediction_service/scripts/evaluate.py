"""Evaluate a saved model on whole months it was not trained on, for example January 2025.

Example
-------
    uv run python scripts/evaluate.py --model models/lightgbm_final.joblib \\
        --months 2025-01 --run-name lightgbm_final_2025-01
"""

import argparse
from pathlib import Path

from taxi_fare import config, data, evaluation
from taxi_fare.validation import validate_training_frame


def parse_args(argv=None):
    """Read the command line.

    Parameters
    ----------
    argv : list of str, optional
        Arguments (default: the real command line).

    Returns
    -------
    argparse.Namespace
        Parsed arguments.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", type=Path, required=True, help=".joblib file of train.py")
    parser.add_argument("--months", nargs="+", required=True, metavar="YYYY-MM")
    parser.add_argument("--sample-frac", type=float, default=config.DEFAULT_SAMPLE_FRAC,
                        help=f"share of the rides of each month (default "
                             f"{config.DEFAULT_SAMPLE_FRAC})")
    parser.add_argument("--run-name", required=True, help="name of the results file")
    return parser.parse_args(argv)


def main(argv=None):
    """Evaluate the model with the filters it was trained with and save the results.

    Parameters
    ----------
    argv : list of str, optional
        Arguments (default: the real command line).
    """
    args = parse_args(argv)
    pipeline, run_config = evaluation.load_model(args.model)
    filters = run_config.get("filters", {})
    rules = data.FilterConfig(
        payment_types=tuple(filters.get("payment_types", config.DEFAULT_PAYMENT_TYPES)),
        max_price=filters.get("max_price", config.DEFAULT_MAX_PRICE))
    rides = data.prepare(args.months, rules, args.sample_frac, run_config.get("seed", 42))
    validate_training_frame(rides)
    metrics = {"test": evaluation.evaluate(pipeline, rides)}
    new_config = {**run_config, "split": "later months", "test_months": args.months,
                  "evaluated_model": args.model.name, "test_sample_frac": args.sample_frac}
    path = evaluation.save_results(args.run_name, new_config, metrics)
    overall = metrics["test"]["overall"]
    print(f"[{args.run_name}] {overall['n']:,} rides  RMSE {overall['rmse']:.3f}  "
          f"MAE {overall['mae']:.3f}  R2 {overall['r2']:.4f} -> {path}")


if __name__ == "__main__":
    main()
