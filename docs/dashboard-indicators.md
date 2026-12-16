# Dashboard Indicators

This document selects the indicators of the dashboard of exercise 4. It is the output of roadmap
task [M5.1](roadmap.md#m5-dashboard--exercise-4). Each indicator answers one business question of
the [dimensional model](dimensional-model.md#business-questions) and names the query file of that
question with the output columns that serve it. M4.4 stores these files in `exo3_sql_olap/queries/`,
and the dashboard reads their rows through [interface I8](architecture.md#interfaces). M5.2 selects
the dashboard tool and its connection. M5.3 builds the charts and filters of this catalog.

[![M5.1 workflow. The cleaned months 2026-05, 2026-06, and 2026-07 of M3.3, interface I9, each have a summary.json, a publication.json, and the Parquet files that its receipt lists, whose number depends on the publication run, 4 per month in the measured run, with 11,458,193 accepted trips in total. exo4_dashboard/cleaned_months.py reads a month through certified and read_month. It applies the four reader checks before and after each read, reads only the files that the receipt lists, and fails closed with FileNotFoundError or ValueError. The notebook notebooks/cleaned_exploration.py certifies the three months and then requires the same receipt at every read. It runs 32 reconciliation checks, with exact counts and amounts to the cent, against the values recorded by the contract, the receipts, the M4.3 load, and the M4.4 results, and profiles each business question BQ1 to BQ12 of docs/dimensional-model.md with only the columns it needs. It writes nothing and reads no warehouse table. Its profiles and reference values feed docs/dashboard-indicators.md, which records 22 indicators, K01 to K22, each with its definition, grain, filters, label, chart family, query file of M4.4 from interface I8 with its output columns, and reference value, and lists the rejected indicators and the open points. The M5.3 dashboard builds the indicators: it uses the connection and month check of M5.2, runs the query files and selects their rows, shows each indicator with its label, and compares the reference values. tests/test_cleaned_months.py tests each check of the reader with 63 cases on local files and no network, including empty or malformed file lists and row counts. The HTML export of the notebook runs every cell against RustFS and ends with exit status 1 when a read or a check fails. A reconciliation difference raises one ValueError that lists every difference, and no profile runs, as tests/test_cleaned_exploration.py checks on local files. Nothing in M5.1 writes to RustFS or reads PostgreSQL.](diagrams/m5-1-dashboard-indicators.svg)](diagrams/m5-1-dashboard-indicators.svg)

[Editable Excalidraw source](diagrams/m5-1-dashboard-indicators.excalidraw).

The notebook `exo4_dashboard/notebooks/cleaned_exploration.py` measured every reference value
below. It reads the cleaned months 2026-05, 2026-06, and 2026-07 through
[interface I9](architecture.md#interfaces) with the reader `exo4_dashboard/cleaned_months.py`
([D17](architecture.md#decisions)), and it reads no warehouse table ([D6](architecture.md#decisions)).
The [exercise 4 README](../exo4_dashboard/README.md) gives the commands that run it. The
[published row](cleaned-data-contract.md#published-row) of the contract defines every field named
below.

## Certified Reads

A month is read only when the
[four reader checks](../exo2_data_ingestion/README.md#reading-a-cleaned-month) pass.
`certified(month, filesystem, bucket)` derives the keys of `summary.json` and `publication.json`
from the requested month, applies the four checks, and returns the receipt.
`read_month(month, filesystem, bucket, columns=None)` reads exactly the part files that the receipt
lists, with the requested columns and a `source_month` column taken from the partition path. It
then applies the checks again and requires the same receipt. A missing marker raises
`FileNotFoundError`, and every other failure raises `ValueError`. The notebook also requires, at
every read of a month, the receipt of its first certification, so that all profiles describe the
same files.

The three months hold 11,458,193 accepted trips, and the rows of each month equal its
`rows.accepted` and `cleaned.rows`. Before any profile, the notebook compares the rows with 32
values recorded by the contract, the publication receipts, the dimensional model, the warehouse load
of M4.3, and the expected results of M4.4. [Verification](#verification) lists them. Counts are
exact, and amounts are `decimal128(12, 2)` sums compared to the cent.

## Selection Rules

- An indicator shows the measures that one query file returns, in the rows of one or more of its
  groupings. No indicator needs a new query, a parameter, or a measure computed across rows.
- The profile of the question decides the chart family: a line for a series of days or hours
  without gaps, a bar for categories and months, a heatmap for two categorical dimensions, a map
  for geographic zones, and a table for many rows or many measures per row.
- Every indicator displays its label: the coverage beside a mean, a ratio, or a sum, the word
  incomplete beside a sum whose field is incomplete, the `(missing)` and `(unrecognized)` groups,
  zones 264 and 265 apart from the geographic zones, and the trips that its grouping counts beside
  the result.
- A file follows the [query conventions](../exo3_sql_olap/README.md#query-conventions) of M4.4.
  It returns only the groups that hold trips, except the fixed sets that its question names, which
  can return 0: the days and months in BQ1, the 168 weekday hours in BQ2, the months in BQ6 and
  BQ11, and the months of each payment type or vendor in BQ7 and BQ9. A group without a row is
  absent, not a returned 0. The rows `without_date_key`, `without_pickup_hour`, and
  `outside_source_months` return only their trip count, and their other columns are NULL. Shares
  are fractions of the trips of their grouping.
- A reference value is measured on the cleaned rows with the rules of the question. The warehouse
  holds the same accepted trips, loaded by M4.3. A reference value either equals a column that the
  query file returns, or is derived from returned columns by the operation that it states, or is
  measured by the notebook only. M5.3 compares only returned values directly.

## Indicators

### Definitions

Each definition quotes the measures of the business question. In the formulas, `f` is
`dw.fact_trip`.

| ID | BQ | Indicator | Definition | Grain | Dimensions | Chart |
|---|---|---|---|---|---|---|
| K01 | BQ1 | Trips per pickup day | Trips, `count(*)`, of the trips whose `pickup_date_key` is not NULL | One calendar day | `dim_date.full_date` | Line |
| K02 | BQ1 | Trips per pickup month | Trips, `count(*)`, of the trips whose `pickup_date_key` is not NULL | One calendar month | `dim_date.year_month` | Bar |
| K03 | BQ2 | Mean trips per weekday and pickup hour | Trips divided by the number of `dim_date` days with the same `iso_day_of_week`, both restricted to days whose `year_month` is a `source_month` of `fact_trip` | One weekday and one hour | `iso_day_of_week`, `day_name`, `is_weekend`, `f.pickup_hour` | Heatmap |
| K04 | BQ3 | Trips per geographic zone, for each role | Trips, and their share of all trips of the role, zones 264 and 265 and missing or unrecognized keys included | One zone and one role | Pickup or drop-off `dim_zone.location_id` where `is_geographic` | Bar of the zones ranked by trips ([D21](architecture.md#decisions)) |
| K05 | BQ3 | Trips per borough and per service zone, for each role | Trips, and their share of all trips of the role at the same level | One borough or service zone and one role | `dim_borough.borough_name`, `dim_service_zone.service_zone_name` | Bar |
| K06 | BQ3 | Trips of zones 264 and 265 and of missing or unrecognized keys | Trips, and their share of all trips of the role | One zone or group and one role | `dim_zone.location_id` where not `is_geographic`, `(missing)`, `(unrecognized)` | Table |
| K07 | BQ4 | Busiest zone-to-zone flows | Trips, mean `trip_distance`, and mean `total_amount`, each mean with its coverage, ordered by trips descending. Beside each mean `trip_distance`, the trips carrying `above_review_marker:trip_distance` | One pickup zone and one drop-off zone | Pickup and drop-off `dim_zone.location_id` | Table |
| K08 | BQ4 | Borough-to-borough flows | The measures of K07 | One pickup borough and one drop-off borough | Pickup and drop-off `dim_borough.borough_name` | Heatmap |
| K09 | BQ5 | Airport trips and fees | Trips, and `sum(airport_fee)` and mean `total_amount`, each with its coverage | One airport zone and one role, and one total over all eligible trips, each counted once | Airport zone and role | Bar |
| K10 | BQ5 | Rate codes of the airport trips | Trips | One airport zone, one role, and one rate code | Airport zone, role, `dim_ratecode.ratecode_name` | Bar, stacked by rate code |
| K11 | BQ6 | Amounts per pickup month | `sum()` of each of the ten amounts, each with its coverage | One calendar month | `dim_date.year_month` | Bar |
| K12 | BQ6 | Amounts per pickup hour and per pickup borough | `sum()` of each of the ten amounts, each with its coverage | One hour, or one borough | `f.pickup_hour`, then pickup `dim_borough.borough_name` | Line for hours, bar for boroughs |
| K13 | BQ7 | Trips and receipts per payment type | Trips and their share, and `sum(total_amount)` with its coverage | One payment type | `dim_payment_type.payment_type_name` | Bar |
| K14 | BQ7 | Payment type shares per pickup month | Trips, and their share of the trips of the same month over every payment type | One payment type and one month | `payment_type_name`, `dim_date.year_month` | Bar, stacked by payment type within each month |
| K15 | BQ8 | Card tip rate and share of trips with a tip | Card trips have `payment_type` 1, and a card trip is usable when `tip_amount` is not NULL and `fare_amount > 0`. Card trips, usable trips, and the coverage `usable_trips / card_trips`. Tip rate `sum(tip_amount) / sum(fare_amount)` over the usable trips of the group. Share of trips with `tip_amount > 0`, divided by the usable trips and not by the card trips | One hour, or one borough | `f.pickup_hour`, then pickup `dim_borough.borough_name` | Line for hours, bar for boroughs |
| K16 | BQ9 | Vendor comparison | Trips, `sum(total_amount)` with its coverage, the coverage of `store_and_fwd_flag`, and trips with `cardinality(quality_flags) > 0`, with the trips of each store-and-forward value | One vendor, and one vendor and store-and-forward value | `dim_vendor.vendor_name`, `dim_store_and_fwd.store_and_fwd_name` | Table |
| K17 | BQ9 | Vendor trips per pickup month | Trips | One vendor and one month | `vendor_name`, `dim_date.year_month` | Bar |
| K18 | BQ10 | Trips, fares, and distances per rate code | Trips, mean `fare_amount`, and mean `trip_distance` including zeros, each mean with its coverage. Beside the mean `trip_distance`, the trips carrying `above_review_marker:trip_distance` | One rate code | `dim_ratecode.ratecode_name` | Table, with a bar of trips |
| K19 | BQ11 | Distance, duration, speed, and passenger distributions | Mean, median, and 90th percentile of `trip_distance` and `trip_duration_seconds`, means including zeros, each with its coverage and the count of zeros. Mean and median speed, without a 90th percentile, with the coverage. Fare per mile, the ratio of sums `sum(fare_amount) / sum(trip_distance)` over the trips with `trip_distance > 0` and a `fare_amount`, with its coverage. Mean `passenger_count`, its coverage, and the counts of zero and NULL values, without a percentile. Trips with `above_review_marker:trip_distance` | One month, or one borough | `dim_date.year_month`, then pickup `dim_borough.borough_name` | Table |
| K20 | BQ12 | Flags per source file | Flagged trips, trips with a pickup but no date key, and flag occurrences through `unnest(quality_flags)` | One `source_month`, and one `source_month` and flag identifier | `f.source_month`, flag identifier | Table |
| K21 | BQ12 | Coverage of the nullable fields per source file and payment code | The coverage of each published field that may be NULL | One `source_month` and one exact payment code | `f.source_month`, `coalesce(payment_type, payment_type_unrecognized)` | Heatmap |
| K22 | BQ12 | Request source codes per source file | Trips per `request_source` code | One `source_month` and one code | `f.source_month`, `request_source` | Table |

### Query Rows and Labels

The `grouping` column of a file selects the rows of an indicator.
[`bq10_rate_codes.sql`](../exo3_sql_olap/queries/bq10_rate_codes.sql) has one grouping and
no `grouping` column.

| ID | Query file | Rows and output columns | Filters | Label to display |
|---|---|---|---|---|
| K01 | [`bq01_daily_monthly_trips.sql`](../exo3_sql_olap/queries/bq01_daily_monthly_trips.sql) | `day`: `date_key`, `full_date`, `year_month`, `trips`. `without_date_key`: `trips` | Pickup month | Trips without a date key, counted beside the line. The line breaks between two shown days that are not consecutive |
| K02 | [`bq01_daily_monthly_trips.sql`](../exo3_sql_olap/queries/bq01_daily_monthly_trips.sql) | `month`: `year_month`, `trips`. `without_date_key`: `trips` | Pickup month | Trips without a date key, counted beside the bars |
| K03 | [`bq02_weekday_hour_trips.sql`](../exo3_sql_olap/queries/bq02_weekday_hour_trips.sql) | `weekday_hour`: `iso_day_of_week`, `day_name`, `is_weekend`, `pickup_hour`, `trips`, `days`, `trips_per_day`. `without_date_key` and `outside_source_months`: `trips` | None | Mean per calendar day of the three months. The two counts beside the result |
| K04 | [`bq03_zone_trips.sql`](../exo3_sql_olap/queries/bq03_zone_trips.sql) | `pickup_zone` and `dropoff_zone`: `location_id`, `zone_name`, `is_geographic`, `trips`, `trips_share` | Role | Geographic zones only. Zones 264 and 265 appear in K06. A geographic zone without trips has no row, not a returned 0, and no bar. `trips_share` divides by all 11,458,193 trips of the role, so the shares of the geographic zones add up to less than 1 |
| K05 | [`bq03_zone_trips.sql`](../exo3_sql_olap/queries/bq03_zone_trips.sql) | `pickup_borough` and `dropoff_borough`: `borough_id`, `borough_name`, `trips`, `trips_share`. `pickup_service_zone` and `dropoff_service_zone`: `service_zone_id`, `service_zone_name`, `trips`, `trips_share` | Role | The boroughs Unknown and N/A hold only zones 264 and 265. `(missing)` and `(unrecognized)` groups when the file returns them. `trips_share` divides by all trips of the role and level |
| K06 | [`bq03_zone_trips.sql`](../exo3_sql_olap/queries/bq03_zone_trips.sql) | The zone rows whose `is_geographic` is false, and the rows labeled `(missing)` or `(unrecognized)`, which exist only for keys with trips: `location_id`, `zone_name`, `trips`, `trips_share` | Role | Not geographic, kept out of maps. A group without trips has no row, not a returned 0 |
| K07 | [`bq04_zone_borough_flows.sql`](../exo3_sql_olap/queries/bq04_zone_borough_flows.sql) | `zone_flow`: `pu_location_id`, `pu_zone_name`, `do_location_id`, `do_zone_name`, `is_geographic`, `trips`, `trip_distance_mean`, `trip_distance_coverage`, `above_review_marker_trips`, `total_amount_mean`, `total_amount_coverage` | Number of rows shown, in the order of the file | Coverage beside each mean. Flows with zone 264 or 265 marked, without a mean distance |
| K08 | [`bq04_zone_borough_flows.sql`](../exo3_sql_olap/queries/bq04_zone_borough_flows.sql) | `borough_flow`: `pu_borough_id`, `pu_borough_name`, `do_borough_id`, `do_borough_name`, `is_geographic`, and the measures of K07 | None | The boroughs Unknown and N/A apart. Coverage beside each mean |
| K09 | [`bq05_airport_trips.sql`](../exo3_sql_olap/queries/bq05_airport_trips.sql) | `airport_role`: `location_id`, `zone_name`, `role`, `trips`, `airport_fee_sum`, `airport_fee_coverage`, `airport_fee_incomplete`, `total_amount_mean`, `total_amount_coverage`. `total`: the same measures, with a NULL `role` | Role, for the `airport_role` rows only | Each fee sum labeled incomplete when `airport_fee_incomplete`, with its coverage. Pickup and drop-off rows overlap and are never added. The `total` row counts each of the 945,874 eligible trips once, has no role, and stays visible whatever the role filter. It is never the sum of the role rows: their 986,817 trips are 945,874 plus the 40,943 trips with an airport at both ends |
| K10 | [`bq05_airport_trips.sql`](../exo3_sql_olap/queries/bq05_airport_trips.sql) | `airport_role_ratecode`: `location_id`, `zone_name`, `role`, `ratecode_id`, `ratecode_name`, `trips` | Role | `(missing)` and `(unrecognized)` rate codes apart |
| K11 | [`bq06_amount_components.sql`](../exo3_sql_olap/queries/bq06_amount_components.sql) | `month`: `year_month`, `trips`, and `<amount>_sum`, `<amount>_coverage`, `<amount>_incomplete` for the ten amounts. `without_date_key`: `trips` only, the other columns NULL | Pickup month | `total_amount` excludes cash tips and is not the sum of the components. Incomplete sums labeled with their coverage. The trips without a date key are counted beside the bars, without amounts |
| K12 | [`bq06_amount_components.sql`](../exo3_sql_olap/queries/bq06_amount_components.sql) | `pickup_hour`: `pickup_hour`, `trips`, and the amount columns of K11. `without_pickup_hour`: `trips` only, the other columns NULL. `pickup_borough`: `borough_id`, `borough_name`, `trips`, and the same amount columns | Pickup borough | The label of K11 |
| K13 | [`bq07_payment_types.sql`](../exo3_sql_olap/queries/bq07_payment_types.sql) | `payment_type`: `payment_type`, `payment_type_name`, `trips`, `trips_share`, `total_amount_sum`, `total_amount_coverage`, `total_amount_incomplete` | Payment type | Flex Fare (0) and Unknown (5) are documented codes. `(missing)` and `(unrecognized)` apart |
| K14 | [`bq07_payment_types.sql`](../exo3_sql_olap/queries/bq07_payment_types.sql) | `payment_type_month`: `payment_type`, `payment_type_name`, `year_month`, `trips`, `trips_share`. `without_date_key`: `trips` | Pickup month, payment type | `trips_share` divides by the trips of the same month over every payment type. A payment type filter keeps the shares as returned and never renormalizes them, so the stack of a month reaches 1 only when every payment type with trips in that month is selected. Trips without a date key beside the bars |
| K15 | [`bq08_card_tips.sql`](../exo3_sql_olap/queries/bq08_card_tips.sql) | `pickup_hour`: `pickup_hour`, `card_trips`, `usable_trips`, `tip_rate_coverage`, `tip_rate`, `tipped_share`. `without_pickup_hour`: `card_trips` only, the other columns NULL. `pickup_borough`: `borough_id`, `borough_name`, and the measures of `pickup_hour` | Pickup borough | Card trips only. A ratio of sums, not a mean of rates. `tip_rate_coverage` beside each tip rate. `tipped_share` is a share of the usable trips |
| K16 | [`bq09_vendors.sql`](../exo3_sql_olap/queries/bq09_vendors.sql) | `vendor`: `vendor_id`, `vendor_name`, `trips`, `total_amount_sum`, `total_amount_coverage`, `total_amount_incomplete`, `store_and_fwd_flag_coverage`, `flagged_trips`. `vendor_store_and_fwd`: `vendor_id`, `vendor_name`, `store_and_fwd_flag`, `store_and_fwd_name`, `trips` | Vendor | `store_and_fwd_flag` is missing on Flex Fare trips and shows its coverage. `(missing)` and `(unrecognized)` apart. A vendor and store-and-forward value without trips has no row |
| K17 | [`bq09_vendors.sql`](../exo3_sql_olap/queries/bq09_vendors.sql) | `vendor_month`: `vendor_id`, `vendor_name`, `year_month`, `trips`. `without_date_key`: `trips` | Pickup month, vendor | Trips without a date key beside the bars |
| K18 | [`bq10_rate_codes.sql`](../exo3_sql_olap/queries/bq10_rate_codes.sql) | `ratecode_id`, `ratecode_name`, `trips`, `fare_amount_mean`, `fare_amount_coverage`, `trip_distance_mean`, `trip_distance_coverage`, `above_review_marker_trips` | Rate code | Code 99 apart from `(missing)`. Means include zeros and distances above the review marker |
| K19 | [`bq11_trip_distributions.sql`](../exo3_sql_olap/queries/bq11_trip_distributions.sql) | `month` and `pickup_borough`: `year_month`, `borough_id`, `borough_name`, `trips`, `<field>_mean`, `<field>_median`, `<field>_p90`, `<field>_coverage`, `<field>_zero_trips` for `trip_distance` and `trip_duration_seconds`, `speed_mph_mean`, `speed_mph_median`, `speed_mph_coverage`, `fare_per_mile`, `fare_per_mile_coverage`, `passenger_count_mean`, `passenger_count_coverage`, `passenger_count_zero_trips`, `passenger_count_null_trips`, `above_review_marker_trips`. `without_date_key`: `trips` only, the other columns NULL | Pickup month, pickup borough | Means include zeros and show their count. Median and 90th percentile beside the means of `trip_distance` and `trip_duration_seconds`, the median alone beside the mean speed, and no percentile for `passenger_count`. Fare per mile is a ratio of sums, with its coverage. Coverage of each measure |
| K20 | [`bq12_file_quality.sql`](../exo3_sql_olap/queries/bq12_file_quality.sql) | `source_month`: `source_month`, `trips`, `flagged_trips`, `pickup_without_date_key_trips`. `source_month_flag`: `source_month`, `quality_flag`, `flag_occurrences` | Source file | Grouped by source file, not by pickup month. Accepted trips only. A flag without occurrence in a file has no row, which the table shows as 0 occurrences |
| K21 | [`bq12_file_quality.sql`](../exo3_sql_olap/queries/bq12_file_quality.sql) | `source_month_payment_type`: `source_month`, `payment_type`, `payment_type_name`, `trips`, and `<field>_coverage` for each field that may be NULL | Source file, payment type | Incomplete below a coverage of 1, read from the exact value. A payment code without trips in a file has no row. `request_source_coverage` is NULL in 2026-05, whose file has no such column: neither a coverage of 0 nor NULL values |
| K22 | [`bq12_file_quality.sql`](../exo3_sql_olap/queries/bq12_file_quality.sql) | `source_month_request_source`: `source_month`, `request_source`, `trips` | Source file | 2026-05 has no row, because its file has no `request_source` column. In 2026-06 and 2026-07, the row with a NULL `request_source` counts actual NULL values. A code without trips in a file has no row |

### Reference Values

Counts and amounts are exact, amounts in USD. Fractions have four decimals, and means two. A value
equals the returned column of the rows that [Query Rows and Labels](#query-rows-and-labels) gives
for its indicator, unless it is marked derived, with its operation, or measured by the notebook
only. A group that the file does not return has no row and is never written as 0.

| ID | Reference value |
|---|---|
| K01 | 92 days, none without trips, and 11,458,125 trips with a date key, derived as the sum of the `day` rows. Quietest day Monday 2026-05-25 with 78,453 trips, busiest day Thursday 2026-05-14 with 163,437. 68 trips without a date key |
| K02 | 4,090,823 trips in 2026-05, 3,837,239 in 2026-06, and 3,530,063 in 2026-07. 68 trips without a date key |
| K03 | 168 cells, all with trips. Highest Thursday at 18:00, 130,045 trips over 13 days, 10,003.46 per day. Lowest Tuesday at 3:00, 4,095 trips over 13 days, 315.00 per day. Fridays count 14 days and the other weekdays 13. 68 trips without a date key, 0 outside the source months |
| K04 | Pickups: 259 `pickup_zone` rows of geographic zones, the busiest zone 237 with 516,042 trips. The 4 other geographic zones have no trip and no row. Drop-offs: 260 `dropoff_zone` rows of geographic zones, the busiest zone 236 with 462,934 trips, and 3 geographic zones without a row. Derived from these rows in descending order of trips: 17 zones hold half of the pickups of the geographic zones, and 20 zones half of their drop-offs. Each `trips_share` divides by 11,458,193 trips |
| K05 | Borough EWR, zone 1 alone: 1,631 pickups and 22,567 drop-offs. Borough Unknown, zone 264 alone: 12,737 pickups and 12,134 drop-offs. Borough N/A, zone 265 alone: 6,518 pickups and 58,492 drop-offs. Each grouping adds up to 11,458,193 trips, derived as the sum of its rows |
| K06 | Zone 264: 12,737 pickups and 12,134 drop-offs. Zone 265: 6,518 pickups and 58,492 drop-offs. No `(missing)` or `(unrecognized)` row in either role, because every zone key matches a zone |
| K07 | Derived from the `zone_flow` rows: 46,008 flows, 45,268 of them geographic, and 740 flows with zone 264 or 265 holding 80,086 trips. The busiest flow, 237 to 236, has 73,211 trips, a mean `trip_distance` of 1.02 with coverage 1.0000, and 0 trips above the review marker. Derived: the ten busiest flows hold 0.0355 of the trips |
| K08 | Derived from the `zone_flow` rows: 80,086 trips in the flows with zone 264 or 265. EWR to EWR, a `borough_flow` row: 1,527 trips. Derived: all flows add up to 11,458,193 trips |
| K09 | JFK Airport pickups 449,301 trips, `airport_fee` 844,460.25, coverage 0.9981. LaGuardia Airport pickups 295,854 trips, 599,860.00, coverage 0.9933. Newark Airport pickups 1,631 trips, 4.00, coverage 0.9963. Drop-offs: JFK Airport 104,620 trips, 39,791.00, coverage 0.8790. LaGuardia Airport 112,844 trips, 31,858.25, coverage 0.8548. Newark Airport 22,567 trips, 5,640.00, coverage 0.9345. The `total` row, without a role: 945,874 trips, 1,456,003.25, coverage 0.9649. Derived: the six `airport_role` rows add up to 986,817 trips, 40,943 more than the `total` row, the trips with an airport at both ends. Every fee sum is incomplete |
| K10 | JFK Airport pickups: 212,926 with rate code 1, 203,575 with code 2, and 867 `(missing)`. LaGuardia Airport pickups: 273,940 with code 1. Newark Airport drop-offs: 15,316 with code 3 |
| K11 | `month` rows, `total_amount_sum`: 124,709,160.83 in 2026-05, 117,093,650.68 in 2026-06, and 106,054,738.04 in 2026-07. The `without_date_key` row returns 68 trips and no amount. Derived: 2,283.56 over these 68 trips, the sum over all trips minus the sums of the three months. Over all trips, derived as the sum of `<amount>_sum` over the `pickup_hour` rows: `fare_amount` 244,759,031.55, `total_amount` 347,859,833.11, `congestion_surcharge` 19,216,937.15, and `airport_fee` 1,498,180.00. Only the notebook measures the coverage over all trips: 0.7435 for `congestion_surcharge` and `airport_fee`, both incomplete, and 1.0000 for the eight other amounts |
| K12 | Derived: `total_amount_sum` adds up to 347,859,833.11 over the 24 `pickup_hour` rows, and to the same over the `pickup_borough` rows. The `without_pickup_hour` row returns 0 trips |
| K13 | 0 Flex Fare: 2,938,598 trips, share 0.2565, 94,767,851.47. 1 Credit card: 7,342,917, 0.6408, 224,288,579.50. 2 Cash: 1,076,359, 0.0939, 27,977,805.44. 3 No charge: 34,082, 0.0030, 488,058.16. 4 Dispute: 66,235, 0.0058, 337,538.54. 5 Unknown: 2, 0.0000, 0.00. No `(missing)` or `(unrecognized)` row. Each sum has coverage 1.0000 |
| K14 | Flex Fare share 0.2335 in 2026-05, 0.2641 in 2026-06, and 0.2747 in 2026-07. Credit card share 0.6668, 0.6340, and 0.6182 |
| K15 | Derived as sums over the 24 `pickup_hour` rows: 7,342,917 `card_trips` and 7,341,148 `usable_trips`, so a coverage of 0.9998. Only the notebook measures 0 card trips with a NULL `tip_amount` and 1,769 with a `fare_amount` at most 0. `pickup_hour` rows, `card_trips`: fewest at hour 4, 34,913, and most at hour 18, 532,518. The `without_pickup_hour` row returns 0 card trips |
| K16 | Vendor 1: 2,014,294 trips, 57,788,028.09, `store_and_fwd_flag` coverage 0.8372, 0 flagged trips. Vendor 2: 9,276,780, 285,400,527.03, 0.7212, 270. Vendor 6: 23,805, 752,642.26, 0.0000, 1. Vendor 7: 143,314, 3,918,635.73, 1.0000, 0. Store-and-forward values Y, N, and `(missing)`: vendor 1 8,989, 1,677,314, and 327,991. Vendor 2 6,813, 6,683,165, and 2,586,802. Vendor 6 no Y or N row, and 23,805 `(missing)`. Vendor 7 432 and 142,882, and no `(missing)` row |
| K17 | Vendor 1: 805,221, 613,145, and 595,928 trips in 2026-05, 2026-06, and 2026-07. Vendor 2: 3,226,209, 3,165,894, and 2,884,609. Vendor 6: 7,643, 8,676, and 7,486. Vendor 7: 51,750, 49,524, and 42,040 |
| K18 | Code 1: 7,881,389 trips, mean `fare_amount` 16.70, mean `trip_distance` 2.60. Code 2: 274,121, 68.29, 17.16. Code 3: 35,304, 71.55, 12.55. Code 4: 26,370, 111.95, 21.17. Code 5: 106,665, 72.39, 4.65. Code 6: 3, 4.66, 0.00. Code 99: 195,743, 30.34, 7.09. `(missing)`: 2,938,598, 25.63, 10.79. Each coverage 1.0000. 192 trips above the review marker, derived as the sum of the rows, 183 of them in the `(missing)` row |
| K19 | `month` rows, `trip_distance_mean`, `trip_distance_median`, and `trip_distance_zero_trips`: 4.95, 1.87, and 113,031 in 2026-05. 5.20, 1.82, and 128,104 in 2026-06. 5.55, 1.90, and 128,322 in 2026-07. `speed_mph_mean` and `speed_mph_median`: 16.15 and 8.80, 18.17 and 8.95, and 19.54 and 9.32. Over all trips, as the [handoffs](dimensional-model.md#handoffs) of the dimensional model record, the mean speed is 17.87 and the median 9.00. The file returns speed per month and per borough only. The mean is derived from the `pickup_borough` rows: the sum of `speed_mph_mean` times `speed_mph_coverage` times `trips`, divided by the sum of `speed_mph_coverage` times `trips`. Only the notebook measures the median, which the rows cannot combine. Only the notebook measures the 11,088,734 trips that fare per mile uses: the file returns `fare_per_mile_coverage`, their fraction in each row |
| K20 | Flagged trips 78, 85, and 108 in 2026-05, 2026-06, and 2026-07. Trips with a pickup but no date key 13, 16, and 39. `above_review_marker:trip_distance` 64, 67, and 61. `dropoff_before_pickup` no row in 2026-05, then 1 and 1. `pickup_outside_source_month` 14, 17, and 46 |
| K21 | Payment code 0: coverage 0.0000 of `passenger_count`, `RatecodeID`, `store_and_fwd_flag`, `congestion_surcharge`, and `airport_fee` in each file, and 1.0000 for codes 1 to 4 in each file and for code 5, whose 2 trips are in 2026-06. Code 5 has no row in 2026-05 and 2026-07. `request_source_coverage` in 2026-06 and 2026-07: 0.9997 and 0.9997 for code 0, and 0.0000 for codes 1 to 4 and for code 5 in 2026-06. It is NULL in every row of 2026-05, whose file has no `request_source` column. Only the notebook measures the 2 NULL values of `trip_duration_seconds`, as many as the trips flagged `dropoff_before_pickup`. They lie in the rows of code 0 of 2026-06 and 2026-07, whose `trip_duration_seconds_coverage` is below 1 although it rounds to 1.0000 |
| K22 | `source_month_request_source` rows, 2026-06 and 2026-07: `A` 76,711 and 223,309. `CC` 664 and 642. `EH0004` 8,107 and 6,409. `EH0010` no row in 2026-06, and 9 in 2026-07. `HV0003` 927,698 and 739,048. NULL, counting actual NULL values: 2,824,068 and 2,560,692. 2026-05 has no row, because its file, of schema variant A, has no `request_source` column: neither a count of NULL values nor a coverage of 0 |

## Global Filters

The query files take no parameter. A global filter of M5.3 selects rows of their results and never
recomputes a measure, so shares, means, percentiles, and rates are shown as the files return them.
An indicator whose rows lack the column of a filter is not filtered and says so. The role filter
keeps the `total` row of K09, which has no role. The payment type filter keeps the shares of K14
as returned, so the stack of a month reaches 1 only when every payment type with trips in that
month is selected.

| Filter | Column | Indicators |
|---|---|---|
| Pickup month | `year_month` | K01, K02, K11, K14, K17, and the month rows of K19 |
| Source file | `source_month` | K20, K21, K22. A source file is not a pickup month |
| Pickup borough | `borough_name` | The borough rows of K12, K15, and K19 |
| Role | `grouping` of `bq03_zone_trips.sql`, `role` of `bq05_airport_trips.sql` | K04, K05, K06, K10, and the `airport_role` rows of K09. The `total` row of K09 stays visible |
| Payment type | `payment_type` | K13, K14, K21. The shares of K14 stay as returned |
| Vendor | `vendor_id` | K16, K17 |
| Rate code | `ratecode_id` | K18 |

## Rejected Indicators

| Candidate | Reason |
|---|---|
| Mean of per-trip tip rates | BQ8 defines the tip rate as a ratio of sums over usable card trips, and a mean of rates gives every trip the same weight whatever its fare. |
| Tip rate of cash trips or of all trips | `tip_amount` excludes cash tips, so only card trips measure tipping. |
| One tip rate over all hours | `bq08_card_tips.sql` returns rates per hour and per borough only, and rates do not add up across rows. |
| Trips per `source_month` as activity | Activity follows the pickup timestamp. `source_month` groups file quality only, in K20 to K22. |
| `total_amount` rebuilt from its components, or components stacked into it | The total is never rebuilt. On 1,567,778 trips, the nine components do not add up to `total_amount`. |
| Pickup and drop-off airport rows added together | A trip between two airports counts in both roles, so the rows overlap. |
| Zones 264 and 265 on a map, or distances to them | They are not geographic. K06 shows them apart. |
| Trips per zone and day, or amounts per day | No query file groups zones or amounts by day. |
| Weekly series, or comparisons with other years | No query file groups by week, and the study covers three months of 2026. |
| Distribution of fares or totals per trip | No query file returns values per trip. BQ11 summarizes distance, duration, speed, and passengers. |
| Fare or total by passenger count | No query file returns it, and fare estimates belong to the prediction tasks of M6. |
| Speed or fare per mile by hour or by zone | `bq11_trip_distributions.sql` returns them per pickup month and per pickup borough only. |

## Open Points for M5.3

- **Zone geometry.** The map of K04 needs the boundary of each geographic zone. The references of
  [D10](architecture.md#decisions) hold the dictionary and the zone lookup, without geometry. M5.3
  chooses a source of zone boundaries, or shows K04 as bars of the zones ranked by trips.
  Resolved by M5.3: K04 shows bars of the geographic zones ranked by trips ([D21](architecture.md#decisions)).
- **Indicators outside a filter.** M5.3 decides how an indicator that a global filter does not
  reach shows it, for example with a label or a disabled control.
  Resolved by M5.3: each indicator states in a note which filters reach it ([D22](architecture.md#decisions)).
- **Values without a reference here.** The notebook does not profile `total_amount` or
  `fare_amount` against pickup time, zones, or passenger count, and it does not read the zone
  lookup. The mean `total_amount` of K07 to K09, the amounts per hour and per borough of K12, the
  tip rates of K15, and the borough rows of K05, K08, K12, K15, and K19 have no reference value
  apart from the totals above. M5.3 compares only returned values directly: the reference values
  that equal a returned column, and the
  [expected results](../exo3_sql_olap/README.md#expected-results) of M4.4. A derived value is
  checked through the operation that it states. A value that only the notebook measures is not
  compared with a query row.
  Resolved by M5.3: the live tests compare only returned and derived values ([D23](architecture.md#decisions)).
- **Query files.** The links, groupings, and output columns above match the merged M4.4 query
  files on 15 December 2026. M5.3 starts after M5.2 is complete, and checks them again then.
  Resolved by M5.3: checked again on 15 December 2026 by the tests and by each read ([D23](architecture.md#decisions)).

## What M5.1 Does Not Decide

- The dashboard tool, its PostgreSQL connection, and the check of each month before a query, which
  belong to M5.2.
- The layout, colors, chart library, interactions, and screenshots of the dashboard, which belong
  to M5.3.
- Any SQL. The queries, their output columns, and their expected results belong to M4.4.
- Any prediction choice, such as the target, the inputs, or the eligible trips, which belong to
  M6.1.
- The meaning of the `request_source` codes. K22 shows them as published.

## Verification

Measured on 15 December 2026 on macOS 27.2.1, with CPython 3.14.7, UV 0.12.17, Marimo 0.24.2,
PyArrow 26.0.1, and RustFS 1.0.0-rc.6 from the image `rustfs/rustfs:latest`, started with
`docker compose up -d rustfs`. UV ran as `uvx --from uv==0.12.17 uv`, as the
[Python toolchain guide](python-toolchain.md) describes. The commands ran from `exo4_dashboard/`:

```bash
uv sync --locked
uv run --locked pytest
uv run --locked flake8 .
uv run --locked marimo check notebooks/cleaned_exploration.py notebooks/toolchain_smoke.py
uv run --locked marimo export html notebooks/cleaned_exploration.py -o build/cleaned_exploration.html
```

`pytest` passed 68 tests on local files and without network: 63 of the reader, 3 of the
notebook, and 2 of the toolchain. `flake8` and `marimo check` reported nothing. The export
certified and read the three months and ran every cell, and the 56 checks of the profiles passed.
Measured with `/usr/bin/time -l`, it ended with exit status 0 after 16.14 seconds, with a maximum
resident set size of 1.55 GB. With `S3_BUCKET` set to a bucket that does not exist, the first
certification raised `FileNotFoundError`, no later cell ran, and the export ended with exit
status 1. A reconciliation difference raises one `ValueError` that lists every difference, and no
profile runs: `tests/test_cleaned_exploration.py` checks this on local files.

The 32 reconciliation checks passed. Each value read from the cleaned months equals its source.

| Measure | Source | 2026-05 | 2026-06 | 2026-07 | Total |
|---|---|---:|---:|---:|---:|
| Rows | Contract, measured baseline | 4,090,836 | 3,837,248 | 3,530,109 | 11,458,193 |
| Rows, against `rows.accepted` | Publication receipt | 4,090,836 | 3,837,248 | 3,530,109 | 11,458,193 |
| Rows, against `cleaned.rows` | Publication receipt | 4,090,836 | 3,837,248 | 3,530,109 | 11,458,193 |
| Type of `total_amount` | Contract, published row | decimal128(12, 2) | decimal128(12, 2) | decimal128(12, 2) | - |
| Flex Fare trips, `payment_type` 0 | Contract, measured baseline | 955,371 | 1,013,500 | 969,727 | 2,938,598 |
| Flex Fare trips with the five NULLs | Contract, measured baseline | 955,371 | 1,013,500 | 969,727 | 2,938,598 |
| Trips without a pickup | Dimensional model | 0 | 0 | 0 | 0 |
| Pickup outside the file month | Contract, measured baseline | 14 | 17 | 46 | 77 |
| `trip_distance` = 0 | Contract, measured baseline | 113,031 | 128,106 | 128,322 | 369,459 |
| `trip_distance` above 1,000 miles | Contract, measured baseline | 64 | 67 | 61 | 192 |
| `passenger_count` = 0 | Contract, measured baseline | 12,533 | 10,416 | 8,602 | 31,551 |
| Negative `total_amount` | Contract, measured baseline | 14,877 | 14,312 | 14,699 | 43,888 |
| NULL `total_amount` | Contract, measured baseline | 0 | 0 | 0 | 0 |
| Pickup zone 264 | Contract, measured baseline | 4,734 | 4,175 | 3,828 | 12,737 |
| Pickup zone 265 | Contract, measured baseline | 1,752 | 2,394 | 2,372 | 6,518 |
| `dropoff_before_pickup` | Warehouse load, M4.3 | 0 | 1 | 1 | 2 |
| `pickup_outside_source_month` | Warehouse load, M4.3 | 14 | 17 | 46 | 77 |
| `above_review_marker:trip_distance` | Warehouse load, M4.3 | 64 | 67 | 61 | 192 |
| Marker on a distance above 1,000 miles | Contract, quality flags | 64 | 67 | 61 | 192 |
| Other flag identifiers | Contract, measured baseline | 0 | 0 | 0 | 0 |
| Flag occurrences | Warehouse load, M4.3 | 78 | 85 | 108 | 271 |
| Flagged trips | Warehouse load, M4.3 | 78 | 85 | 108 | 271 |
| Sum of `total_amount`, USD | Warehouse load, M4.3 | 124,709,721.43 | 117,093,902.13 | 106,056,209.55 | 347,859,833.11 |
| Pickups outside 1 May to 31 July 2026 | Dimensional model | 13 | 16 | 39 | 68 |
| Their `total_amount`, USD | BQ1 and BQ6 results, M4.4 | - | - | - | 2,283.56 |
| Pickups from 1 May to 31 July 2026 | Dimensional model | - | - | - | 11,458,125 |
| Trips with a pickup in 2026-05 | BQ1 and BQ6 results, M4.4 | - | - | - | 4,090,823 |
| Trips with a pickup in 2026-06 | BQ1 and BQ6 results, M4.4 | - | - | - | 3,837,239 |
| Trips with a pickup in 2026-07 | BQ1 and BQ6 results, M4.4 | - | - | - | 3,530,063 |
| `total_amount` with a pickup in 2026-05, USD | BQ1 and BQ6 results, M4.4 | - | - | - | 124,709,160.83 |
| `total_amount` with a pickup in 2026-06, USD | BQ1 and BQ6 results, M4.4 | - | - | - | 117,093,650.68 |
| `total_amount` with a pickup in 2026-07, USD | BQ1 and BQ6 results, M4.4 | - | - | - | 106,054,738.04 |
