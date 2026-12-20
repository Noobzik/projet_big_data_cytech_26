"""Random search of the LightGBM hyperparameters, compared on the validation part.

The trips are prepared once. Each trial adds trees until the validation RMSE stops
improving, so the number of trees is chosen at the same time. The test part is never read.

Example
-------
    uv run python scripts/tune_lightgbm.py --trials 15
"""

import argparse
import time

import lightgbm as lgb
import numpy as np
import pandas as pd

from taxi_fare import config, data
from taxi_fare.models import get_model

SEARCH_SPACE = {
    "num_leaves": [31, 63, 127, 255, 511],
    "min_child_samples": [20, 100, 500, 2000],
    "reg_lambda": [0.0, 1.0, 10.0, 100.0],
    "colsample_bytree": [0.6, 0.8, 1.0],
    "cat_smooth": [10, 50, 200],
    "cat_l2": [10, 50, 200],
    "min_data_per_group": [100, 500, 2000],
}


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
    parser.add_argument("--trials", type=int, default=15)
    parser.add_argument("--months", nargs="+", default=list(config.DEFAULT_MONTHS),
                        metavar="YYYY-MM")
    parser.add_argument("--sample-frac", type=float, default=config.DEFAULT_SAMPLE_FRAC)
    parser.add_argument("--learning-rate", type=float, default=0.1)
    parser.add_argument("--max-trees", type=int, default=2000)
    parser.add_argument("--patience", type=int, default=50,
                        help="trees without improvement before stopping a trial")
    parser.add_argument("--seed", type=int, default=config.DEFAULT_SEED)
    return parser.parse_args(argv)


def main(argv=None):
    """Run the trials and write them to ``results/tuning_lightgbm.csv``.

    Parameters
    ----------
    argv : list of str, optional
        Arguments (default: the real command line).
    """
    args = parse_args(argv)
    parts = data.prepare_splits(args.months, data.FilterConfig(), args.sample_frac, args.seed)
    train, validation = parts["train"], parts["validation"]
    del parts
    features = get_model("lightgbm")[:-1]
    x_train = features.fit_transform(train).astype("float32")
    x_validation = features.transform(validation).astype("float32")
    y_train, y_validation = train[config.TARGET], validation[config.TARGET]
    print(f"{len(x_train):,} training trips, {len(x_validation):,} validation trips", flush=True)

    rng = np.random.default_rng(args.seed)
    trials = []
    for number in range(args.trials):
        # the first trial is the reference: the default settings of the model
        params = {} if number == 0 else {
            key: rng.choice(values).item() for key, values in SEARCH_SPACE.items()}
        estimator = get_model("lightgbm", {
            **params, "learning_rate": args.learning_rate,
            "n_estimators": args.max_trees})[-1]
        start = time.perf_counter()
        estimator.fit(x_train, y_train, eval_X=x_validation, eval_y=y_validation,
                      eval_metric="rmse",
                      callbacks=[lgb.early_stopping(args.patience, verbose=False)])
        trials.append({
            **params, "learning_rate": args.learning_rate,
            "n_estimators": estimator.best_iteration_,
            "val_rmse": round(float(estimator.best_score_["valid_0"]["rmse"]), 4),
            "seconds": round(time.perf_counter() - start),
        })
        print(f"trial {number}: {trials[-1]}", flush=True)
        config.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(trials).sort_values("val_rmse").to_csv(
            config.RESULTS_DIR / "tuning_lightgbm.csv", index=False)


if __name__ == "__main__":
    main()
