Models trained on 2024, tested on January 2025 (20% of the month), never seen. For comparison, `lightgbm_final` has an RMSE of 5.506 on the test rides of January 2024.

- `lightgbm_final`: RMSE 5.647, MAE 2.666
- `baseline_route_linear`: RMSE 8.334, MAE 3.973

Since 5 January 2025, rides entering the Manhattan congestion zone pay a fee (`cbd_congestion_fee`), unknown to the 2024 model:

| rides | count | share (%) | mean fee | mean error (predicted - paid) | RMSE |
|---|---|---|---|---|---|
| with the congestion fee | 363,062 | 65.03 | 0.75 | -0.51 | 4.52 |
| without | 195,280 | 34.97 | 0.00 | 0.22 | 7.30 |
| all | 558,342 | 100.00 | 0.49 | -0.26 | 5.65 |