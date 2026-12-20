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