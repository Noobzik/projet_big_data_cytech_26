"""Exo 4 EDA of the warehouse (run: uv run marimo edit notebooks/EX4_EDA_Notebook_Marimo.py)."""

import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium", app_title="NYC Yellow Taxi · Warehouse EDA")


@app.cell
def _():
    import os

    import marimo as mo
    import pandas as pd
    import plotly.express as px
    import plotly.graph_objects as go
    from dotenv import load_dotenv
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import URL

    BLUE = "#257de0"
    return BLUE, URL, create_engine, go, load_dotenv, mo, os, pd, px, text


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    # NYC Yellow Taxi · Warehouse EDA

    Exploratory analysis of the PostgreSQL Data Warehouse loaded by exo 2
    (`fact_trip` + the snowflake dimensions of exo 3). It answers three questions
    before building the dashboard (`app.py`):

    1. **What is in the warehouse?** Volumes, months covered, completeness.
    2. **How clean is it?** Values that passed the exo 2 contract but are still unusual.
    3. **What drives the amount paid?** Distributions and correlations, also useful for exo 5.

    Aggregations run in PostgreSQL; distributions use a random sample of trips.
    """)
    return


@app.cell
def _(URL, create_engine, load_dotenv, os):
    load_dotenv()
    engine = create_engine(URL.create(
        "postgresql+psycopg",
        username=os.getenv("POSTGRES_USER", "postgres"),
        password=os.getenv("POSTGRES_PASSWORD", "postgres"),
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        database=os.getenv("POSTGRES_DB", "nyc_dwh"),
    ))
    return (engine,)


@app.cell
def _(engine, pd, text):
    def query(sql, **params):
        with engine.connect() as connection:
            return pd.read_sql(text(sql), connection, params=params)
    return (query,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 1. What is in the warehouse?
    """)
    return


@app.cell
def _(query):
    table_sizes = query("""
        SELECT 'fact_trip' AS "table", COUNT(*) AS "rows" FROM fact_trip
        UNION ALL SELECT 'dim_zone', COUNT(*) FROM dim_zone
        UNION ALL SELECT 'dim_borough', COUNT(*) FROM dim_borough
        UNION ALL SELECT 'dim_service_zone', COUNT(*) FROM dim_service_zone
        UNION ALL SELECT 'dim_vendor', COUNT(*) FROM dim_vendor
        UNION ALL SELECT 'dim_rate_code', COUNT(*) FROM dim_rate_code
        UNION ALL SELECT 'dim_payment_type', COUNT(*) FROM dim_payment_type""")
    table_sizes
    return


@app.cell
def _(query):
    months = query("""
        SELECT DATE_TRUNC('month', pickup_datetime)::date AS month,
               COUNT(*) AS trips,
               ROUND(AVG(total_amount), 2) AS avg_total,
               ROUND(AVG(trip_distance), 2) AS avg_distance
        FROM fact_trip GROUP BY 1 ORDER BY 1""")
    months
    return (months,)


@app.cell(hide_code=True)
def _(mo, months):
    mo.md(f"""
    **{len(months)} month(s)** loaded, **{months['trips'].sum():,} trips** in total.
    Each month is replaced as a whole by exo 2, so a month never appears twice.
    """)
    return


@app.cell
def _(query):
    completeness = query("""
        SELECT COUNT(*)                                        AS trips,
               COUNT(*) - COUNT(rate_code_id)                  AS rate_code_null,
               COUNT(*) - COUNT(passenger_count)               AS passenger_count_null,
               COUNT(*) - COUNT(store_and_fwd_flag)            AS store_and_fwd_flag_null,
               COUNT(*) - COUNT(congestion_surcharge)          AS congestion_surcharge_null,
               COUNT(*) - COUNT(airport_fee)                   AS airport_fee_null,
               COUNT(*) - COUNT(cbd_congestion_fee)            AS cbd_congestion_fee_null,
               COUNT(*) FILTER (WHERE payment_type_id = 0)     AS flex_fare_trips
        FROM fact_trip""").T.rename(columns={0: "count"})
    completeness["% of trips"] = (100 * completeness["count"]
                                  / completeness.loc["trips", "count"]).round(2)
    completeness
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    Missing passenger counts line up with **Flex Fare** trips (payment type 0): the TLC
    leaves the passenger count empty for them. Exo 2 keeps these trips (about a third of
    the data) and sets their rate code to 99 *Unknown*. The dashboard shows them as
    *Not recorded* instead of mixing them with real counts.
    """)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 2. How clean is it?

    Every row passed the exo 2 contract (known codes, positive distance, no negative
    amount, dropoff after pickup). Some values are still unusual and need care in averages.
    """)
    return


@app.cell
def _(query):
    anomalies = query("""
        WITH t AS (
            SELECT *, EXTRACT(EPOCH FROM dropoff_datetime - pickup_datetime) AS seconds
            FROM fact_trip)
        SELECT COUNT(*) FILTER (WHERE seconds < 60)                  AS "duration under 1 min",
               COUNT(*) FILTER (WHERE seconds > 14400)               AS "duration over 4 h",
               COUNT(*) FILTER (WHERE seconds >= 60
                                AND trip_distance / (seconds / 3600) > 80) AS "speed over 80 mph",
               COUNT(*) FILTER (WHERE trip_distance > 100)           AS "distance over 100 mi",
               COUNT(*) FILTER (WHERE fare_amount = 0)               AS "fare = 0",
               COUNT(*) FILTER (WHERE total_amount > 500)            AS "total over 500 $",
               COUNT(*) FILTER (WHERE tip_amount > fare_amount)      AS "tip larger than the fare",
               COUNT(*) FILTER (WHERE passenger_count = 0)           AS "0 passenger recorded",
               COUNT(*) FILTER (WHERE pu_zone_id IN (264, 265)
                                OR do_zone_id IN (264, 265))         AS "zone 264/265 (unknown)",
               COUNT(*)                                              AS all_trips
        FROM t""").T.rename(columns={0: "trips"})
    all_trips = max(1, anomalies.loc["all_trips", "trips"])
    anomalies = anomalies.drop(index="all_trips").rename_axis("check")
    anomalies["per 10,000 trips"] = (anomalies["trips"] / all_trips * 10_000).round(1)
    anomalies
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    These rows are rare but extreme: one "trip" of hundreds of thousands of miles, or of
    20 hours, weighs as much as thousands of normal ones in an average. The dashboard
    therefore computes **distance, duration and speed averages on realistic trips only**
    (up to 100 mi, 1 minute to 4 hours, up to 80 mph). Nothing is deleted: every trip stays
    in the warehouse and in every count and amount. The histograms group the long tail in
    a last bin (30+ mi, 90+ min) instead of stretching the axis.
    """)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 3. What drives the amount paid?

    Distributions on a random sample of trips (`TABLESAMPLE SYSTEM`, repeatable seed).
    """)
    return


@app.cell
def _(mo):
    sample_percent = mo.ui.slider(0.5, 10, step=0.5, value=2, label="Sample (% of trips)",
                                  show_value=True)
    sample_percent
    return (sample_percent,)


@app.cell
def _(query, sample_percent):
    sample = query(f"""
        SELECT f.trip_distance::float8 AS trip_distance,
               EXTRACT(EPOCH FROM f.dropoff_datetime - f.pickup_datetime) / 60 AS duration_min,
               f.passenger_count, f.fare_amount::float8 AS fare_amount,
               f.tip_amount::float8 AS tip_amount, f.tolls_amount::float8 AS tolls_amount,
               f.total_amount::float8 AS total_amount,
               EXTRACT(HOUR FROM f.pickup_datetime)::int AS pickup_hour,
               EXTRACT(ISODOW FROM f.pickup_datetime)::int AS pickup_weekday,
               p.payment_type_name AS payment_type, r.rate_code_name AS rate_code,
               s.service_zone_name AS pickup_service_zone
        FROM fact_trip f TABLESAMPLE SYSTEM ({float(sample_percent.value)}) REPEATABLE (42)
        JOIN dim_payment_type p USING (payment_type_id)
        LEFT JOIN dim_rate_code r ON r.rate_code_id = f.rate_code_id
        JOIN dim_zone z ON z.zone_id = f.pu_zone_id
        JOIN dim_service_zone s ON s.service_zone_id = z.service_zone_id
        LIMIT 300000""")
    sample.describe().round(2)
    return (sample,)


@app.cell
def _(mo, sample):
    numeric_columns = [c for c in sample.select_dtypes("number").columns]
    column = mo.ui.dropdown(numeric_columns, value="total_amount", label="Distribution of")
    column
    return (column,)


@app.cell
def _(BLUE, column, px, sample):
    _values = sample[column.value].dropna()
    _clipped = _values[_values.between(_values.quantile(0.005), _values.quantile(0.995))]
    _figure = px.histogram(_clipped, nbins=60, color_discrete_sequence=[BLUE],
                           labels={"value": column.value}, template="plotly_white")
    _figure.update_layout(showlegend=False, bargap=0.05, yaxis_title="trips",
                          title=f"{column.value} (0.5% tails left out)")
    _figure
    return


@app.cell
def _(BLUE, px, sample):
    _points = sample[(sample["trip_distance"] < 40) & (sample["fare_amount"] < 200)]
    _points = _points.sample(min(len(_points), 20_000), random_state=42)
    _figure = px.scatter(_points, x="trip_distance", y="fare_amount", opacity=0.25,
                         color_discrete_sequence=[BLUE], template="plotly_white",
                         labels={"trip_distance": "Distance (mi)", "fare_amount": "Fare ($)"},
                         title="Fare grows with distance; flat lines are fixed-fare rate codes")
    _figure.update_traces(marker=dict(size=4))
    _figure
    return


@app.cell
def _(go, sample):
    #Realistic trips only, as in the dashboard: one absurd trip would distort Pearson.
    _speed = sample["trip_distance"] / (sample["duration_min"] / 60)
    _realistic = sample[(sample["trip_distance"] <= 100)
                        & sample["duration_min"].between(1, 240) & (_speed <= 80)]
    _numeric = _realistic.select_dtypes("number")
    correlations = _numeric.corr().round(2)
    _figure = go.Figure(go.Heatmap(
        z=correlations.to_numpy(), x=correlations.columns, y=correlations.index,
        zmin=-1, zmax=1, xgap=2, ygap=2, text=correlations.to_numpy(),
        texttemplate="%{text:.2f}",
        colorscale=[[0, "#ec4647"], [0.5, "#efefef"], [1, "#1757ac"]]))
    _figure.update_layout(title=f"Correlations (Pearson) · {len(_realistic):,} realistic trips",
                          template="plotly_white", height=520)
    _figure.update_yaxes(autorange="reversed")
    _figure
    return (correlations,)


@app.cell(hide_code=True)
def _(correlations, mo):
    _target = correlations["total_amount"].drop("total_amount").sort_values(ascending=False)
    mo.md(
        "**Correlation with `total_amount`** (useful for the exo 5 model):\n\n"
        + "\n".join(f"- `{name}`: {value:+.2f}" for name, value in _target.items()))
    return


@app.cell
def _(sample):
    tips = (sample.groupby("payment_type")
            .agg(trips=("tip_amount", "size"),
                 share_with_tip=("tip_amount", lambda s: round(100 * (s > 0).mean(), 1)),
                 avg_tip=("tip_amount", "mean"))
            .round(2).sort_values("trips", ascending=False))
    tips
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    Tips are (almost) only recorded on **credit-card** trips: cash tips are not in the
    data. The dashboard's tip rate is therefore computed on card trips only, otherwise it
    would mostly measure the share of cash payments.

    ## What goes into the dashboard

    | Finding | Dashboard choice |
    |---|---|
    | Strong hourly and weekly cycles | weekday × hour heatmap, daily trend |
    | Short Manhattan hops; airports rare but costly | borough flows, top zones, airport KPIs |
    | A few impossible trips distort averages | distance, duration, speed on realistic trips |
    | Cash tips not recorded | tip rate on card trips only |
    | Flex Fare trips have no passenger count | *Not recorded* bar, not mixed with real counts |
    | The amount paid is mostly fare + fixed surcharges | revenue breakdown per component |
    """)
    return


if __name__ == "__main__":
    app.run()
