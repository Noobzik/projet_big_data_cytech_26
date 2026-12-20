# Model Evaluation

This document records the measured results of roadmap task
[M6.2](roadmap.md#m6-fare-prediction--exercise-5). It applies the
[prediction specification](prediction-specification.md) of M6.1: it builds the eligible datasets,
fits the constant baselines and two candidates on May, applies the three June decisions, measures
the value of the destination, and tests the frozen model once on July. Every number below comes
from the JSON report of one run of `exo5_ml_prediction_service/train.py`. The
[prediction service guide](../exo5_ml_prediction_service/README.md) describes the modules, the
settings, and the tests.

[![M6.2 model evaluation in four blocks. 1. Certified reads: the May and June partitions pass the four reader checks, trips follow their local pickup date, and each read reconciles the rows read with the rows assigned and set aside, which leaves 4,075,946 eligible May trips and 3,822,922 eligible June trips after the negative totals. 2. May fits the constant baselines and two candidates in preference order, a smoothed zone-pair mean in NumPy and gradient boosting on target-encoded zones. 3. June decides. Step 1 drops the passenger count for both candidates, because a withheld count raises RMSE by 0.4042 and 1.5651 USD. Step 2 keeps both directions disabled, with RMSEs from 54.8560 to 81.5888 USD. Step 3 selects gradient boosting, with an internal RMSE of 9.9753 USD against 10.4760 USD, and without the destination its RMSE rises to 16.7020 USD. The selection is then frozen. 4. July refits the frozen model on the same May trips, then opens the July partition once. The model serves 3,487,800 internal trips with an RMSE of 10.0389 USD, above the 10 USD target, an MAE of 5.3536 USD, and an R² of 0.7633, against an RMSE of 20.6441 USD for the constant baseline.](diagrams/m6-2-model-evaluation.svg)](diagrams/m6-2-model-evaluation.svg)

[Editable Excalidraw source](diagrams/m6-2-model-evaluation.excalidraw).

## Run

The run reads RustFS with the local defaults of the `S3_*` variables of the
[configuration](architecture.md#configuration):

```bash
cd exo5_ml_prediction_service
uv run --locked python train.py
```

The run recorded here started on **17 December 2026** at 10:03:24 UTC and took **86 seconds**.
The report goes to `build/m6-2-evaluation.json` by default, which Git ignores, and no model is
saved. A second run gave the same report apart from `runDate` and `runSeconds`. The first recorded
run, on 16 December 2026, gave the same decisions and the same scores.

| Component | Version |
|---|---|
| CPython | 3.14.7 |
| NumPy | 2.5.5 |
| PyArrow | 26.0.1 |
| scikit-learn | 1.10.0 |

Each partition passed the [four reader checks](../exo2_data_ingestion/README.md#reading-a-cleaned-month)
before and after its read. The receipts gave these inputs. The May and June receipts were the
same in the June protocol and in the July test, which alone read the July receipt:

| Partition | `contractVersion` | `source.sha256` | `reference.lookupSha256` |
|---|---:|---|---|
| 2026-05 | 1 | `9aa5a1609e2bf07d9051b7d530de05b1019e12a560ecb2c59c137c8b3a8b6750` | `1a99e105092230f8620f301edcca7f80d3080642ff404d28ed957d3fa222c8ed` |
| 2026-06 | 1 | `f340c62a18885c56176433c9db28e97d0a8a14e6e49869276ad8afb20ebf088b` | `1a99e105092230f8620f301edcca7f80d3080642ff404d28ed957d3fa222c8ed` |
| 2026-07 | 1 | `3260bb629c2f334055f8a566cbb02c15476b15120c45d7ad0aae46fc4bb06612` | `1a99e105092230f8620f301edcca7f80d3080642ff404d28ed957d3fa222c8ed` |

## Datasets

Trips follow their local pickup date, never `source_month`. Before the freeze, only the May and
June partitions were opened. Each read set aside the rows with an unusable pickup time, the
pickups outside May to July 2026, and the pickups of a month that it does not assign, and the
rows read equal the rows assigned plus the rows set aside:

| Partition | Rows read | Unusable pickup | Outside May to July | May pickups | June pickups | July pickups | Set aside by pickup month |
|---|---:|---:|---:|---:|---:|---:|---|
| 2026-05 | 4,090,836 | 0 | 13 | 4,090,822 | 1 | 0 | 2026-07: 0 |
| 2026-06 | 3,837,248 | 0 | 16 | 1 | 3,837,231 | 0 | 2026-07: 0 |

The May and June datasets keep the pickups of both partitions. A recorded zero total is kept, and
no trip has a NULL total or an unusable pickup time:

| Dataset | Pickups | NULL total | Negative total | Eligible | Internal | Inbound | Outbound | 265 at both ends | 264 | Missing key | Unmatched key |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2026-05 | 4,090,823 | 0 | 14,877 | 4,075,946 | 4,050,919 | 384 | 15,775 | 1,337 | 7,531 | 0 | 0 |
| 2026-06 | 3,837,232 | 0 | 14,310 | 3,822,922 | 3,796,221 | 400 | 17,563 | 1,949 | 6,789 | 0 | 0 |

The 7 June pickups found later in the July partition are counted under the [July test](#july-test)
and never joined the June dataset. Across the three partitions, the pickups are
4,090,823 in May, 3,837,239 in June, and 3,530,063 in July, with 68 pickups outside
May to July, for 11,458,193 rows.

The contract counts [43,888 negative totals](cleaned-data-contract.md#measured-baseline) in the
three files. The datasets exclude 14,877, 14,310, and 14,699 of them in May, June, and July,
43,886 in all. The other 2 belong to pickups of the June partition outside May to July, which
enter no dataset.

## Candidates and Baselines

The candidates and their preference order were fixed in `candidates.py` before any June score.
Both use the local pickup hour and weekday, the pickup zone, the destination zone, and, only when
Step 1 keeps it, the passenger count.

| Preference | Candidate | Model | Fixed settings |
|---:|---|---|---|
| 1 | `zone_pair_mean` | Smoothed mean of the zone pair, backed off to the additive pickup and destination zone means, then to the global mean, and scaled by a ratio for each weekday and hour, then for each passenger count with the unknown count as its own category | 20 smoothing trips at the prior value for every mean and ratio |
| 2 | `gradient_boosting` | `HistGradientBoostingRegressor` on the hour, the weekday, and the target encodings of the pickup zone, the destination zone, and the zone pair, plus the count as NaN when unknown with an indicator | Target encoder cross-fitted on 5 shuffled folds. Learning rate 0.1, at most 300 iterations, at most 63 leaves per tree, at least 100 trips per leaf, and early stopping on 0.1 of the May trips after 10 iterations without gain. Seed 20260501 |

The constant baselines are the mean `total_amount` of the eligible May trips of each category,
zero totals and unknown counts included:

| Category | May trips | Baseline (USD) |
|---|---:|---:|
| Internal | 4,050,919 | 30.3108 |
| Inbound | 384 | 95.8540 |
| Outbound | 15,775 | 120.2824 |

## Step 1. Passenger Count

Both versions of each candidate were fitted on the 4,050,919 eligible May internal trips and
compared on the same June internal trips. The difference is the RMSE with the count minus the
RMSE without it, in US dollars:

| Candidate | Group | Trips | RMSE with count | RMSE without count | Difference | Criterion | Passed |
|---|---|---:|---:|---:|---:|---|---|
| Zone-pair mean | Count supplied | 2,786,674 | 10.3216 | 10.3270 | -0.0054 | below 0 | yes |
| Zone-pair mean | Count absent in the source | 1,009,547 | 10.7033 | 10.8768 | -0.1735 | at most 0.25 | yes |
| Zone-pair mean | Count withheld | 2,786,674 | 10.7312 | 10.3270 | 0.4042 | at most 0.25 | no |
| Gradient boosting | Count supplied | 2,786,674 | 9.9012 | 10.0382 | -0.1371 | below 0 | yes |
| Gradient boosting | Count absent in the source | 1,009,547 | 9.5590 | 9.7993 | -0.2403 | at most 0.25 | yes |
| Gradient boosting | Count withheld | 2,786,674 | 11.6033 | 10.0382 | 1.5651 | at most 0.25 | no |

The withheld count fails for both candidates, so **neither keeps the passenger count**. In the
May training trips, only Flex Fare trips have an unknown count, so a hidden count takes the values
that each model learned from those trips. The withheld comparison bounds the rise in RMSE that
this causes. It does not check the price of a single trip.

## Step 2. Trips with One End Outside NYC

The June counts came before any score:

| Direction | June trips | Distinct June dates | Minimums reached |
|---|---:|---:|---|
| Inbound | 400 | 30 | yes |
| Outbound | 17,563 | 30 | yes |

Each extended model was fitted without the passenger count on the 4,067,078 eligible May
internal, inbound, and outbound trips. The existing-coverage check compares it with the Step 1
model on the same June internal trips:

| Candidate | Trips | RMSE Step 1 | RMSE extended | Rise | Passed |
|---|---:|---:|---:|---:|---|
| Zone-pair mean | 3,796,221 | 10.4760 | 10.4792 | 0.0031 | yes |
| Gradient boosting | 3,796,221 | 9.9753 | 9.9931 | 0.0178 | yes |

| Candidate | Direction | Trips | RMSE extended | RMSE baseline | Below baseline | Below 10 USD | Status | Newly covered |
|---|---|---:|---:|---:|---|---|---|---:|
| Zone-pair mean | Inbound | 400 | 59.5252 | 60.0895 | yes | no | Disabled | 0 |
| Zone-pair mean | Outbound | 17,563 | 81.2794 | 83.0397 | yes | no | Disabled | 0 |
| Gradient boosting | Inbound | 400 | 54.8560 | 60.0895 | yes | no | Disabled | 0 |
| Gradient boosting | Outbound | 17,563 | 81.5888 | 83.0397 | yes | no | Disabled | 0 |

Every direction beats its constant baseline but stays far above 10 USD, so **both directions stay
disabled** for both candidates, and each candidate keeps its Step 1 model.

## Step 3. Selection of One Model

Each candidate is scored with the model that it would serve, on the eligible June trips. The
baseline RMSE is that of the constant May baseline on the same served trips:

| Candidate | Category | Served | Eligible trips | Served trips | Coverage | RMSE | MAE | R² | Baseline RMSE |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| Zone-pair mean | Internal | yes | 3,796,221 | 3,796,221 | 1.0000 | 10.4760 | 5.5932 | 0.7507 | 20.9820 |
| Zone-pair mean | Inbound | unsupported | 400 | 0 | 0.0000 | n/a | n/a | n/a | n/a |
| Zone-pair mean | Outbound | unsupported | 17,563 | 0 | 0.0000 | n/a | n/a | n/a | n/a |
| Gradient boosting | Internal | yes | 3,796,221 | 3,796,221 | 1.0000 | 9.9753 | 5.2176 | 0.7740 | 20.9820 |
| Gradient boosting | Inbound | unsupported | 400 | 0 | 0.0000 | n/a | n/a | n/a | n/a |
| Gradient boosting | Outbound | unsupported | 17,563 | 0 | 0.0000 | n/a | n/a | n/a | n/a |

On the internal June trips, the constant May baseline has an MAE of 14.1072 USD and an R²
of -0.000008. Its R² is just below zero because it predicts the May mean, not the June mean.

| Candidate | Served trips | Servable trips | Servable coverage | Eligible trips | Dataset coverage |
|---|---:|---:|---:|---:|---:|
| Zone-pair mean | 3,796,221 | 3,814,184 | 0.9953 | 3,822,922 | 0.9930 |
| Gradient boosting | 3,796,221 | 3,814,184 | 0.9953 | 3,822,922 | 0.9930 |

| Scope | 265 at both ends | 264 | Missing key | Unmatched key | Inbound disabled | Outbound disabled |
|---|---:|---:|---:|---:|---:|---:|
| Zone-pair mean, June | 1,949 | 6,789 | 0 | 0 | 400 | 17,563 |
| Gradient boosting, June | 1,949 | 6,789 | 0 | 0 | 400 | 17,563 |

| Rule | Outcome |
|---|---|
| 1. RMSE at most 0.25 USD above the minimum of 9.9753 | `gradient_boosting` |
| 2. Most served eligible June trips | `gradient_boosting` |
| 3. Lower RMSE on the common trips, then the preference order | `gradient_boosting` |

The zone-pair mean is 0.5008 USD above the minimum, beyond the 0.25 USD margin, so
**gradient boosting is selected**.

## Frozen Selection

| Field | Value |
|---|---|
| Candidate | `gradient_boosting` |
| Passenger count | not kept |
| Enabled directions | none |
| Training trips | 4,050,919 eligible May internal trips |
| Features | `pickup_hour`, `pickup_weekday`, `pickup_zone_encoded`, `destination_zone_encoded`, `zone_pair_encoded` |
| Settings | Those of `gradient_boosting` above |

The report stores the selection as plain values, with its settings and the three baselines.
`train.py --save-model` saves the model that the July test fitted and scored, and the manifest of
the [saved model](../exo5_ml_prediction_service/README.md#saved-model) records this selection.

## Value of the Destination

The selected model was refitted on the same 4,050,919 May trips with the same settings,
without the destination zone and the zone pair, and compared on the same 3,796,221 June
internal trips. The result is descriptive and feeds no decision:

| Model | Features | RMSE | MAE | R² |
|---|---|---:|---:|---:|
| With the destination | `pickup_hour`, `pickup_weekday`, `pickup_zone_encoded`, `destination_zone_encoded`, `zone_pair_encoded` | 9.9753 | 5.2176 | 0.7740 |
| Without the destination | `pickup_hour`, `pickup_weekday`, `pickup_zone_encoded` | 16.7020 | 10.8053 | 0.3664 |

Removing the recorded drop-off zone raises the RMSE by **6.7268 USD**.

## July Test

After the freeze, the July test read the May and June partitions again, refitted the frozen
model on the same 4,050,919 May trips, and only then opened the July partition. Early stopping
ended neither the Step 1 fit of the selected model nor the refit, so both used the maximum of
300 iterations. The July pickups of the three partitions form the test dataset. The May and June
pickups of the July partition are counted and never used:

| Partition | Rows read | Unusable pickup | Outside May to July | May pickups | June pickups | July pickups | Set aside by pickup month |
|---|---:|---:|---:|---:|---:|---:|---|
| 2026-05 | 4,090,836 | 0 | 13 | 4,090,822 | 1 | 0 | 2026-06: 1 |
| 2026-06 | 3,837,248 | 0 | 16 | 1 | 3,837,231 | 0 | 2026-06: 3,837,231 |
| 2026-07 | 3,530,109 | 0 | 39 | 0 | 7 | 3,530,063 | 2026-05: 0, 2026-06: 7 |

| Dataset | Pickups | NULL total | Negative total | Eligible | Internal | Inbound | Outbound | 265 at both ends | 264 | Missing key | Unmatched key |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2026-07 | 3,530,063 | 0 | 14,699 | 3,515,364 | 3,487,800 | 477 | 19,303 | 1,837 | 5,947 | 0 | 0 |

The frozen model serves internal trips only. Each served eligible July trip gives one pair of
observed and predicted amounts:

| Model | Category | Served | Eligible trips | Served trips | Coverage | RMSE | MAE | R² | Baseline RMSE |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| Frozen model | Internal | yes | 3,487,800 | 3,487,800 | 1.0000 | 10.0389 | 5.3536 | 0.7633 | 20.6441 |
| Frozen model | Inbound | unsupported | 477 | 0 | 0.0000 | n/a | n/a | n/a | n/a |
| Frozen model | Outbound | unsupported | 19,303 | 0 | 0.0000 | n/a | n/a | n/a | n/a |

On the served July trips, the constant May baseline has an MAE of 13.8521 USD and an R²
of -0.0008.

| Scope | Served trips | RMSE | MAE | R² |
|---|---:|---:|---:|---:|
| Overall | 3,487,800 | 10.0389 | 5.3536 | 0.7633 |

| Coverage | Served trips | Denominator | Value |
|---|---:|---:|---:|
| Servable coverage | 3,487,800 | 3,507,580 eligible internal, inbound, and outbound trips | 0.9944 |
| Dataset coverage | 3,487,800 | 3,515,364 eligible trips | 0.9922 |

| Scope | 265 at both ends | 264 | Missing key | Unmatched key | Inbound disabled | Outbound disabled |
|---|---:|---:|---:|---:|---:|---:|
| July | 1,837 | 5,947 | 0 | 0 | 477 | 19,303 |

The overall July RMSE is **10.0389 USD**, so the frozen model misses the target of an RMSE
below 10 USD by 0.0389 USD. This is the result of the test. No setting or decision was changed
after July was read. The constant baseline gives an RMSE of 20.6441 USD on the same
trips. The RMSE of 10.0389 USD is almost twice the MAE of 5.3536 USD, so a minority of large
errors weighs on it, and the specification makes such a gap a reason to inspect the larger
errors.

The report describes the absolute errors of the served trips, in US dollars, and the share of the
sum of squared errors that the largest errors carry. The June row is that of the selected model
on the June internal trips:

| Month | Served trips | Median | 90th percentile | 99th percentile | 99.9th percentile | Largest error | Share of the largest trip | Share of the largest 0.1 % | Share of the largest 1 % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| June | 3,796,221 | 3.4776 | 10.5961 | 33.5456 | 81.1883 | 6,982.2749 | 0.1291 | 0.3394 | 0.5658 |
| July | 3,487,800 | 3.7419 | 10.7445 | 31.2147 | 82.5964 | 6,446.0155 | 0.1182 | 0.3577 | 0.5780 |

Half of the July estimates are within 3.74 USD of the recorded total, and nine in ten are within
10.74 USD. The 3,488 largest errors, 0.1 % of the served trips, carry 0.3577 of the squared
errors, and a single trip carries 0.1182. June has the same shape. These figures describe the
frozen model. They change no decision, and nothing was refitted from them.

## Limits

The [limits](prediction-specification.md#limits) of the specification apply. `DOLocationID`
stands in for the announced destination. The target excludes cash tips, and the models are
fitted on the eligible trips whatever their payment type, Flex Fare, card, and cash included,
so an estimate is not specific to one way of paying. The scores describe the eligible trips only,
and a trip refused for its zones or for a disabled direction receives no estimate. The prediction
service guide describes the [saved model](../exo5_ml_prediction_service/README.md#saved-model)
and the [inference script](../exo5_ml_prediction_service/README.md#inference).

No estimate is clamped, so the frozen model can return a negative amount. One of the 3,487,800
July estimates is negative. A trip from zone 214 to zone 214, picked up on Sunday 5 July 2026
between 21:00 and 22:00, receives -2.12 USD, while its recorded total is 7.91 USD. On the full
grid of internal requests, 263 by 263 zones by the 168 hours of the week, 10 estimates are
negative.
