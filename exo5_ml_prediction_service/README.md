# Exercise 5: predicting the price of a ride

Predicts the **price of a yellow taxi ride when getting in the cab**, from the clean parquet of exercise 2 (branch 1, `nyc-clean` bucket).

## Choices (made by the group)

- **Use case:** a customer gets in the cab and wants to know how much the ride will cost. The model only receives what is known at that moment: pickup zone, dropoff zone, date and time, rate code (2 = JFK flat fare, ...) and vendor.
- **Target:** `price = total_amount - tip_amount`, the price asked before the tip. The tip is up to the customer and is not recorded for cash payments (always 0): keeping it would add noise unrelated to the ride.
- **Distance and duration are estimated, not measured.** The real distance is only known on arrival. `RouteStats` learns, on the training rides only, the median distance and duration of each (pickup zone, dropoff zone) pair, and the duration per hour band (traffic). A pair seen fewer than `--min-pair-count` times falls back to the pickup zone, then to the whole city.
- **The month is a feature.** Rates did not change during 2024, but traffic depends on the season: a 2-mile ride takes 12.8 min in January and 14.6 min in December (medians), so it costs more. The pattern repeats: the average 2-mile fare, month by month, has a correlation of 0.97 between 2023 and 2024. The customer knows the month when getting in. `--no-month` removes this feature.
- **The number of passengers is not a feature.** Yellow taxis do not charge per passenger, and the data agrees: a 2-mile ride costs $19.54 on average with 1 passenger and $19.86 with 4. In a first version of the model, it accounted for 0.02% of the total gain (LightGBM's importance measure).
- **Never used as features:** the real distance and duration, the payment type and the parts of the price (`fare_amount`, `extra`, `tolls_amount`, `airport_fee`, ...). They are only known after the ride or would give the model the answer (data leakage).
- **Random split inside each month of 2024:** 70% training, 15% validation, 15% test, with a fixed seed. Every month is represented in the three parts. Settings are chosen on the validation part; the test part is kept for the final settings (`--evaluate-test`).
- **Check over time:** the chosen model is also trained from scratch on January to October and tested on November and December, to see how it does on months it has never seen. The month is left out of this run, since the model would never have seen the values 11 and 12.
- **20% sample of each month** (`--sample-frac`), about 5 million training rides. A ride stays in the same part whatever the sample size.
- **Filters** (same rules for training and test, based on the exercise 2 README): price > 0 (removes cancellations), distance and duration > 0, card and cash payments (`--payment-types 1 2`), price ≤ $500 (`--max-price`).

## The two models

Both are LightGBM models with the same settings (see "Commands of the LightGBM runs"), trained on the same rides.

- **Model A, `lightgbm_final`** (used by `predict.py` and the web page): the 11 variables below, all computed from what the customer knows when getting in the cab: the two zones, the date and time, the rate code and the vendor. The distance and duration are estimated from the zones.
- **Model B, `lightgbm_actual_distance`**: the same variables, with the real distance of the ride in place of the estimated one (`--use-actual-distance`). It plays the role of the pricing part of an application that knows the planned distance; trained on the distance actually driven (detours included, only known after the ride), its score is an optimistic bound.

Every other LightGBM run of the Experiments is model A with one change.

| # | Variable | Type | Computed from |
|---|---|---|---|
| 1 | `pickup_location_id` | category | pickup zone |
| 2 | `dropoff_location_id` | category | dropoff zone |
| 3 | `rate_code_id` | category | rate code recorded in the data (the web page suggests it from the zones, and it can be changed) |
| 4 | `vendor_id` | category | company of the taxi's meter |
| 5 | `hour_band` | category | pickup time: night (0-5h), morning peak (6-9h), day (10-15h), evening peak (16-19h), evening (20-23h) |
| 6 | `hour` | number | pickup time |
| 7 | `day_of_week` | number | pickup date (0 = Monday) |
| 8 | `is_weekend` | 0 or 1 | pickup date |
| 9 | `month` | number | pickup date |
| 10 | `est_distance` | number | median distance of the training rides between the two zones (model B: the real distance) |
| 11 | `est_duration` | number | median duration of the training rides between the two zones, in the same hour band |

The target is `price = total_amount - tip_amount`. Variables 10 and 11 are learned on the training rides only; for a pair of zones with fewer than 20 training rides, they fall back to the medians of the pickup zone, then of the whole city. The time variables let the model learn the fixed surcharges: $1 from 8 PM to 6 AM, $2.50 on weekdays from 4 PM to 8 PM.

## Setup

Requirements: [uv](https://docs.astral.sh/uv/) (`winget install astral-sh.uv` on Windows), and RustFS running (`docker compose up -d` at the root of the repo) with the 12 months of 2024 in `nyc-clean` (exercise 1 `ingest`, then exercise 2 `ingest`).

From `exo5_ml_prediction_service/`:

```
uv sync                       # creates .venv and installs the dependencies of uv.lock (Python 3.12 included)
```

## Usage

```
uv run python scripts/prepare_data.py --months 2024-01 2024-02 2024-03   # copies nyc-clean to data/processed/exo5/
uv run python scripts/train.py --model route_linear                       # trains, evaluates on validation, saves
uv run python scripts/tune_lightgbm.py --trials 14                        # hyperparameter search (about 30 min)
uv run python scripts/compare.py                                          # table of every run
uv run python scripts/predict.py --model models/lightgbm_final.joblib \
    --pickup-zone 132 --dropoff-zone 236 --pickup-datetime "2024-04-10 08:30" --rate-code 2
uv run streamlit run app.py                                               # web page with a map
uv run pytest                                                             # unit tests
uv run flake8 app.py src scripts tests                                      # PEP 8
```

Model files are not committed: train a model before using `predict.py` (see "Commands of the LightGBM runs").

`prepare_data.py` is optional: `train.py` reads RustFS itself when a month is not cached yet. The cache (`data/processed/exo5/`, ignored by git) avoids reading RustFS again for each run (about 60 MB per month).

Main options of `train.py` (see `--help`):

| Option | Role | Default |
|---|---|---|
| `--model` | registered model (`mean`, `route_linear`, `pair_mean`, `pair_rate_hour_mean`, `lightgbm`) | required |
| `--param key=value` | hyperparameter of the model, repeatable (`--param alpha=0.1 --param max_iter=500`) | none |
| `--months` | `YYYY-MM` months of the random split | the 12 months of 2024 |
| `--evaluate-test` | also evaluate on the test part: only with the final settings | no |
| `--train-months`, `--test-months` | split by time, instead of the random split | none |
| `--sample-frac` | share of the rides of each month used | 0.2 |
| `--payment-types`, `--max-price` | filters | `1 2`, 500 |
| `--min-pair-count` | rides needed to trust a zone pair | 20 |
| `--no-month` | do not use the month | no |
| `--encoding` | `onehot`, `ordinal` or `route` instead of the model's own | the model's own |
| `--use-actual-distance` | use the real distance (comparison for the report only) | no |
| `--usual-rate-code` | replace the recorded rate code (known at the end of the ride) by the one found from the zones, at training and at prediction | no |
| `--with-tip` | predict the total with the tip instead of the price before the tip, on the same rides (comparison only) | no |
| `--route-fallback` | `pickup_zone` or `map`: first fallback of the rare pairs of zones | `pickup_zone` |
| `--no-route-estimates` | do not use the estimated distance and duration (comparison only) | no |
| `--run-name` | name of the run | model + date |
| `--no-save-model` | only write the results | no |

Each run writes:
- `results/<run>.json` (**committed**): the full configuration (enough to redo the run), RMSE / MAE / R² on each part, and the same metrics per group (airport or not, known dropoff zone or not, distance band, rate code, month) to see where the model is wrong;
- `models/<run>.joblib` (ignored by git): the trained pipeline with its configuration. `predict.py` needs nothing else.

`predict.py` prices one ride (`--pickup-zone`, `--dropoff-zone`, `--pickup-datetime`, `--rate-code`, `--vendor`) or a file of rides (`--input rides.parquet --output predictions.parquet`, with the columns of `config.REQUEST_COLUMNS`). An invalid input (zone outside 1-265, unreadable date, unknown code) is refused with a clear message. For a dropoff in zone 264 (unknown) or 265 (outside New York City), it warns that the estimate is not reliable.

## Web page

`uv run streamlit run app.py` opens a page on `localhost:8501` that prices a ride with the same code as `predict.py`. Another model file can be given after `--`: `uv run streamlit run app.py -- --model models/quickstart.joblib`. It needs `models/lightgbm_final.joblib` (see "Results" for the training command), and internet for the street background only.

- **Zones:** click them on the map (first the pickup, then the dropoff) or type their name. "Outside New York City" is only in the lists.
- **Rate code:** found from the zones (JFK flat fare between JFK and Manhattan, Newark rate to Newark airport, Nassau or Westchester outside the city), and can be changed.
- **Red box:** when the price cannot be trusted, a large red box replaces it and says why: the ride leaves the city, fewer than 20 training rides link the two zones, the fare is negotiated, or the chosen rate is not the usual one for the route.

The outlines in `assets/taxi_zones.geojson` come from the official TLC map, converted by `scripts/build_zones.py`.

## Code layout

`src/taxi_fare/`:

| File | Role |
|---|---|
| `config.py` | paths, RustFS access, columns, TLC codes allowed (same as exercise 2), default values |
| `data.py` | reading `nyc-clean` (pyarrow, `year=`/`month=` folders), local cache, target, filters, split and sampling month by month |
| `validation.py` | input data checks: at training (`validate_training_frame`) and at inference (`validate_request_frame`) |
| `features.py` | calendar features, `RouteStats`, preprocessing (`onehot`, `ordinal`, `route`) and `build_pipeline` |
| `evaluation.py` | metrics, metrics per group, results and model files |
| `zones.py` | zones of the web page: outlines, names, rate code of a route |
| `models/` | model registry; `baseline.py` holds the baselines, `gradient_boosting.py` holds LightGBM |

`scripts/`: `prepare_data.py`, `train.py`, `tune_lightgbm.py`, `compare.py`, `predict.py`, `build_zones.py`. `app.py`: the web page. `tests/`: `pytest` tests on synthetic data (RustFS not needed): input checks at training and inference, target and filters, split (shares, no ride in two parts), `RouteStats` (fallbacks, no leakage), training and prediction of every registered model, scripts from end to end, web page.

A model is a pipeline: `TimeFeatures` → `RouteStats` → preprocessing → estimator. It is trained on complete rides, but its features only use columns known at pickup:

```mermaid
flowchart TB
    subgraph DATA["Data: data.py (shared by every model)"]
        direction TB
        SRC[("nyc-clean (RustFS)<br/>or cache data/processed/exo5")]
        LOADM["load_month()<br/>--months (the 12 months of 2024)"]
        TARGET["add_target()<br/>price = total_amount - tip_amount"]
        FILTER["apply_filters()<br/>0 < price ≤ --max-price<br/>distance and duration > 0<br/>--payment-types 1 2"]
        SPLIT["split_month()<br/>70% / 15% / 15% inside each month<br/>--sample-frac, --seed"]
        VALID["validate_training_frame()<br/>columns, types, TLC codes"]
        SRC --> LOADM --> TARGET --> FILTER --> SPLIT --> VALID
    end

    VALID --> TRAINSET["Training rides"]
    VALID --> VALSET["Validation rides<br/>(choice of the settings)"]
    VALID --> TESTSET["Test rides<br/>(--evaluate-test, final settings only)"]

    subgraph PIPE["scikit-learn pipeline: features.build_pipeline()"]
        direction TB
        RATE["UsualRateCode (--usual-rate-code only)<br/>rate code found from the zones"]
        TIME["TimeFeatures<br/>hour, day of the week, weekend,<br/>hour band, month"]
        ROUTE["RouteStats<br/>fit: median distance and duration<br/>per pair of zones (and hour band)<br/>transform: est_distance, est_duration<br/>fallback: pickup zone (or map), then city"]
        PRE["Preprocessing (--encoding)<br/>onehot: linear models<br/>ordinal: trees<br/>route: distance and duration only"]
        EST["Estimator (--model, --param key=value)<br/>registry models/: mean, route_linear,<br/>pair_mean, pair_rate_hour_mean, lightgbm"]
        RATE --> TIME --> ROUTE --> PRE --> EST
    end

    TRAINSET -- "fit (train.py)" --> RATE
    VALSET --> EVAL
    TESTSET --> EVAL

    subgraph OUT["Evaluation: evaluation.py"]
        direction TB
        EVAL["RMSE, MAE, R² on each part<br/>+ per group: airport, known dropoff,<br/>distance band, rate code, month"]
        RES[("results/run.json<br/>configuration + metrics<br/>(committed)")]
        MOD[("models/run.joblib<br/>trained pipeline + configuration")]
        CMP["compare.py, experiments.py<br/>tables of the runs"]
        EVAL --> RES --> CMP
    end

    EST -- "trained pipeline" --> EVAL
    EST -- "save_model()" --> MOD

    subgraph INF["Inference: predict.py and app.py"]
        direction TB
        REQ["Requested ride<br/>pickup and dropoff zones, date and time,<br/>rate code, vendor<br/>(or --input file)"]
        VREQ["validate_request_frame()<br/>zones 1-265, readable date, known codes"]
        APPLY["same trained pipeline"]
        PRICE["predicted price before the tip<br/>+ warning when it cannot be trusted"]
        REQ --> VREQ --> APPLY --> PRICE
    end

    MOD --> APPLY
```

What the model sees, and when:

| Column | Training | Prediction |
|---|---|---|
| zones, date and time, rate code, vendor | variables of the model | given by the user |
| `trip_distance`, duration | only used by `RouteStats.fit`, to learn the typical routes | unknown: replaced by `est_distance` and `est_duration` |
| `total_amount`, `tip_amount` | only used to compute the target `price` | unknown |
| `payment_type_id` | only used by the filter | unknown |

## Adding a model

1. Create `src/taxi_fare/models/<name>.py` with a class:
   ```python
   class MyModel:
       ENCODING = "ordinal"   # "onehot" (linear models), "ordinal" (trees) or "route"

       @staticmethod
       def build_estimator(params):
           """NumpyDoc docstring."""
           return SomeRegressor(**params)
   ```
2. Add it to `REGISTRY` in `src/taxi_fare/models/__init__.py`. The tests then train it automatically (`uv run pytest`).
3. Add its library if needed: `uv add xgboost`, for example (updates `pyproject.toml` and `uv.lock`, to be committed).
4. Try it quickly with `--sample-frac 0.05`, then with 0.2 (default) to compare it with the other models. Choose the settings on the **validation** part (`val_rmse` in `compare.py`), then run `--evaluate-test` once.
5. Work on a sub-branch, for example `exo5-ml-prediction-<name>`.

Docstrings follow the NumpyDoc format; to generate a skeleton: `uv run pyment -o numpydoc -w <file.py>`.

## Results

Random split on 2024, 20% of each month: 4,965,887 training rides, 1,064,121 validation rides and 1,064,118 test rides. "Known dropoff" leaves out the rides ending in zone 264 (unknown) or 265 (outside New York City).

| Run | Validation RMSE | Test RMSE | Test RMSE, known dropoff | Test MAE | Test R² |
|---|---|---|---|---|---|
| `baseline_mean`: always the mean price | 20.15 | 20.02 | 18.73 | 13.21 | 0.00 |
| `baseline_route_linear`: linear regression on the estimated distance and duration | 9.18 | 9.06 | 7.56 | 4.48 | 0.80 |
| same with the real distance (for comparison) | 6.86 | | | | |
| `baseline_pair_mean`: mean price of the training rides between the same two zones | 8.08 | 7.97 | 6.60 | 3.85 | 0.84 |
| `baseline_pair_rate_hour_mean`: same, per rate code, hour and weekend flag | 7.53 | 7.38 | 6.16 | 3.47 | 0.86 |
| `lightgbm_final`: **model A** | **6.11** | **5.99** | **4.50** | 2.95 | 0.91 |
| `lightgbm_actual_distance`: model B (real distance) | 3.88 | 3.81 | 3.11 | 1.86 | 0.96 |

What to remember:

- **Settings:** 14 combinations compared on the validation part (`results/tuning_lightgbm.csv`), RMSE from 6.11 to 6.23. The choice of model matters much more than its settings.
- **Sample size:** validation RMSE of 6.17 with 10% of the rides, 6.11 with 20% and 6.07 with 40% (previous version). Doubling the sample again only brings 0.04.
- **Where the model is wrong:** rides to zones 264 and 265 are 0.9% of the test rides but 44% of the squared error (RMSE of 42.6). Zone 265 covers everywhere outside the city, from a nearby suburb to a town 100 miles away: the model cannot know how far the ride goes. This also explains most of the error on airport rides (RMSE of 12.3, against 4.7 for the others), while JFK flat fares are predicted well (2.8).

### Is the average price of a route enough?

**Hypothesis.** The model only knows the two zones, the time and the rate code. One could then expect a simple average to do as well as machine learning: the price of a ride is mostly set by where it goes, so the mean price of the past rides between the same two zones (at the same hour, with the same rate) should be close to the best possible prediction.

**Experiment.** Two averages were added as models (`pair_mean` and `pair_rate_hour_mean` in `models/baseline.py`) and trained and tested exactly like LightGBM: same rides, same split, same test part. A group of rides needs 20 training rides to be trusted; otherwise the average falls back to a broader group (same zones, rate code and hour, then same zones and rate code, then same zones), and finally to the mean of all the rides.

**Results** (test RMSE):

| Model | All rides | Known dropoff |
|---|---|---|
| `baseline_route_linear` (meter-like model) | 9.06 | 7.56 |
| mean price of the pair of zones | 7.97 | 6.60 |
| same, per rate code, hour and weekend flag | 7.38 | 6.16 |
| LightGBM (model A) | **5.99** | **4.50** |

The hypothesis is only partly true:

- **The average of a route is a good predictor**, better than the meter-like model: it learns by itself the JFK flat fare, the airport fees and the usual tolls of each route.
- **But it stops improving quickly.** Each detail added (rate code, hour, weekend flag) splits the rides into smaller groups, with fewer rides and noisier averages; adding the month brings nothing more (7.54 on validation).
- **LightGBM makes 27% less error** when the dropoff zone is known (4.50 against 6.16). An average treats each pair of zones on its own; LightGBM learns that close zones and similar distances have similar prices, so a route with few rides benefits from the others.

### Experiments

`scripts/experiments.py` runs every check below and writes its tables to [`results/experiments.md`](results/experiments.md) (one section per experiment; `--list` shows them, `--only <name>` runs one again). Every LightGBM variant uses the settings of `lightgbm_final` and changes one thing. They are compared on the same validation rides. Common routes have at least 20 training rides; rare routes have fewer and stay inside the city.

| Run | What changes | Validation RMSE | Common routes (97.1%) | Rare routes (1.9%) | Leaving the city (0.9%) |
|---|---|---|---|---|---|
| `lightgbm_final` (model A) | | 6.11 | 4.29 | 9.64 | 44.2 |
| `lightgbm_no_month` | no month variable | 6.16 | 4.37 | 9.66 | 44.2 |
| `lightgbm_no_route_estimates` | no estimated distance and duration | 6.13 | 4.32 | 9.64 | 44.2 |
| `lightgbm_map_fallback` | rare routes: distance from the map | 6.08 | 4.29 | **8.53** | 44.2 |
| `lightgbm_sample_05` | 5% of the rides | 6.26 | 4.39 | 11.98 | 44.3 |
| `lightgbm_sample_10` | 10% of the rides | 6.17 | 4.32 | 10.53 | 44.4 |
| `lightgbm_usual_rate_code` | rate code found from the zones, at training and at prediction | 6.90 | 4.90 | 11.41 | 49.0 |
| `lightgbm_min_pair_1` | every zone pair trusted, even if seen once (`--min-pair-count 1`) | 6.22 | | | |
| `lightgbm_with_tip` | target with the tip (another target: compare its RMSE only) | 7.39 | | | |
| `lightgbm_actual_distance` (model B) | the real distance (not known when getting in) | **3.88** | 2.95 | 6.87 | 25.2 |

What they show:

- **The month helps a little** (6.16 without it, 6.11 with it). The monthly pattern is real and repeats: on the raw TLC files, the average fare of a 2-mile ride, month by month, has a correlation of 0.97 between 2023 and 2024, and its median duration 0.98.
- **Months never seen:** trained from scratch on January to October (without the month), tested on November and December: test RMSE of **6.31** (`baseline_route_linear_time_split`: 9.31). On the same months, the model trained on random rides of the whole year gets 6.02 in November and 6.38 in December, against 6.03 and 6.58 here: the model holds on new months; only December loses 0.2.
- **January 2025**, a month never seen, with the 2024 model: test RMSE of **5.65** (`baseline_route_linear`: 8.33), against 5.51 on January 2024. The congestion fee started on 5 January 2025 (on average $0.75 on the 65% of rides paying it). The model does not know it, so on these rides it predicts about $0.51 too low.
- **The estimated distance and duration bring little** (6.13 without them). With the two zones as categories, LightGBM already learns the typical price of each route; the estimates mostly help it share what it learns between routes of similar length.
- **How much error comes from not knowing the distance:** 37% (3.88 with the real distance). Within a common route, the real distance differs from the median of its route by 0.27 miles typically (about $0.79), which explains 23% of the price differences between rides of the same route. The rest of the gain comes from detours and from rides leaving the city (25.2 instead of 44.2), whose length the zones cannot tell. This is the price of predicting before the ride. On the test part (model B): **3.81**, 3.11 without the rides leaving the city.
- **What assuming the rate code is known is worth:** replacing it by the code found from the zones adds 13% of error (6.90; test 6.78). It is the code in force at the end of the ride: negotiated prices (code 5) and rides going to Nassau or Westchester (code 4) cannot be told from the zones, so the rare routes (11.41) and the rides leaving the city (49.0) lose the most. `lightgbm_final` keeps the recorded code, as if the customer told it when getting in.
- **The map fallback improves the rare routes** (8.53 against 9.64) without changing the others. It is not used by `lightgbm_final` yet: adopting it means training the final model again and using the test part once more (group decision).
- **How much error the tip adds:** the tip is up to the customer (and always 0 for cash payments), so it can only add error; on the same rides, it adds 21% (6.11 to 7.39). This is why the target leaves it out.
- **The threshold of 20 rides prevents a leak:** with `--min-pair-count 1`, the median of a pair seen once is the real distance of that ride, so the training RMSE falls (5.84 to 5.79) while the validation RMSE rises (6.11 to 6.22).
- **Sample size:** 6.26 with 5% of the rides, 6.17 with 10%, 6.11 with 20% (6.07 with 40% in the previous version). The rare routes gain the most from more data.

Other checks (all in `results/experiments.md`):

- **The 2024 rates did not change:** each month, the JFK flat fare is $70 (99.9% of JFK rate rides), the MTA tax $0.50, the improvement surcharge $1, the congestion surcharge $2.50, the airport fee $1.75 and the usual toll $6.94.
- **The number of passengers does not change the price:** from Upper East Side South to North, $13.58 with 1 passenger, $13.79 with 4.
- **The rate code found from the zones** (used by the web page) is the real one for 97% of JFK–Manhattan rides, 84% of rides to Newark, 98% of the other rides inside the city, but only 49% of rides leaving the city.
- **The model learns the time surcharges:** for the same ride, a Wednesday costs $1.70 more than a Sunday during the day, and $3.30 more from 4 PM to 8 PM (the $2.50 surcharge plus traffic).
- **What the model relies on** (share of LightGBM's gain): estimated distance 77%, rate code 9%, dropoff zone 7%, pickup zone 4%, estimated duration 3%, the time variables less than 1% together.
- **Precision on the test part:** 51% of the predictions within $2 of the real price, 86% within $5, 97% within $10.
- **Wrong rates in the data:** in 2024, 74,261 card and cash rides were billed at the JFK flat fare although neither end was at JFK; 37,261 of them are shorter than 1 mile, for a median price of $74.
- **Spotting overpriced rides:** 2% of the validation rides paid more than $10 above the prediction. The largest gaps are mostly long detours (38 miles from Midtown to Midtown), so the model points to rides worth checking, not to proven fraud.

### Commands of the LightGBM runs

Each one takes 5 to 20 minutes depending on the computer, and needs the 12 months of 2024 in `nyc-clean` or in the local cache.

```
uv run python scripts/train.py --model lightgbm --param n_estimators=1100 --param num_leaves=255 --param min_child_samples=2000 --param colsample_bytree=0.8 --param cat_smooth=50 --param cat_l2=50 --param min_data_per_group=100 --evaluate-test --run-name lightgbm_final
uv run python scripts/train.py --model lightgbm --param n_estimators=1100 --param num_leaves=255 --param min_child_samples=2000 --param colsample_bytree=0.8 --param cat_smooth=50 --param cat_l2=50 --param min_data_per_group=100 --no-month --run-name lightgbm_no_month
uv run python scripts/train.py --model lightgbm --param n_estimators=1100 --param num_leaves=255 --param min_child_samples=2000 --param colsample_bytree=0.8 --param cat_smooth=50 --param cat_l2=50 --param min_data_per_group=100 --use-actual-distance --evaluate-test --run-name lightgbm_actual_distance
uv run python scripts/train.py --model lightgbm --param n_estimators=1100 --param num_leaves=255 --param min_child_samples=2000 --param colsample_bytree=0.8 --param cat_smooth=50 --param cat_l2=50 --param min_data_per_group=100 --no-month --train-months 2024-01 2024-02 2024-03 2024-04 2024-05 2024-06 2024-07 2024-08 2024-09 2024-10 --test-months 2024-11 2024-12 --run-name lightgbm_time_split
```

### Limits

- **Rare routes are poorly priced.** The model does not know where the zones are: it learns the distance of each route from past rides. Only 9% of the possible pairs of zones have the 20 training rides needed. For the others, it uses the typical distance of the rides leaving the pickup zone, which can be very wrong: from Bayside to College Point, it assumes 8.8 miles when the zones are 3.7 miles apart in a straight line, and the price is too high. These routes are only 1.8% of the rides inside the city, so they barely change the overall score, but their RMSE is 11.9, against 4.5 for the known routes (validation rides of October 2024). A customer choosing zones at random would often meet this case, so the web page replaces the price with a red box. Estimating the distance of these routes from the map (`--route-fallback map`) brings their RMSE from 9.64 to 8.53 (see Experiments); it is not used by model A yet.
- The settings were chosen with validation rides from the whole year, including November and December: the check over time is not fully independent. They were also chosen before the number of passengers was removed.
- The test part was used twice: before and after removing the number of passengers. That choice was made on the taxi rates and the validation part, not on the test score.
- The model is valid for the 2024 rates: the congestion fee (`cbd_congestion_fee`), in force since January 2025, is not included. On January 2025, the model still gets an RMSE of 5.65, but predicts about $0.51 too low on the rides paying the fee.

## Status

- Done: uv project, loading and cache of `nyc-clean`, input checks, `RouteStats`, random split per month, check over time, baselines, LightGBM tuned and tested, experiments (`scripts/experiments.py`), test on January 2025, web page, unit tests, flake8
- To decide: whether model A uses the map fallback for rare routes
- Report: written (`docs/report/`)

