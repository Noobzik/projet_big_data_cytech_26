"""Run the experiments of the report and write their results to results/experiments.md.

Each experiment writes one section in ``results/experiments/<name>.md``; the sections are then
gathered in ``results/experiments.md``. An experiment already done is skipped, so the script
can be stopped and started again. Trainings go through ``scripts/train.py`` and write their
usual files in ``results/`` and ``models/``.

Examples
--------
    uv run python scripts/experiments.py                    # everything (about 4 hours)
    uv run python scripts/experiments.py --only rates spread
    uv run python scripts/experiments.py --list
"""

import argparse
import ctypes
import json
import subprocess
import sys
import time
import traceback
import urllib.request
from datetime import datetime

import numpy as np
import pandas as pd
import pyarrow.dataset as ds
import pyarrow.parquet as pq

from taxi_fare import config, data, evaluation
from taxi_fare.zones import (JFK_ZONE, NEWARK_ZONE, OUTSIDE_ZONE, load_outlines,
                             suggest_rate_code, zone_table)

OUT_DIR = config.RESULTS_DIR / "experiments"
SUMMARY = config.RESULTS_DIR / "experiments.md"
LOG_DIR = config.REPO_DIR / "data" / "tmp" / "exo5_experiments"
TLC_URL = "https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_{}.parquet"
MONTHS_2024 = list(config.DEFAULT_MONTHS)
FINAL_MODEL = config.MODELS_DIR / "lightgbm_final.joblib"

# Settings of lightgbm_final, chosen by scripts/tune_lightgbm.py.
LIGHTGBM = ["--model", "lightgbm", "--param", "n_estimators=1100", "--param", "num_leaves=255",
            "--param", "min_child_samples=2000", "--param", "colsample_bytree=0.8",
            "--param", "cat_smooth=50", "--param", "cat_l2=50",
            "--param", "min_data_per_group=100"]
JAN_TO_OCT = ["--train-months", *MONTHS_2024[:10], "--test-months", *MONTHS_2024[10:]]
TRAININGS = {
    "lightgbm_no_month": ["--no-month"],
    "lightgbm_time_split": ["--no-month", *JAN_TO_OCT],
    "lightgbm_no_route_estimates": ["--no-route-estimates"],
    "lightgbm_actual_distance": ["--use-actual-distance", "--evaluate-test"],
    "lightgbm_usual_rate_code": ["--usual-rate-code", "--evaluate-test"],
    "lightgbm_with_tip": ["--with-tip"],
    "lightgbm_min_pair_1": ["--min-pair-count", "1"],
    "lightgbm_map_fallback": ["--route-fallback", "map"],
    "lightgbm_sample_05": ["--sample-frac", "0.05"],
    "lightgbm_sample_10": ["--sample-frac", "0.1"],
}
TWO_MILES = (1.9, 2.1)


# ---------------------------------------------------------------- helpers

def md_table(frame, digits=2):
    """Write a table in Markdown.

    Parameters
    ----------
    frame : pandas.DataFrame
        Table; its index becomes the first column.
    digits : int, optional
        Decimals of the floats.

    Returns
    -------
    str
        Markdown table.
    """
    frame = frame.reset_index()
    cells = [[f"{v:,.{digits}f}" if isinstance(v, float) else
              f"{v:,}" if isinstance(v, (int, np.integer)) else str(v) for v in row]
             for row in frame.itertuples(index=False)]
    lines = ["| " + " | ".join(map(str, frame.columns)) + " |",
             "|" + "---|" * len(frame.columns)]
    return "\n".join(lines + ["| " + " | ".join(row) + " |" for row in cells])


def read_lake(bucket, year, month, columns):
    """Read some columns of one month from a bucket of the data lake.

    Parameters
    ----------
    bucket : str
        ``nyc-clean`` or ``nyc-raw``.
    year, month : int
        Month to read.
    columns : list of str
        Columns.

    Returns
    -------
    pandas.DataFrame
        The rides of the month.
    """
    dataset = ds.dataset(f"{bucket}/yellow", filesystem=data.s3_filesystem(), format="parquet",
                         partitioning="hive")
    month_filter = (ds.field("year") == year) & (ds.field("month") == month)
    return dataset.to_table(columns=columns, filter=month_filter).to_pandas()


def rmse(error):
    """Root mean squared error of an array of errors."""
    return float(np.sqrt(np.mean(np.square(error)))) if len(error) else float("nan")


def final_model():
    """Load the final model.

    Returns
    -------
    sklearn.pipeline.Pipeline
        ``lightgbm_final``.
    """
    return evaluation.load_model(FINAL_MODEL)[0]


def splits():
    """Prepare the parts of the random split, as for the trainings.

    Returns
    -------
    dict of str to pandas.DataFrame
        ``train``, ``validation`` and ``test`` rides.
    """
    return data.prepare_splits(MONTHS_2024, data.FilterConfig(), config.DEFAULT_SAMPLE_FRAC)


def results(name):
    """Read a results file of ``results/``.

    Parameters
    ----------
    name : str
        Run name.

    Returns
    -------
    dict
        Content of the file, or an empty dict.
    """
    path = config.RESULTS_DIR / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def zone_ids(borough):
    """Zones of a borough.

    Parameters
    ----------
    borough : str
        Borough name, as in the TLC map.

    Returns
    -------
    set of int
        Zone ids.
    """
    zones = zone_table(load_outlines())
    return set(zones.index[zones["borough"] == borough])


# ---------------------------------------------------------------- 1. rates

def rates():
    """Point 1: the rates, surcharges and main toll of each month of 2024."""
    columns = ["rate_code_id", "payment_type_id", "trip_distance", "fare_amount", "mta_tax",
               "improvement_surcharge", "congestion_surcharge", "airport_fee", "tolls_amount",
               "total_amount"]
    rows = []
    for text in MONTHS_2024:
        year, month = data.parse_month(text)
        rides = read_lake("nyc-clean", year, month, columns)
        rides = rides[rides["payment_type_id"].isin([1, 2]) & (rides["total_amount"] > 0)]
        jfk = rides.loc[rides["rate_code_id"] == 2, "fare_amount"]
        tolls = rides.loc[rides["tolls_amount"] > 0, "tolls_amount"]
        two = rides[(rides["rate_code_id"] == 1)
                    & rides["trip_distance"].between(*TWO_MILES)]["fare_amount"]

        def usual(column):
            values = rides.loc[rides[column] > 0, column]
            return float(values.mode().iloc[0]) if len(values) else float("nan")

        rows.append({
            "month": text,
            "JFK flat fare": float(jfk.mode().iloc[0]),
            "share at that fare (%)": 100 * float((jfk == jfk.mode().iloc[0]).mean()),
            "MTA tax": usual("mta_tax"),
            "improvement surcharge": usual("improvement_surcharge"),
            "congestion surcharge": usual("congestion_surcharge"),
            "airport fee": usual("airport_fee"),
            "usual toll": float(tolls.mode().iloc[0]),
            "share of tolls at that value (%)": 100 * float(
                (tolls == tolls.mode().iloc[0]).mean()),
            "mean fare of a 2-mile ride": float(two.mean()),
        })
    table = pd.DataFrame(rows).set_index("month")
    return ("Card and cash rides of `nyc-clean`. The fixed parts of the price are the same "
            "every month; the mean fare of a 2-mile ride (standard rate) still changes, "
            "because the meter also counts the time spent in traffic.\n\n" + md_table(table))


# ---------------------------------------------------------------- 2. seasons

def season_month(rides, year, month):
    """Monthly figures of raw TLC rides (column names of the TLC files)."""
    pickup = rides["tpep_pickup_datetime"]
    minutes = (rides["tpep_dropoff_datetime"] - pickup).dt.total_seconds() / 60
    price = rides["total_amount"] - rides["tip_amount"]
    keep = ((pickup.dt.year == year) & (pickup.dt.month == month)
            & rides["payment_type"].isin([1, 2]) & (price > 0) & (price <= 500)
            & (rides["trip_distance"] > 0) & (minutes > 0) & (minutes < 180))
    two = keep & (rides["RatecodeID"] == 1) & rides["trip_distance"].between(*TWO_MILES)
    airport = (rides["PULocationID"].isin([1, 132, 138])
               | rides["DOLocationID"].isin([1, 132, 138]))
    return {"year": year, "month": month,
            "mean fare, 2 miles": float(rides.loc[two, "fare_amount"].mean()),
            "median minutes, 2 miles": float(minutes[two].median()),
            "mean price": float(price[keep].mean()),
            "airport share (%)": 100 * float(airport[keep].mean())}


def seasons():
    """Point 2: does the monthly pattern of 2024 repeat in 2023?"""
    folder = config.REPO_DIR / "data" / "external" / "tlc_2023"
    folder.mkdir(parents=True, exist_ok=True)
    columns = ["tpep_pickup_datetime", "tpep_dropoff_datetime", "trip_distance", "RatecodeID",
               "payment_type", "fare_amount", "total_amount", "tip_amount", "PULocationID",
               "DOLocationID"]
    rows = []
    for month in range(1, 13):
        path = folder / f"yellow_tripdata_2023-{month:02d}.parquet"
        if not path.exists():
            urllib.request.urlretrieve(TLC_URL.format(f"2023-{month:02d}"), path)
        rows.append(season_month(pq.read_table(path, columns=columns).to_pandas(), 2023, month))
        raw = pq.read_table(f"nyc-raw/yellow/year=2024/month={month:02d}", columns=columns,
                            filesystem=data.s3_filesystem(), partitioning=None).to_pandas()
        rows.append(season_month(raw, 2024, month))
    table = pd.DataFrame(rows).pivot(index="month", columns="year")
    table.columns = [f"{name} {year}" for name, year in table.columns]
    lines = [f"- {name}: correlation {table[f'{name} 2023'].corr(table[f'{name} 2024']):.3f}"
             for name in ("mean fare, 2 miles", "median minutes, 2 miles", "mean price",
                          "airport share (%)")]
    return ("Raw TLC files: 2023 downloaded from the TLC website (same meter rates as 2024), "
            "2024 from `nyc-raw`. Card and cash rides, price ≤ $500, duration under 3 hours. "
            "Correlation of the 12 monthly values between the two years:\n\n"
            + "\n".join(lines) + "\n\n" + md_table(table))


# ---------------------------------------------------------------- 3. passengers

def passengers():
    """Point 3: does the number of passengers change the price?"""
    columns = ["passenger_count", "rate_code_id", "payment_type_id", "trip_distance",
               "total_amount", "tip_amount", "pickup_location_id", "dropoff_location_id"]
    frames = [read_lake("nyc-clean", *data.parse_month(m), columns) for m in MONTHS_2024]
    rides = pd.concat(frames, ignore_index=True)
    rides = rides[rides["payment_type_id"].isin([1, 2]) & (rides["rate_code_id"] == 1)]
    rides["price"] = rides["total_amount"] - rides["tip_amount"]
    rides = rides[(rides["price"] > 0) & rides["passenger_count"].between(1, 6)]
    two = rides[rides["trip_distance"].between(*TWO_MILES)]
    by_count = two.groupby("passenger_count")["price"].agg(
        rides="size", mean="mean", median="median")
    route = rides[(rides["pickup_location_id"] == 237) & (rides["dropoff_location_id"] == 236)]
    by_route = route.groupby("passenger_count")["price"].agg(rides="size", mean="mean")
    return ("Standard rate, card and cash rides of 2024. Yellow taxis do not charge per "
            "passenger.\n\n**2-mile rides:**\n\n" + md_table(by_count)
            + "\n\n**Upper East Side South (237) to Upper East Side North (236):**\n\n"
            + md_table(by_route))


# ---------------------------------------------------------------- 4-5. distance spread

def spread():
    """Points 4 and 5: concentration of the routes, spread of the real distance on a route."""
    train = splits()["train"]
    inside = ~(train["pickup_location_id"].isin(config.UNKNOWN_ZONES)
               | train["dropoff_location_id"].isin(config.UNKNOWN_ZONES))
    train = train[inside]
    pair = ["pickup_location_id", "dropoff_location_id"]
    counts = train.groupby(pair).size().sort_values(ascending=False)
    total_pairs = 263 * 263
    share = counts.cumsum() / counts.sum()
    concentration = pd.DataFrame([
        {"share of rides": f"{int(q * 100)}%", "pairs needed": int((share < q).sum() + 1),
         "share of the possible pairs (%)": 100 * ((share < q).sum() + 1) / total_pairs}
        for q in (0.5, 0.8, 0.9, 0.95)]).set_index("share of rides")
    known_pairs = counts[counts >= config.DEFAULT_MIN_PAIR_COUNT]
    known = train.set_index(pair).index.isin(known_pairs.index)
    rides = train[known].copy()
    grouped = rides.groupby(pair)
    median = grouped["trip_distance"].transform("median")
    gap = (rides["trip_distance"] - median).abs()
    centered = rides["trip_distance"] - grouped["trip_distance"].transform("mean")
    price_gap = rides["price"] - grouped["price"].transform("mean")
    per_mile = float(np.polyfit(centered, price_gap, 1)[0])
    explained = float(np.corrcoef(centered, price_gap)[0, 1] ** 2)
    bands = pd.cut(median, [0, 1, 2, 5, 10, 50])
    by_length = pd.DataFrame({"rides": gap.groupby(bands, observed=True).size(),
                              "typical gap (mi)": gap.groupby(bands, observed=True).median(),
                              "typical gap (% of the route)": (gap / median).groupby(
                                  bands, observed=True).median() * 100})
    by_length.index = by_length.index.astype(str)
    lines = [
        f"- {len(known_pairs):,} pairs have at least {config.DEFAULT_MIN_PAIR_COUNT} training "
        f"rides ({100 * len(known_pairs) / total_pairs:.1f}% of the possible pairs); they carry "
        f"{100 * known.mean():.1f}% of the rides inside the city.",
        f"- On those pairs, the real distance differs from the median of its pair by "
        f"{gap.median():.2f} mi typically, {gap.mean():.2f} mi on average, and more than "
        f"{gap.quantile(0.9):.2f} mi for 1 ride in 10 (standard deviation "
        f"{np.sqrt((centered ** 2).mean()):.2f} mi).",
        f"- On the same pair, one more mile costs ${per_mile:.2f}: the typical gap is worth "
        f"${gap.median() * per_mile:.2f}. The distance gap explains {100 * explained:.0f}% of "
        f"the price differences between rides of the same pair; the rest comes from time "
        f"(traffic), tolls and surcharges.",
    ]
    return ("Training rides of 2024 (20% sample), rides leaving the city excluded.\n\n"
            + md_table(concentration) + "\n\n" + "\n".join(lines) + "\n\n" + md_table(by_length))


# ---------------------------------------------------------------- 6. rate code rule

def rate_rule():
    """Point 6: how often is the rate code found from the zones the real one?"""
    manhattan = zone_ids("Manhattan")
    zones = zone_table(load_outlines())
    rows = []
    for text in MONTHS_2024:
        rides = data.load_month(*data.parse_month(text))
        rides = rides[rides["payment_type_id"].isin([1, 2])]
        pickup, dropoff = rides["pickup_location_id"], rides["dropoff_location_id"]
        groups = {
            "JFK to Manhattan": (pickup == JFK_ZONE) & dropoff.isin(manhattan),
            "Manhattan to JFK": (dropoff == JFK_ZONE) & pickup.isin(manhattan),
            "to Newark airport": dropoff == NEWARK_ZONE,
            "leaving the city (zone 265)": dropoff == OUTSIDE_ZONE,
            "other rides": ~((pickup == JFK_ZONE) | (dropoff == JFK_ZONE)
                             | dropoff.isin([NEWARK_ZONE, 264, OUTSIDE_ZONE])),
        }
        for name, mask in groups.items():
            sample = rides[mask]
            pairs = sample[["pickup_location_id", "dropoff_location_id"]].drop_duplicates()
            rule = {(p, d): suggest_rate_code(p, d, zones)
                    for p, d in pairs.itertuples(index=False)
                    if p in zones.index and d in zones.index}
            suggested = [rule.get(key) for key in zip(sample["pickup_location_id"],
                                                      sample["dropoff_location_id"])]
            rows.append({"group": name, "rides": len(sample),
                         "same": int((sample["rate_code_id"].to_numpy()
                                      == np.array(suggested, dtype=float)).sum())})
    table = pd.DataFrame(rows).groupby("group")[["rides", "same"]].sum()
    table["rate found from the zones is the real one (%)"] = 100 * table["same"] / table["rides"]
    return ("Card and cash rides of 2024 (`zones.suggest_rate_code`, used by the web page).\n\n"
            + md_table(table.drop(columns="same")))


def jfk_fare_elsewhere():
    """Point 19: rides billed at the JFK flat fare that do not touch JFK."""
    rows = []
    for text in MONTHS_2024:
        rides = data.load_month(*data.parse_month(text))
        rides = rides[rides["payment_type_id"].isin([1, 2]) & (rides["rate_code_id"] == 2)]
        elsewhere = ~((rides["pickup_location_id"] == JFK_ZONE)
                      | (rides["dropoff_location_id"] == JFK_ZONE))
        rows.append(rides.assign(elsewhere=elsewhere)[["elsewhere", "trip_distance",
                                                       "total_amount", "tip_amount"]])
    rides = pd.concat(rows, ignore_index=True)
    rides["price"] = rides["total_amount"] - rides["tip_amount"]
    table = rides.groupby("elsewhere").agg(rides=("price", "size"),
                                           median_miles=("trip_distance", "median"),
                                           median_price=("price", "median"))
    table.index = table.index.map({True: "neither pickup nor dropoff at JFK",
                                   False: "pickup or dropoff at JFK"})
    short = rides[rides["elsewhere"] & (rides["trip_distance"] < 1)]
    return ("Card and cash rides of 2024 with rate code 2 (JFK flat fare).\n\n"
            + md_table(table)
            + f"\n\n- {len(short):,} of the rides away from JFK are shorter than 1 mile, "
              f"for a median price of ${short['price'].median():.2f}: most likely a wrong rate "
              "entered by the driver.")


# ---------------------------------------------------------------- 15-18. final model

def importance():
    """Point 15: what does the final model rely on?"""
    pipeline = final_model()
    names = pipeline.named_steps["preprocess"].get_feature_names_out()
    gain = pd.Series(pipeline.named_steps["model"].booster_.feature_importance("gain"),
                     index=[n.split("__", 1)[1] for n in names])
    table = (100 * gain / gain.sum()).sort_values(ascending=False).to_frame("share of gain (%)")
    table.index.name = "variable"
    return ("Share of the total gain of each variable in `lightgbm_final` (LightGBM's "
            "importance: how much the splits on it reduce the error).\n\n" + md_table(table))


def surcharges():
    """Point 16: does the final model learn the time surcharges?"""
    pipeline = final_model()
    rows = []
    for hour in range(24):
        rides = pd.DataFrame({
            "pickup_location_id": [237, 237], "dropoff_location_id": [236, 236],
            "pickup_datetime": pd.to_datetime([f"2024-10-16 {hour:02d}:30",
                                               f"2024-10-20 {hour:02d}:30"]),
            "rate_code_id": [1, 1], "vendor_id": [2, 2]})
        weekday, sunday = pipeline.predict(rides)
        rows.append({"hour": hour, "Wednesday": float(weekday), "Sunday": float(sunday),
                     "Wednesday - Sunday": float(weekday - sunday)})
    table = pd.DataFrame(rows).set_index("hour")
    return ("Predicted price of the same ride (Upper East Side South to North, standard rate) "
            "at each hour of Wednesday 16 and Sunday 20 October 2024. Fixed surcharges: $1 "
            "from 8 PM to 6 AM, $2.50 on weekdays from 4 PM to 8 PM; the predicted price also "
            "follows the traffic.\n\n" + md_table(table))


def precision():
    """Point 18: how often is the final model close to the real price?"""
    test = splits()["test"]
    error = (final_model().predict(test) - test[config.TARGET]).abs()
    known = ~test["dropoff_location_id"].isin(config.UNKNOWN_ZONES)
    limits = (1, 2, 5, 10)
    table = pd.DataFrame(
        {"all rides (%)": [100 * float((error <= limit).mean()) for limit in limits],
         "known dropoff (%)": [100 * float((error[known] <= limit).mean()) for limit in limits]},
        index=pd.Index([f"within ${limit}" for limit in limits], name="error"))
    return (f"Test part ({len(test):,} rides), `lightgbm_final`.\n\n" + md_table(table, 1))


def anomalies():
    """Point 17: can the model point to rides paid far above the usual price?"""
    validation = splits()["validation"]
    validation = validation[~validation["dropoff_location_id"].isin(config.UNKNOWN_ZONES)
                            & (validation["rate_code_id"] != 5)].copy()
    validation["predicted"] = final_model().predict(validation)
    validation["above"] = validation[config.TARGET] - validation["predicted"]
    shares = pd.DataFrame({"share of the rides (%)": [
        100 * float((validation["above"] > 10).mean()),
        100 * float((validation["above"] > 20).mean()),
        100 * float(((validation["above"] > 10)
                     & (validation[config.TARGET] > 2 * validation["predicted"])).mean())]},
        index=pd.Index(["paid more than $10 above", "paid more than $20 above",
                        "paid more than $10 above and twice the prediction"], name="ride"))
    zones = zone_table(load_outlines())["label"]
    top = validation.nlargest(10, "above")
    top = pd.DataFrame({
        "from": top["pickup_location_id"].map(zones), "to": top["dropoff_location_id"].map(zones),
        "rate": top["rate_code_id"], "miles": top["trip_distance"],
        "minutes": top[config.DURATION].round(), "paid": top[config.TARGET],
        "predicted": top["predicted"]}).reset_index(drop=True)
    top.index.name = "#"
    return (f"Validation part, rides with a known dropoff and no negotiated fare "
            f"({len(validation):,} rides).\n\n" + md_table(shares)
            + "\n\n**The 10 rides paid the most above the prediction:**\n\n" + md_table(top))


# ---------------------------------------------------------------- trainings

def training(name):
    """Build the experiment of one training of ``TRAININGS``.

    Parameters
    ----------
    name : str
        Run name.

    Returns
    -------
    callable
        The experiment.
    """
    def run():
        done = (config.RESULTS_DIR / f"{name}.json").exists()
        if done and "--evaluate-test" in TRAININGS[name]:
            done = "test" in results(name)["metrics"]  # trained before the test was asked
        if not done:
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            command = [sys.executable, str(config.PROJECT_DIR / "scripts" / "train.py"),
                       *LIGHTGBM, *TRAININGS[name], "--run-name", name]
            with open(LOG_DIR / f"{name}.log", "w", encoding="utf-8") as log:
                subprocess.run(command, check=True, stdout=log, stderr=subprocess.STDOUT,
                               cwd=config.PROJECT_DIR)
        content = results(name)
        lines = [f"`{' '.join(TRAININGS[name])}`, {content['config']['fit_seconds']} s of fitting."]
        for part, metrics in content["metrics"].items():
            overall = metrics["overall"]
            lines.append(f"- {part}: RMSE {overall['rmse']:.3f}, MAE {overall['mae']:.3f}, "
                         f"R² {overall['r2']:.4f} ({overall['n']:,} rides)")
        return "\n".join(lines)
    run.__doc__ = f"Training {name}: {' '.join(TRAININGS[name])}."
    return run


def january_2025():
    """Test on January 2025: the model trained on 2024 against the new congestion fee."""
    for model in ("lightgbm_final", "baseline_route_linear"):
        if not (config.RESULTS_DIR / f"{model}_2025-01.json").exists():
            command = [sys.executable, str(config.PROJECT_DIR / "scripts" / "evaluate.py"),
                       "--model", str(config.MODELS_DIR / f"{model}.joblib"),
                       "--months", "2025-01", "--run-name", f"{model}_2025-01"]
            subprocess.run(command, check=True, cwd=config.PROJECT_DIR)
    columns = config.SOURCE_COLUMNS + ["cbd_congestion_fee"]
    rides = data.apply_filters(data.add_target(read_lake("nyc-clean", 2025, 1, columns)),
                               data.FilterConfig())
    rides = rides.sample(frac=config.DEFAULT_SAMPLE_FRAC, random_state=config.DEFAULT_SEED)
    rides["error"] = final_model().predict(rides) - rides[config.TARGET]
    fee = rides["cbd_congestion_fee"].fillna(0) > 0
    groups = pd.DataFrame([
        {"rides": name, "count": int(mask.sum()), "share (%)": 100 * float(mask.mean()),
         "mean fee": float(rides.loc[mask, "cbd_congestion_fee"].fillna(0).mean()),
         "mean error (predicted - paid)": float(rides.loc[mask, "error"].mean()),
         "RMSE": rmse(rides.loc[mask, "error"])}
        for name, mask in (("with the congestion fee", fee), ("without", ~fee),
                           ("all", fee | ~fee))]).set_index("rides")
    final_2024 = results("lightgbm_final")["metrics"]["test"]["segments"]["month"]["2024-01"]
    lines = []
    for model in ("lightgbm_final", "baseline_route_linear"):
        overall = results(f"{model}_2025-01")["metrics"]["test"]["overall"]
        lines.append(f"- `{model}`: RMSE {overall['rmse']:.3f}, MAE {overall['mae']:.3f}")
    return ("Models trained on 2024, tested on January 2025 (20% of the month), never seen. "
            f"For comparison, `lightgbm_final` has an RMSE of {final_2024['rmse']:.3f} on the "
            "test rides of January 2024.\n\n" + "\n".join(lines) + "\n\n"
            "Since 5 January 2025, rides entering the Manhattan congestion zone pay a fee "
            "(`cbd_congestion_fee`), unknown to the 2024 model:\n\n" + md_table(groups))


def compare():
    """Compare the LightGBM trainings on the same validation rides, by kind of route."""
    validation = splits()["validation"]
    final = final_model()
    known_pairs = final.named_steps["route"].pair_distance_.index
    pair = pd.MultiIndex.from_frame(validation[["pickup_location_id", "dropoff_location_id"]])
    inside = ~(validation["pickup_location_id"].isin(config.UNKNOWN_ZONES)
               | validation["dropoff_location_id"].isin(config.UNKNOWN_ZONES)).to_numpy()
    common = inside & pair.isin(known_pairs)
    rare = inside & ~pair.isin(known_pairs)
    leaving = validation["dropoff_location_id"].isin(config.UNKNOWN_ZONES).to_numpy()
    y = validation[config.TARGET].to_numpy()
    rows = []
    for name in ["lightgbm_final", *[n for n in TRAININGS if n != "lightgbm_time_split"]]:
        path = config.MODELS_DIR / f"{name}.joblib"
        if not path.exists():
            continue
        error = evaluation.load_model(path)[0].predict(validation) - y
        rows.append({"model": name, "RMSE": rmse(error), "MAE": float(np.abs(error).mean()),
                     f"common routes ({100 * common.mean():.1f}%)": rmse(error[common]),
                     f"rare routes ({100 * rare.mean():.1f}%)": rmse(error[rare]),
                     f"leaving the city ({100 * leaving.mean():.1f}%)": rmse(error[leaving])})
    table = pd.DataFrame(rows).set_index("model")
    text = (f"Validation part ({len(validation):,} rides), RMSE by kind of route. Common routes "
            f"have at least {config.DEFAULT_MIN_PAIR_COUNT} training rides; rare routes have "
            "fewer (inside the city).\n\n" + md_table(table, 3))
    split = results("lightgbm_time_split")
    no_month = results("lightgbm_no_month")
    if split and no_month:
        months = no_month["metrics"]["validation"]["segments"]["month"]
        late = split["metrics"]["test"]["segments"]["month"]
        late_months = ["2024-11", "2024-12"]
        check = pd.DataFrame({
            "trained on random rides of all 2024": [months[m]["rmse"] for m in late_months],
            "trained on January to October only": [late[m]["rmse"] for m in late_months]},
            index=pd.Index(late_months, name="month"))
        text += ("\n\n**Months never seen** (both without the month as a variable; RMSE on "
                 "rides of November and December):\n\n" + md_table(check, 3))
    return text


# ---------------------------------------------------------------- runner

EXPERIMENTS = {
    "rates": rates,
    "passengers": passengers,
    "spread": spread,
    "rate_rule": rate_rule,
    "jfk_fare_elsewhere": jfk_fare_elsewhere,
    "importance": importance,
    "surcharges": surcharges,
    "precision": precision,
    "anomalies": anomalies,
    "seasons": seasons,
    **{name: training(name) for name in TRAININGS},
    "january_2025": january_2025,
    "compare": compare,
}


def keep_awake():
    """Ask Windows not to sleep while the experiments run (no effect elsewhere)."""
    try:
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
    except AttributeError:
        pass


def write_summary():
    """Gather the sections in ``results/experiments.md``."""
    parts = ["# Experiments of exercise 5\n",
             "Written by `scripts/experiments.py`. One section per experiment.\n"]
    for name, function in EXPERIMENTS.items():
        path = OUT_DIR / f"{name}.md"
        if path.exists():
            title = function.__doc__.strip().splitlines()[0]
            parts.append(f"## {name}: {title}\n\n{path.read_text(encoding='utf-8')}\n")
    SUMMARY.write_text("\n".join(parts), encoding="utf-8")


def main(argv=None):
    """Run the experiments asked for.

    Parameters
    ----------
    argv : list of str, optional
        Arguments (default: the real command line).
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", nargs="+", choices=list(EXPERIMENTS), metavar="NAME")
    parser.add_argument("--redo", action="store_true", help="run again the experiments done")
    parser.add_argument("--list", action="store_true", help="list the experiments")
    args = parser.parse_args(argv)
    if args.list:
        for name, function in EXPERIMENTS.items():
            print(f"{name:<28} {function.__doc__.strip().splitlines()[0]}")
        return
    keep_awake()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    failed = []
    for name in args.only or EXPERIMENTS:
        path = OUT_DIR / f"{name}.md"
        if path.exists() and not args.redo:
            print(f"{datetime.now():%H:%M:%S} {name}: already done", flush=True)
            continue
        start = time.perf_counter()
        print(f"{datetime.now():%H:%M:%S} {name}: started", flush=True)
        try:
            path.write_text(EXPERIMENTS[name](), encoding="utf-8")
            print(f"{datetime.now():%H:%M:%S} {name}: done in "
                  f"{time.perf_counter() - start:.0f} s", flush=True)
        except Exception:  # one failure must not stop the other experiments
            failed.append(name)
            print(f"{datetime.now():%H:%M:%S} {name}: FAILED\n{traceback.format_exc()}",
                  flush=True)
        write_summary()
    print("FAILED: " + ", ".join(failed) if failed else "ALL DONE", flush=True)


if __name__ == "__main__":
    main()
