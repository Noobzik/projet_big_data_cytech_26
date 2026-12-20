"""Train a model, evaluate it and save the model and its results.

Two ways to split the data:

- random (default): 70 % train, 15 % validation, 15 % test inside each month of ``--months``.
  Tune on the validation part; the test part is only used with ``--evaluate-test``, once the
  settings are final;
- by time: ``--train-months`` and ``--test-months``, to check a model on later months.

Examples
--------
    uv run python scripts/train.py --model route_linear
    uv run python scripts/train.py --model lightgbm --param num_leaves=127 --sample-frac 0.05
    uv run python scripts/train.py --model lightgbm --no-month \\
        --train-months 2024-01 2024-02 --test-months 2024-03
"""

import argparse
import ast
import time

from taxi_fare import config, data, evaluation
from taxi_fare.features import ENCODINGS, ROUTE_FALLBACKS
from taxi_fare.models import REGISTRY, get_model
from taxi_fare.validation import validate_training_frame


def parse_param(text):
    """Parse one ``--param key=value`` into a pair.

    The value is read as a Python literal when possible (``0.05``, ``500``, ``True``,
    ``None``, ``(1, 2)``), otherwise kept as a string.

    Parameters
    ----------
    text : str
        ``key=value``.

    Returns
    -------
    tuple
        ``(key, value)``.

    Raises
    ------
    argparse.ArgumentTypeError
        If there is no ``=``.
    """
    if "=" not in text:
        raise argparse.ArgumentTypeError(f"expected key=value, got {text!r}")
    key, value = text.split("=", 1)
    try:
        return key.strip(), ast.literal_eval(value)
    except (ValueError, SyntaxError):
        return key.strip(), value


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
    parser.add_argument("--model", required=True, choices=sorted(REGISTRY),
                        help="model to train")
    parser.add_argument("--param", action="append", type=parse_param, default=[],
                        metavar="KEY=VALUE", help="hyperparameter of the model (repeatable)")
    parser.add_argument("--encoding", choices=ENCODINGS,
                        help="override the preprocessing of the model")
    parser.add_argument("--months", nargs="+", default=list(config.DEFAULT_MONTHS),
                        metavar="YYYY-MM",
                        help="months of the random split (default: all of 2024)")
    parser.add_argument("--evaluate-test", action="store_true",
                        help="also evaluate on the test part: only for the final settings")
    parser.add_argument("--train-months", nargs="+", metavar="YYYY-MM",
                        help="split by time: training months")
    parser.add_argument("--test-months", nargs="+", metavar="YYYY-MM",
                        help="split by time: test months")
    parser.add_argument("--sample-frac", type=float, default=config.DEFAULT_SAMPLE_FRAC,
                        help="fraction of the trips of each month used "
                             f"(default {config.DEFAULT_SAMPLE_FRAC})")
    parser.add_argument("--payment-types", nargs="+", type=int,
                        default=list(config.DEFAULT_PAYMENT_TYPES),
                        help="payment types kept (default: 1 card, 2 cash)")
    parser.add_argument("--max-price", type=float, default=config.DEFAULT_MAX_PRICE)
    parser.add_argument("--min-pair-count", type=int, default=config.DEFAULT_MIN_PAIR_COUNT,
                        help="training trips needed to trust a zone pair in RouteStats")
    parser.add_argument("--use-actual-distance", action="store_true",
                        help="use the real trip distance (comparison only, not a real use case)")
    parser.add_argument("--route-fallback", choices=ROUTE_FALLBACKS, default="pickup_zone",
                        help="first fallback of the rare pairs of zones (default pickup_zone)")
    parser.add_argument("--no-route-estimates", dest="use_route_estimates",
                        action="store_false",
                        help="do not use the estimated distance and duration (comparison only)")
    parser.add_argument("--usual-rate-code", action="store_true",
                        help="replace the recorded rate code (known at the end of the ride) by "
                             "the one found from the zones, at training and at prediction")
    parser.add_argument("--with-tip", action="store_true",
                        help="predict the total with the tip instead of the price before the tip "
                             "(comparison only, same rides)")
    parser.add_argument("--no-month", dest="use_month", action="store_false",
                        help="do not use the month as a feature")
    parser.add_argument("--seed", type=int, default=config.DEFAULT_SEED)
    parser.add_argument("--run-name", help="name of the run (default: model and time)")
    parser.add_argument("--no-save-model", action="store_true",
                        help="only write the results file, not the model")
    parser.add_argument("--refresh", action="store_true",
                        help="read the data lake again even if the months are cached")
    args = parser.parse_args(argv)
    if bool(args.train_months) != bool(args.test_months):
        parser.error("--train-months and --test-months go together")
    if args.train_months and set(args.train_months) & set(args.test_months):
        parser.error("a month cannot be in both --train-months and --test-months")
    return args


def load_parts(args, rules):
    """Load the training part and the evaluation parts asked on the command line.

    Parameters
    ----------
    args : argparse.Namespace
        Arguments of the script.
    rules : taxi_fare.data.FilterConfig
        Filter settings.

    Returns
    -------
    dict of str to pandas.DataFrame
        ``train``, then ``validation`` and/or ``test``.
    """
    options = (rules, args.sample_frac, args.seed, args.refresh)
    if args.train_months:
        return {"train": data.prepare(args.train_months, *options),
                "test": data.prepare(args.test_months, *options)}
    parts = data.prepare_splits(args.months, *options)
    if not args.evaluate_test:
        del parts["test"]
    return parts


def main(argv=None):
    """Run the whole training: data, fit, evaluation, results and model files.

    Parameters
    ----------
    argv : list of str, optional
        Arguments (default: the real command line).
    """
    args = parse_args(argv)
    params = dict(args.param)
    name = args.run_name or evaluation.run_name(args.model)
    rules = data.FilterConfig(payment_types=tuple(args.payment_types), max_price=args.max_price)

    print(f"[{name}] loading the trips ...")
    parts = load_parts(args, rules)
    if args.with_tip:
        parts = {part: trips.assign(**{config.TARGET: trips["total_amount"]})
                 for part, trips in parts.items()}
    for part in parts.values():
        validate_training_frame(part)
    print(f"[{name}] " + ", ".join(f"{part}: {len(t):,} trips" for part, t in parts.items()))
    train = parts["train"]

    pipeline = get_model(args.model, params, encoding=args.encoding,
                         min_pair_count=args.min_pair_count,
                         use_actual_distance=args.use_actual_distance,
                         use_month=args.use_month, route_fallback=args.route_fallback,
                         use_route_estimates=args.use_route_estimates,
                         usual_rate_code=args.usual_rate_code)
    start = time.perf_counter()
    pipeline.fit(train, train[config.TARGET])
    fit_seconds = round(time.perf_counter() - start, 1)
    print(f"[{name}] fitted in {fit_seconds} s, evaluating ...")

    metrics = {part: evaluation.evaluate(pipeline, trips) for part, trips in parts.items()}
    by_time = bool(args.train_months)
    run_config = {
        "model": args.model,
        "params": params,
        "encoding": args.encoding or REGISTRY[args.model].ENCODING,
        "split": "time" if by_time else "random",
        "train_months": args.train_months if by_time else args.months,
        "test_months": args.test_months if by_time else args.months,
        "sample_frac": args.sample_frac,
        "filters": rules.to_dict(),
        "min_pair_count": args.min_pair_count,
        "use_actual_distance": args.use_actual_distance,
        "use_month": args.use_month,
        "route_fallback": args.route_fallback,
        "use_route_estimates": args.use_route_estimates,
        "usual_rate_code": args.usual_rate_code,
        "with_tip": args.with_tip,
        "seed": args.seed,
        "fit_seconds": fit_seconds,
    }
    results_path = evaluation.save_results(name, run_config, metrics)
    if not args.no_save_model:
        model_path = evaluation.save_model(pipeline, run_config,
                                           config.MODELS_DIR / f"{name}.joblib")
        print(f"[{name}] model   -> {model_path}")
    print(f"[{name}] results -> {results_path}")
    for part in metrics:
        m = metrics[part]["overall"]
        print(f"[{name}] {part:<10} RMSE {m['rmse']:7.3f}  MAE {m['mae']:7.3f}  R2 {m['r2']:.4f}")


if __name__ == "__main__":
    main()
