# Experiments of exercise 5

Written by `scripts/experiments.py`. One section per experiment.

## rates: Point 1: the rates, surcharges and main toll of each month of 2024.

Card and cash rides of `nyc-clean`. The fixed parts of the price are the same every month; the mean fare of a 2-mile ride (standard rate) still changes, because the meter also counts the time spent in traffic.

| month | JFK flat fare | share at that fare (%) | MTA tax | improvement surcharge | congestion surcharge | airport fee | usual toll | share of tolls at that value (%) | mean fare of a 2-mile ride |
|---|---|---|---|---|---|---|---|---|---|
| 2024-01 | 70.00 | 99.95 | 0.50 | 1.00 | 2.50 | 1.75 | 6.94 | 92.12 | 14.10 |
| 2024-02 | 70.00 | 99.94 | 0.50 | 1.00 | 2.50 | 1.75 | 6.94 | 92.27 | 14.32 |
| 2024-03 | 70.00 | 99.93 | 0.50 | 1.00 | 2.50 | 1.75 | 6.94 | 92.29 | 14.41 |
| 2024-04 | 70.00 | 99.92 | 0.50 | 1.00 | 2.50 | 1.75 | 6.94 | 91.92 | 14.67 |
| 2024-05 | 70.00 | 99.94 | 0.50 | 1.00 | 2.50 | 1.75 | 6.94 | 91.78 | 15.02 |
| 2024-06 | 70.00 | 99.92 | 0.50 | 1.00 | 2.50 | 1.75 | 6.94 | 91.58 | 14.70 |
| 2024-07 | 70.00 | 99.94 | 0.50 | 1.00 | 2.50 | 1.75 | 6.94 | 91.31 | 14.48 |
| 2024-08 | 70.00 | 99.96 | 0.50 | 1.00 | 2.50 | 1.75 | 6.94 | 91.16 | 14.37 |
| 2024-09 | 70.00 | 99.96 | 0.50 | 1.00 | 2.50 | 1.75 | 6.94 | 91.47 | 15.29 |
| 2024-10 | 70.00 | 99.95 | 0.50 | 1.00 | 2.50 | 1.75 | 6.94 | 91.63 | 15.34 |
| 2024-11 | 70.00 | 99.95 | 0.50 | 1.00 | 2.50 | 1.75 | 6.94 | 91.49 | 15.23 |
| 2024-12 | 70.00 | 99.94 | 0.50 | 1.00 | 2.50 | 1.75 | 6.94 | 90.77 | 15.81 |

## passengers: Point 3: does the number of passengers change the price?

Standard rate, card and cash rides of 2024. Yellow taxis do not charge per passenger.

**2-mile rides:**

| passenger_count | rides | mean | median |
|---|---|---|---|
| 1.00 | 1,460,066 | 19.55 | 18.90 |
| 2.00 | 264,630 | 19.75 | 18.90 |
| 3.00 | 61,957 | 19.88 | 19.20 |
| 4.00 | 36,482 | 20.07 | 19.20 |
| 5.00 | 16,214 | 19.22 | 18.50 |
| 6.00 | 11,186 | 19.38 | 18.90 |

**Upper East Side South (237) to Upper East Side North (236):**

| passenger_count | rides | mean |
|---|---|---|
| 1.00 | 214,034 | 13.58 |
| 2.00 | 34,902 | 13.62 |
| 3.00 | 7,290 | 13.66 |
| 4.00 | 3,110 | 13.79 |
| 5.00 | 2,668 | 13.55 |
| 6.00 | 1,753 | 13.61 |

## spread: Points 4 and 5: concentration of the routes, spread of the real distance on a route.

Training rides of 2024 (20% sample), rides leaving the city excluded.

| share of rides | pairs needed | share of the possible pairs (%) |
|---|---|---|
| 50% | 455 | 0.66 |
| 80% | 1,348 | 1.95 |
| 90% | 2,180 | 3.15 |
| 95% | 3,300 | 4.77 |

- 6,327 pairs have at least 20 training rides (9.1% of the possible pairs); they carry 98.2% of the rides inside the city.
- On those pairs, the real distance differs from the median of its pair by 0.27 mi typically, 0.43 mi on average, and more than 0.84 mi for 1 ride in 10 (standard deviation 0.87 mi).
- On the same pair, one more mile costs $2.94: the typical gap is worth $0.79. The distance gap explains 23% of the price differences between rides of the same pair; the rest comes from time (traffic), tolls and surcharges.

| trip_distance | rides | typical gap (mi) | typical gap (% of the route) |
|---|---|---|---|
| (0, 1] | 1,192,830 | 0.19 | 24.73 |
| (1, 2] | 1,739,432 | 0.26 | 18.07 |
| (2, 5] | 1,170,388 | 0.32 | 11.11 |
| (5, 10] | 373,281 | 0.49 | 6.64 |
| (10, 50] | 348,662 | 0.60 | 3.83 |

## rate_rule: Point 6: how often is the rate code found from the zones the real one?

Card and cash rides of 2024 (`zones.suggest_rate_code`, used by the web page).

| group | rides | rate found from the zones is the real one (%) |
|---|---|---|
| JFK to Manhattan | 990,842 | 96.97 |
| Manhattan to JFK | 295,008 | 95.98 |
| leaving the city (zone 265) | 168,435 | 48.71 |
| other rides | 33,445,901 | 97.71 |
| to Newark airport | 102,025 | 84.22 |

## jfk_fare_elsewhere: Point 19: rides billed at the JFK flat fare that do not touch JFK.

Card and cash rides of 2024 with rate code 2 (JFK flat fare).

| elsewhere | rides | median_miles | median_price |
|---|---|---|---|
| pickup or dropoff at JFK | 1,266,345 | 18.00 | 82.69 |
| neither pickup nor dropoff at JFK | 74,261 | 0.94 | 79.00 |

- 37,261 of the rides away from JFK are shorter than 1 mile, for a median price of $74.00: most likely a wrong rate entered by the driver.

## importance: Point 15: what does the final model rely on?

Share of the total gain of each variable in `lightgbm_final` (LightGBM's importance: how much the splits on it reduce the error).

| variable | share of gain (%) |
|---|---|
| est_distance | 77.22 |
| rate_code_id | 8.71 |
| dropoff_location_id | 6.71 |
| pickup_location_id | 3.67 |
| est_duration | 2.63 |
| hour | 0.27 |
| day_of_week | 0.25 |
| hour_band | 0.24 |
| month | 0.17 |
| vendor_id | 0.10 |
| is_weekend | 0.02 |

## surcharges: Point 16: does the final model learn the time surcharges?

Predicted price of the same ride (Upper East Side South to North, standard rate) at each hour of Wednesday 16 and Sunday 20 October 2024. Fixed surcharges: $1 from 8 PM to 6 AM, $2.50 on weekdays from 4 PM to 8 PM; the predicted price also follows the traffic.

| hour | Wednesday | Sunday | Wednesday - Sunday |
|---|---|---|---|
| 0 | 12.76 | 12.91 | -0.15 |
| 1 | 12.72 | 12.87 | -0.15 |
| 2 | 12.71 | 12.57 | 0.13 |
| 3 | 12.67 | 12.50 | 0.17 |
| 4 | 12.63 | 12.58 | 0.05 |
| 5 | 12.47 | 12.32 | 0.15 |
| 6 | 11.92 | 11.30 | 0.62 |
| 7 | 13.67 | 11.99 | 1.68 |
| 8 | 13.39 | 11.59 | 1.80 |
| 9 | 13.48 | 11.79 | 1.69 |
| 10 | 13.78 | 12.02 | 1.76 |
| 11 | 14.08 | 12.28 | 1.81 |
| 12 | 14.38 | 12.60 | 1.78 |
| 13 | 14.31 | 12.70 | 1.60 |
| 14 | 14.99 | 13.20 | 1.79 |
| 15 | 14.70 | 13.11 | 1.58 |
| 16 | 16.02 | 12.73 | 3.28 |
| 17 | 15.98 | 12.58 | 3.40 |
| 18 | 15.57 | 12.13 | 3.44 |
| 19 | 15.03 | 11.91 | 3.12 |
| 20 | 13.59 | 12.85 | 0.74 |
| 21 | 13.52 | 12.88 | 0.65 |
| 22 | 13.43 | 12.74 | 0.69 |
| 23 | 13.11 | 12.53 | 0.58 |

## precision: Point 18: how often is the final model close to the real price?

Test part (1,064,118 rides), `lightgbm_final`.

| error | all rides (%) | known dropoff (%) |
|---|---|---|
| within $1 | 28.1 | 28.3 |
| within $2 | 51.1 | 51.5 |
| within $5 | 86.2 | 86.8 |
| within $10 | 96.8 | 97.2 |

## anomalies: Point 17: can the model point to rides paid far above the usual price?

Validation part, rides with a known dropoff and no negotiated fare (1,051,049 rides).

| ride | share of the rides (%) |
|---|---|
| paid more than $10 above | 1.99 |
| paid more than $20 above | 0.37 |
| paid more than $10 above and twice the prediction | 0.27 |

**The 10 rides paid the most above the prediction:**

| # | from | to | rate | miles | minutes | paid | predicted |
|---|---|---|---|---|---|---|---|
| 0 | Lower East Side (Manhattan) | East New York/Pennsylvania Avenue (Brooklyn) | 4 | 45.93 | 160.00 | 404.10 | 101.95 |
| 1 | TriBeCa/Civic Center (Manhattan) | Yorkville West (Manhattan) | 3 | 72.37 | 208.00 | 341.02 | 51.75 |
| 2 | East Chelsea (Manhattan) | Penn Station/Madison Sq West (Manhattan) | 1 | 28.69 | 256.00 | 227.90 | 14.74 |
| 3 | Midtown Center (Manhattan) | Midtown Center (Manhattan) | 1 | 37.90 | 172.00 | 208.54 | 13.45 |
| 4 | LaGuardia Airport (Queens) | Woodside (Queens) | 1 | 49.98 | 121.00 | 203.05 | 28.29 |
| 5 | Newark Airport (New Jersey) | Flushing (Queens) | 4 | 35.43 | 63.00 | 287.22 | 117.41 |
| 6 | JFK Airport (Queens) | JFK Airport (Queens) | 1 | 47.30 | 93.00 | 190.93 | 22.28 |
| 7 | Yorkville East (Manhattan) | East Harlem North (Manhattan) | 1 | 16.38 | 216.00 | 178.50 | 17.12 |
| 8 | Times Sq/Theatre District (Manhattan) | Clinton East (Manhattan) | 3 | 45.19 | 114.00 | 205.98 | 52.92 |
| 9 | Meatpacking/West Village West (Manhattan) | Little Italy/NoLiTa (Manhattan) | 1 | 39.58 | 110.00 | 168.30 | 16.17 |

## seasons: Point 2: does the monthly pattern of 2024 repeat in 2023?

Raw TLC files: 2023 downloaded from the TLC website (same meter rates as 2024), 2024 from `nyc-raw`. Card and cash rides, price ≤ $500, duration under 3 hours. Correlation of the 12 monthly values between the two years:

- mean fare, 2 miles: correlation 0.970
- median minutes, 2 miles: correlation 0.978
- mean price: correlation 0.962
- airport share (%): correlation 0.947

| month | mean fare, 2 miles 2023 | mean fare, 2 miles 2024 | median minutes, 2 miles 2023 | median minutes, 2 miles 2024 | mean price 2023 | mean price 2024 | airport share (%) 2023 | airport share (%) 2024 |
|---|---|---|---|---|---|---|---|---|
| 1 | 13.60 | 14.10 | 12.27 | 12.83 | 23.91 | 23.90 | 10.11 | 9.99 |
| 2 | 13.83 | 14.32 | 12.63 | 13.12 | 23.82 | 23.84 | 9.58 | 9.34 |
| 3 | 14.09 | 14.41 | 12.78 | 13.12 | 24.62 | 24.69 | 10.69 | 10.36 |
| 4 | 14.19 | 14.67 | 12.75 | 13.43 | 25.07 | 25.02 | 11.10 | 10.63 |
| 5 | 14.60 | 15.02 | 13.33 | 13.92 | 25.65 | 25.59 | 11.45 | 11.02 |
| 6 | 14.44 | 14.70 | 13.10 | 13.42 | 25.64 | 25.37 | 11.62 | 10.94 |
| 7 | 14.14 | 14.48 | 12.53 | 13.12 | 25.50 | 25.77 | 11.95 | 12.05 |
| 8 | 14.03 | 14.37 | 12.57 | 13.08 | 25.63 | 25.98 | 12.29 | 12.44 |
| 9 | 15.25 | 15.29 | 13.98 | 14.23 | 26.38 | 26.31 | 11.81 | 11.50 |
| 10 | 15.09 | 15.34 | 14.07 | 14.52 | 25.95 | 26.02 | 11.31 | 11.14 |
| 11 | 15.22 | 15.23 | 14.12 | 14.33 | 25.51 | 25.09 | 10.84 | 10.05 |
| 12 | 15.37 | 15.81 | 14.00 | 14.58 | 25.43 | 25.68 | 10.23 | 10.22 |

## lightgbm_no_month: Training lightgbm_no_month: --no-month.

`--no-month`, 302.2 s of fitting.
- train: RMSE 5.934, MAE 2.942, R² 0.9128 (4,965,887 rides)
- validation: RMSE 6.164, MAE 3.014, R² 0.9064 (1,064,121 rides)

## lightgbm_time_split: Training lightgbm_time_split: --no-month --train-months 2024-01 2024-02 2024-03 2024-04 2024-05 2024-06 2024-07 2024-08 2024-09 2024-10 --test-months 2024-11 2024-12.

`--no-month --train-months 2024-01 2024-02 2024-03 2024-04 2024-05 2024-06 2024-07 2024-08 2024-09 2024-10 --test-months 2024-11 2024-12`, 340.9 s of fitting.
- train: RMSE 5.880, MAE 2.875, R² 0.9147 (5,835,139 rides)
- test: RMSE 6.313, MAE 3.241, R² 0.8985 (1,258,987 rides)

## lightgbm_no_route_estimates: Training lightgbm_no_route_estimates: --no-route-estimates.

`--no-route-estimates`, 302.9 s of fitting.
- train: RMSE 5.883, MAE 2.904, R² 0.9143 (4,965,887 rides)
- validation: RMSE 6.127, MAE 2.976, R² 0.9075 (1,064,121 rides)

## lightgbm_actual_distance: Training lightgbm_actual_distance: --use-actual-distance --evaluate-test.

`--use-actual-distance --evaluate-test`, 318.6 s of fitting.
- train: RMSE 3.654, MAE 1.797, R² 0.9669 (4,965,887 rides)
- validation: RMSE 3.877, MAE 1.862, R² 0.9630 (1,064,121 rides)
- test: RMSE 3.813, MAE 1.855, R² 0.9637 (1,064,118 rides)

## lightgbm_usual_rate_code: Training lightgbm_usual_rate_code: --usual-rate-code --evaluate-test.

`--usual-rate-code --evaluate-test`, 270.0 s of fitting.
- train: RMSE 6.676, MAE 3.073, R² 0.8896 (4,965,887 rides)
- validation: RMSE 6.899, MAE 3.159, R² 0.8827 (1,064,121 rides)
- test: RMSE 6.780, MAE 3.148, R² 0.8853 (1,064,118 rides)

## lightgbm_with_tip: Training lightgbm_with_tip: --with-tip.

`--with-tip`, 260.1 s of fitting.
- train: RMSE 7.065, MAE 3.806, R² 0.9053 (4,965,887 rides)
- validation: RMSE 7.386, MAE 3.917, R² 0.8971 (1,064,121 rides)

## lightgbm_min_pair_1: Training lightgbm_min_pair_1: --min-pair-count 1.

`--min-pair-count 1`, 268.2 s of fitting.
- train: RMSE 5.794, MAE 2.855, R² 0.9168 (4,965,887 rides)
- validation: RMSE 6.217, MAE 2.984, R² 0.9048 (1,064,121 rides)

## lightgbm_map_fallback: Training lightgbm_map_fallback: --route-fallback map.

`--route-fallback map`, 282.3 s of fitting.
- train: RMSE 5.812, MAE 2.864, R² 0.9163 (4,965,887 rides)
- validation: RMSE 6.082, MAE 2.949, R² 0.9089 (1,064,121 rides)

## lightgbm_sample_05: Training lightgbm_sample_05: --sample-frac 0.05.

`--sample-frac 0.05`, 81.5 s of fitting.
- train: RMSE 5.843, MAE 2.869, R² 0.9153 (1,241,470 rides)
- validation: RMSE 6.330, MAE 3.070, R² 0.9018 (266,029 rides)

## lightgbm_sample_10: Training lightgbm_sample_10: --sample-frac 0.1.

`--sample-frac 0.1`, 159.8 s of fitting.
- train: RMSE 5.808, MAE 2.866, R² 0.9162 (2,482,944 rides)
- validation: RMSE 6.202, MAE 3.000, R² 0.9054 (532,060 rides)

## january_2025: Test on January 2025: the model trained on 2024 against the new congestion fee.

Models trained on 2024, tested on January 2025 (20% of the month), never seen. For comparison, `lightgbm_final` has an RMSE of 5.506 on the test rides of January 2024.

- `lightgbm_final`: RMSE 5.647, MAE 2.666
- `baseline_route_linear`: RMSE 8.334, MAE 3.973

Since 5 January 2025, rides entering the Manhattan congestion zone pay a fee (`cbd_congestion_fee`), unknown to the 2024 model:

| rides | count | share (%) | mean fee | mean error (predicted - paid) | RMSE |
|---|---|---|---|---|---|
| with the congestion fee | 363,062 | 65.03 | 0.75 | -0.51 | 4.52 |
| without | 195,280 | 34.97 | 0.00 | 0.22 | 7.30 |
| all | 558,342 | 100.00 | 0.49 | -0.26 | 5.65 |

## compare: Compare the LightGBM trainings on the same validation rides, by kind of route.

Validation part (1,064,121 rides), RMSE by kind of route. Common routes have at least 20 training rides; rare routes have fewer (inside the city).

| model | RMSE | MAE | common routes (97.1%) | rare routes (1.9%) | leaving the city (0.9%) |
|---|---|---|---|---|---|
| lightgbm_final | 6.114 | 2.964 | 4.294 | 9.635 | 44.240 |
| lightgbm_no_month | 6.164 | 3.014 | 4.369 | 9.658 | 44.205 |
| lightgbm_no_route_estimates | 6.127 | 2.976 | 4.319 | 9.640 | 44.189 |
| lightgbm_actual_distance | 3.877 | 1.862 | 2.946 | 6.870 | 25.157 |
| lightgbm_usual_rate_code | 6.899 | 3.159 | 4.901 | 11.409 | 48.998 |
| lightgbm_map_fallback | 6.082 | 2.949 | 4.293 | 8.530 | 44.234 |
| lightgbm_sample_05 | 6.263 | 3.062 | 4.389 | 11.980 | 44.284 |
| lightgbm_sample_10 | 6.173 | 2.998 | 4.324 | 10.527 | 44.395 |

**Months never seen** (both without the month as a variable; RMSE on rides of November and December):

| month | trained on random rides of all 2024 | trained on January to October only |
|---|---|---|
| 2024-11 | 6.018 | 6.027 |
| 2024-12 | 6.380 | 6.583 |
