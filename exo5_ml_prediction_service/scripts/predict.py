"""Predict the price (before tip) of taxi rides when getting in the cab.

Examples
--------
One ride (JFK to Upper East Side North, a Wednesday at 8:30):

    uv run python scripts/predict.py --model models/<run>.joblib \\
        --pickup-zone 132 --dropoff-zone 236 --pickup-datetime "2024-04-10 08:30"

Many rides, from a parquet or CSV file with the columns of config.REQUEST_COLUMNS:

    uv run python scripts/predict.py --model models/<run>.joblib \\
        --input rides.parquet --output predictions.parquet
"""

import argparse
import sys
from pathlib import Path

import pandas as pd

from taxi_fare import config, evaluation
from taxi_fare.validation import DataValidationError, validate_request_frame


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
    one = parser.add_argument_group("one ride")
    one.add_argument("--pickup-zone", type=int, help="taxi zone of the pickup (1-265)")
    one.add_argument("--dropoff-zone", type=int, help="taxi zone of the dropoff (1-265)")
    one.add_argument("--pickup-datetime", help='pickup time, for example "2024-04-10 08:30"')
    one.add_argument("--rate-code", type=int, default=1,
                     help="1 standard, 2 JFK, 3 Newark, 4 Nassau/Westchester, 5 negotiated, "
                          "6 group ride (default 1)")
    one.add_argument("--vendor", type=int, default=2, help="taxi vendor 1, 2, 6 or 7 (default 2)")
    one.add_argument("--trip-distance", type=float,
                     help="real distance in miles, only for models trained with "
                          "--use-actual-distance")
    many = parser.add_argument_group("many rides")
    many.add_argument("--input", type=Path, help="parquet or CSV file of rides")
    many.add_argument("--output", type=Path, help="parquet or CSV file for the predictions")
    args = parser.parse_args(argv)
    single = [args.pickup_zone, args.dropoff_zone, args.pickup_datetime]
    if args.input is None and None in single:
        parser.error("give --input, or --pickup-zone, --dropoff-zone and --pickup-datetime")
    return args


def read_rides(path):
    """Read a file of rides.

    Parameters
    ----------
    path : pathlib.Path
        ``.parquet`` or ``.csv`` file.

    Returns
    -------
    pandas.DataFrame
        The rides.
    """
    if path.suffix == ".csv":
        return pd.read_csv(path)
    return pd.read_parquet(path)


def write_rides(rides, path):
    """Write the rides and their predictions.

    Parameters
    ----------
    rides : pandas.DataFrame
        Rides with the ``predicted_price`` column.
    path : pathlib.Path
        ``.parquet`` or ``.csv`` file.
    """
    if path.suffix == ".csv":
        rides.to_csv(path, index=False)
    else:
        rides.to_parquet(path, index=False)


def predict(pipeline, run_config, rides):
    """Validate the rides and predict their price.

    Parameters
    ----------
    pipeline : sklearn.pipeline.Pipeline
        Fitted model.
    run_config : dict
        Configuration the model was trained with.
    rides : pandas.DataFrame
        Rides with the request columns.

    Returns
    -------
    pandas.DataFrame
        Validated rides with a ``predicted_price`` column.

    Raises
    ------
    DataValidationError
        If a ride is invalid, or the model needs the real distance and it is missing.
    """
    clean = validate_request_frame(rides)
    if run_config.get("use_actual_distance"):
        if "trip_distance" not in rides.columns or rides["trip_distance"].isna().any():
            raise DataValidationError(
                "this model was trained with --use-actual-distance: give the trip distance")
        clean["trip_distance"] = rides["trip_distance"].astype(float)
    clean["predicted_price"] = pipeline.predict(clean).round(2)
    return clean


def warn_unknown_dropoff(rides):
    """Warn on stderr about the rides whose dropoff zone does not say where they go.

    Parameters
    ----------
    rides : pandas.DataFrame
        Validated rides.
    """
    count = int(rides["dropoff_location_id"].isin(config.UNKNOWN_ZONES).sum())
    if count:
        print(f"warning: {count} of {len(rides)} ride(s) go to zone 264 (unknown) or 265 "
              "(outside New York City): the real distance cannot be estimated, so the "
              "predicted price is not reliable", file=sys.stderr)


def main(argv=None):
    """Load the model, predict and print or write the result.

    Parameters
    ----------
    argv : list of str, optional
        Arguments (default: the real command line).
    """
    args = parse_args(argv)
    pipeline, run_config = evaluation.load_model(args.model)
    if args.input is not None:
        rides = read_rides(args.input)
    else:
        rides = pd.DataFrame([{
            "pickup_location_id": args.pickup_zone,
            "dropoff_location_id": args.dropoff_zone,
            "pickup_datetime": args.pickup_datetime,
            "rate_code_id": args.rate_code,
            "vendor_id": args.vendor,
            "trip_distance": args.trip_distance,
        }])
    try:
        result = predict(pipeline, run_config, rides)
    except DataValidationError as error:
        sys.exit(f"invalid ride: {error}")
    warn_unknown_dropoff(result)
    if args.output is not None:
        write_rides(result, args.output)
        print(f"{len(result):,} predictions -> {args.output}")
    elif len(result) == 1:
        print(f"predicted price (before tip): ${result['predicted_price'].iloc[0]:.2f}")
    else:
        print(result.to_string(index=False))


if __name__ == "__main__":
    main()
