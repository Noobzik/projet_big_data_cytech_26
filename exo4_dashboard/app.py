from __future__ import annotations

import os
import json
import math
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.express as px
import psycopg
import streamlit as st


TEAL = "#0b7285"
CORAL = "#d65a3a"
NAVY = "#102336"
INK = "#172334"
MUTED = "#667281"
SURFACE = "#fffdf8"


st.set_page_config(
    page_title="NYC Taxi Observatory",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_resource
def get_connection() -> psycopg.Connection[Any]:
    """Create one read-only dashboard connection per Streamlit process."""
    return psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        dbname=os.getenv("POSTGRES_DB", "nyc_dw"),
        user=os.getenv("POSTGRES_READONLY_USER", "nyc_reader"),
        password=os.getenv("POSTGRES_READONLY_PASSWORD", ""),
        connect_timeout=5,
        application_name="nyc-taxi-dashboard",
        autocommit=True,
    )


@st.cache_data(ttl=60, show_spinner=False)
def read_query(query: str, params: tuple[Any, ...] = ()) -> pd.DataFrame:
    """Return a cacheable, bounded query result."""
    with get_connection().cursor() as cursor:
        cursor.execute(query, params)
        rows = cursor.fetchall()
        columns = [column.name for column in cursor.description]
    return pd.DataFrame(rows, columns=columns)


def query_or_error(
    query: str, params: tuple[Any, ...] = ()
) -> pd.DataFrame | None:
    try:
        return read_query(query, params)
    except psycopg.Error as exc:
        st.error(
            "The warehouse could not answer this view. "
            "Check that PostgreSQL is running and the dashboard role is "
            "configured."
        )
        st.caption(f"Database error: {exc.__class__.__name__}")
        return None


def format_currency(value: Any) -> str:
    if value is None or pd.isna(value):
        return "—"
    return f"${float(value):,.0f}"


def format_number(value: Any, digits: int = 0) -> str:
    if value is None or pd.isna(value):
        return "—"
    return f"{float(value):,.{digits}f}"


def render_empty_state(title: str, message: str) -> None:
    st.markdown(
        f'<div class="empty-state"><div class="empty-state-mark"></div>'
        f'<div><strong>{title}</strong><p>{message}</p></div></div>',
        unsafe_allow_html=True,
    )


st.markdown(
    """
    <style>
    :root {
        --ink: #172334;
        --muted: #667281;
        --line: #dedbd3;
        --surface: #fffdf8;
        --surface-alt: #ebe8df;
        --navy: #102336;
        --navy-soft: #1c354d;
        --teal: #0b7285;
        --teal-soft: #dceef0;
        --coral: #d65a3a;
        --coral-soft: #f7e1d8;
    }
    .stApp { background: #f3f0e9; color: var(--ink); }
    [data-testid="stSidebar"] { background: var(--navy); border-right: 0; }
    [data-testid="stSidebar"] * { color: #edf4f5 !important; }
    [data-testid="stSidebar"] svg {
        color: #b5d7dc !important; fill: currentColor;
    }
    [data-testid="stSidebar"] > div:first-child {
        padding: 2.4rem 1.25rem 1.4rem;
    }
    [data-testid="stSidebar"] .stRadio > label {
        color: #9bb3c1 !important; text-transform: uppercase;
        letter-spacing: .12em; font-size: .68rem; font-weight: 700;
    }
    [data-testid="stSidebar"] .stRadio div[role="radiogroup"] { gap: .35rem; }
    [data-testid="stSidebar"] .stRadio div[role="radiogroup"] label {
        border-radius: 10px; padding: .62rem .75rem;
        transition: background .15s ease;
    }
    [data-testid="stSidebar"] .stRadio div[role="radiogroup"] label:hover {
        background: var(--navy-soft);
    }
    [data-testid="stSidebar"] .stRadio div[role="radiogroup"]
    label:has(input:checked) {
        background: #28506a;
    }
    [data-testid="stSidebar"] hr { border-color: #2c4559; }
    h1, h2, h3 { color: var(--ink); letter-spacing: -0.035em; }
    h1 { font-size: 3rem; line-height: .98; margin: 0; }
    h2 { font-size: 1.22rem; margin-top: 1.8rem; margin-bottom: .7rem; }
    h3 { font-size: 1rem; }
    [data-testid="stMainBlockContainer"] {
        max-width: 1440px; padding-top: 3rem;
    }
    [data-testid="stMetric"] {
        background: var(--surface); border: 1px solid var(--line);
        border-radius: 16px; padding: 1.15rem 1.2rem;
        box-shadow: 0 7px 22px rgba(25, 38, 48, .055);
        min-height: 108px;
    }
    [data-testid="stMetricLabel"] {
        color: var(--muted); font-size: .72rem; font-weight: 750;
        letter-spacing: .08em; text-transform: uppercase;
    }
    [data-testid="stMetricValue"] {
        color: var(--ink); font-size: 1.85rem; font-weight: 760;
        letter-spacing: -.045em;
    }
    .dashboard-note {
        color: var(--muted); max-width: 68ch; line-height: 1.6;
        font-size: 1rem; margin: .8rem 0 1.7rem;
    }
    .dashboard-header {
        display: flex; justify-content: space-between; align-items: flex-end;
        gap: 1.5rem; margin-bottom: 1.7rem;
    }
    .dashboard-kicker {
        color: var(--coral); font-size: .72rem; font-weight: 800;
        letter-spacing: .16em; text-transform: uppercase;
        margin-bottom: .75rem;
    }
    .dashboard-context {
        color: var(--muted); font-size: .8rem; text-align: right;
        line-height: 1.5;
    }
    .status-line {
        display: inline-flex; align-items: center; gap: .45rem;
        background: var(--teal-soft); color: var(--teal);
        border-radius: 999px; padding: .42rem .78rem;
        font-size: .76rem; font-weight: 750;
        letter-spacing: .03em;
    }
    .status-dot {
        width: .5rem; height: .5rem; background: #20856f; border-radius: 50%;
        box-shadow: 0 0 0 4px rgba(32, 133, 111, .12);
    }
    .section-label {
        color: var(--coral); font-size: .68rem; font-weight: 800;
        letter-spacing: .14em; text-transform: uppercase;
        margin: 1.8rem 0 .2rem;
    }
    .empty-state {
        display: flex; gap: 1rem; align-items: flex-start;
        background: var(--surface); border: 1px solid var(--line);
        border-radius: 16px; padding: 1.35rem 1.45rem; margin-top: 1.2rem;
        box-shadow: 0 7px 22px rgba(25, 38, 48, .04);
    }
    .empty-state-mark {
        width: .75rem; height: .75rem; margin-top: .28rem; flex: 0 0 auto;
        background: var(--coral); border-radius: 50%;
        box-shadow: 0 0 0 6px var(--coral-soft);
    }
    .empty-state strong { color: var(--ink); font-size: 1rem; }
    .empty-state p {
        color: var(--muted); margin: .35rem 0 0; line-height: 1.5;
    }
    [data-testid="stDataFrame"] {
        border: 1px solid var(--line); border-radius: 14px; overflow: hidden;
    }
    .js-plotly-plot {
        border: 1px solid var(--line); border-radius: 16px;
        background: var(--surface); padding: .25rem;
        box-shadow: 0 7px 22px rgba(25, 38, 48, .04);
    }
    button:focus-visible, input:focus-visible,
    label:has(input:focus-visible) {
        outline: 3px solid var(--coral); outline-offset: 3px;
    }
    @media (prefers-reduced-motion: reduce) {
        *, *::before, *::after {
            scroll-behavior: auto !important;
            transition-duration: .01ms !important;
            animation-duration: .01ms !important;
            animation-iteration-count: 1 !important;
        }
    }
    section[data-testid="stSidebar"] .stRadio label { padding: .35rem 0; }
    @media (max-width: 800px) {
        [data-testid="stMainBlockContainer"] { padding-top: 1.8rem; }
        .dashboard-header { display: block; }
        .dashboard-context { text-align: left; margin-top: 1rem; }
        h1 { font-size: 2.35rem; }
        [data-testid="stMetricValue"] { font-size: 1.45rem; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


with st.sidebar:
    st.markdown("# NYC\n## TAXI OBSERVATORY")
    st.markdown(
        '<div style="color:#9bb3c1 !important;font-size:.78rem;'
        'line-height:1.5;margin:.7rem 0 1.8rem;">'
        'A living view of the city’s movement, revenue, and data health.'
        '</div>',
        unsafe_allow_html=True,
    )
    view = st.radio(
        "Navigate",
        ["Overview", "Urban toll", "Data quality", "Taxi zones", "Fare quote"],
        label_visibility="collapsed",
    )
    st.divider()
    st.caption("Source: fact_trip + dimensions")
    st.caption("Refresh window: 60 seconds")


st.markdown(
    f'<div class="dashboard-header"><div><div class="dashboard-kicker">'
    f'NYC mobility intelligence</div><h1>{view}</h1></div>'
    f'<div class="dashboard-context">Operational warehouse<br>'
    f'<span class="status-line"><span class="status-dot"></span>'
    f'Read-only dashboard</span></div></div>',
    unsafe_allow_html=True,
)

if view == "Overview":
    st.markdown(
        '<p class="dashboard-note">A concise view of trip volume, revenue, '
        'and '
        'demand rhythm across the loaded NYC taxi period.</p>',
        unsafe_allow_html=True,
    )
    metrics = query_or_error(
        """
        SELECT COUNT(*) AS trips,
               COALESCE(SUM(total_amount), 0) AS revenue,
               AVG(total_amount) AS average_total,
               AVG(trip_distance) AS average_distance,
               SUM(f.tip_amount) FILTER (WHERE p.payment_type_id = 1)
                   / NULLIF(
                       SUM(f.fare_amount) FILTER (WHERE p.payment_type_id = 1),
                       0
                   )
                   AS card_tip_rate
        FROM fact_trip f
        JOIN dim_payment_type p
          ON p.payment_type_key = f.payment_type_key
        """
    )
    if (
        metrics is not None
        and not metrics.empty
        and int(metrics.iloc[0]["trips"]) > 0
    ):
        row = metrics.iloc[0]
        first, second, third, fourth, fifth = st.columns(5)
        first.metric("Trips", format_number(row["trips"]))
        second.metric("Gross total", format_currency(row["revenue"]))
        third.metric("Average total", format_currency(row["average_total"]))
        fourth.metric(
            "Average distance",
            f"{format_number(row['average_distance'], 1)} mi",
        )
        fifth.metric(
            "Card tip rate", f"{100 * float(row['card_tip_rate'] or 0):.1f}%"
        )

        monthly = query_or_error(
            """
            SELECT date_trunc('month', pickup_date)::date AS month,
                   COUNT(*) AS trips,
                   SUM(total_amount) AS revenue
            FROM fact_trip
            GROUP BY 1
            ORDER BY 1
            """
        )
        payment = query_or_error(
            """
            SELECT p.payment_type_name AS payment_type, COUNT(*) AS trips
            FROM fact_trip f
            JOIN dim_payment_type p ON p.payment_type_key = f.payment_type_key
            GROUP BY 1
            ORDER BY trips DESC
            """
        )
        hourly = query_or_error(
            """
            SELECT t.hour_of_day AS hour, COUNT(*) AS trips
            FROM fact_trip f
            JOIN dim_time t ON t.time_key = f.pickup_time
            GROUP BY 1
            ORDER BY 1
            """
        )
        if monthly is not None and not monthly.empty:
            left, right = st.columns([1.55, 1])
            with left:
                st.markdown(
                    '<div class="section-label">Volume trend</div>',
                    unsafe_allow_html=True,
                )
                st.subheader("Monthly activity")
                chart = px.area(
                    monthly,
                    x="month",
                    y="trips",
                    color_discrete_sequence=[TEAL],
                )
                chart.update_layout(
                    template="plotly_white",
                    margin=dict(l=0, r=0, t=10, b=0),
                    height=320,
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    yaxis_title="Trips",
                    xaxis_title=None,
                    font=dict(family="Inter, Arial, sans-serif", color=MUTED),
                    hoverlabel=dict(bgcolor=NAVY, font_color=SURFACE),
                )
                st.plotly_chart(
                    chart,
                    use_container_width=True, theme=None,
                    config={"displayModeBar": False},
                )
            with right:
                st.markdown(
                    '<div class="section-label">Revenue behavior</div>',
                    unsafe_allow_html=True,
                )
                st.subheader("Payment mix")
                if payment is not None and not payment.empty:
                    chart = px.bar(
                        payment,
                        x="trips",
                        y="payment_type",
                        orientation="h",
                        color_discrete_sequence=[CORAL],
                    )
                    chart.update_layout(
                        template="plotly_white",
                        margin=dict(l=0, r=0, t=10, b=0),
                        height=320,
                        paper_bgcolor="rgba(0,0,0,0)",
                        plot_bgcolor="rgba(0,0,0,0)",
                        xaxis_title="Trips",
                        yaxis_title=None,
                        font=dict(
                            family="Inter, Arial, sans-serif", color=MUTED
                        ),
                        hoverlabel=dict(bgcolor=NAVY, font_color=SURFACE),
                    )
                    st.plotly_chart(
                        chart,
                        use_container_width=True, theme=None,
                        config={"displayModeBar": False},
                    )
            st.markdown(
                '<div class="section-label">Demand rhythm</div>',
                unsafe_allow_html=True,
            )
            st.subheader("Demand by pickup hour")
            if hourly is not None and not hourly.empty:
                chart = px.bar(
                    hourly, x="hour", y="trips", color_discrete_sequence=[TEAL]
                )
                chart.update_layout(
                    template="plotly_white",
                    margin=dict(l=0, r=0, t=10, b=0),
                    height=300,
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    xaxis_title="Pickup hour",
                    yaxis_title="Trips",
                    font=dict(family="Inter, Arial, sans-serif", color=MUTED),
                    hoverlabel=dict(bgcolor=NAVY, font_color=SURFACE),
                )
                st.plotly_chart(
                    chart,
                    use_container_width=True, theme=None,
                    config={"displayModeBar": False},
                )
    elif metrics is not None:
        render_empty_state(
            "The warehouse is connected but has no trips yet.",
            "Load a validated clean dataset into fact_trip to activate the "
            "operational views.",
        )

elif view == "Urban toll":
    st.markdown(
        '<p class="dashboard-note">Track the CBD congestion charge as a '
        'measurable '
        'business signal, not as a decorative KPI.</p>',
        unsafe_allow_html=True,
    )
    toll = query_or_error(
        """
        SELECT CASE
                   WHEN pickup_date < DATE '2025-01-05'
                       THEN 'Before 2025-01-05'
                   ELSE 'From 2025-01-05'
               END AS period,
               COUNT(*) AS trips,
               AVG(total_amount) FILTER (WHERE is_congestion_zone_trip)
                   AS zone_average_total,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY
                   trip_distance / NULLIF(duration_minutes / 60.0, 0)
               ) FILTER (WHERE duration_minutes > 0
                         AND is_congestion_zone_trip) AS zone_median_speed,
               COUNT(DISTINCT pickup_date) AS observed_days,
               SUM(cbd_congestion_fee) AS cbd_fees,
               COUNT(*) FILTER (WHERE is_congestion_zone_trip) AS zone_trips
        FROM fact_trip
        GROUP BY 1
        ORDER BY MIN(pickup_date)
        """
    )
    if toll is not None and not toll.empty and int(toll["trips"].sum()) > 0:
        first, second, third, fourth = st.columns(4)
        first.metric("CBD fees", format_currency(toll["cbd_fees"].sum()))
        second.metric("Zone trips", format_number(toll["zone_trips"].sum()))
        third.metric(
            "Share of trips",
            f"{100 * toll['zone_trips'].sum() / toll['trips'].sum():.1f}%",
        )
        speed = query_or_error(
            """
            SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY
                       trip_distance / NULLIF(duration_minutes / 60.0, 0)
                   ) AS median_speed
            FROM fact_trip
            WHERE duration_minutes > 0 AND is_congestion_zone_trip
            """
        )
        median_speed = (
            speed.iloc[0]["median_speed"]
            if speed is not None and not speed.empty else None
        )
        fourth.metric(
            "Zone median speed",
            f"{format_number(median_speed, 1)} mph"
            if pd.notna(median_speed) else "—",
        )
        st.caption(
            "Speed is the median of congestion-zone trips with positive "
            "duration, calculated directly for each period and overall."
        )
        chart = px.bar(
            toll, x="period", y="cbd_fees", color_discrete_sequence=[TEAL]
        )
        chart.update_layout(
            template="plotly_white",
            margin=dict(l=0, r=0, t=20, b=0),
            height=350,
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            yaxis_title="CBD fees ($)",
            xaxis_title=None,
            font=dict(family="Inter, Arial, sans-serif", color=MUTED),
            hoverlabel=dict(bgcolor=NAVY, font_color=SURFACE),
        )
        st.plotly_chart(
            chart, use_container_width=True, theme=None,
            config={"displayModeBar": False},
        )
        toll["zone_trips_per_observed_day"] = (
            toll["zone_trips"] / toll["observed_days"]
        )
        st.caption(
            "Price and speed refer to congestion-zone trips. Periods have "
            "different lengths; compare trips per observed day, not totals. "
            "This descriptive comparison does not establish causality."
        )
        st.dataframe(toll, use_container_width=True, hide_index=True)
    elif toll is not None:
        render_empty_state(
            "No toll observations yet.",
            "This view becomes active when fact_trip contains validated "
            "CBD fee "
            "fields.",
        )

elif view == "Data quality":
    st.markdown(
        '<p class="dashboard-note">A control-room view for ingestion status '
        'and '
        'data-quality measurements recorded by the pipeline.</p>',
        unsafe_allow_html=True,
    )
    ingestion = query_or_error(
        """
        SELECT source_month, status, rows_read, rows_valid,
               rows_rejected, ingested_at,
               ROUND(100.0 * rows_rejected / NULLIF(rows_read, 0), 2)
                   AS rejection_percent
        FROM ops.ingestion_log
        ORDER BY source_month DESC
        LIMIT 12
        """
    )
    quality = query_or_error(
        """
        SELECT q.source_month, q.rule_name, q.rejected_rows,
               ROUND(100.0 * q.rejected_rows / NULLIF(i.rows_read, 0), 2)
                   AS percent_of_rows_read,
               q.measured_at
        FROM ops.dq_metrics q
        JOIN ops.ingestion_log i USING (source_month)
        WHERE i.status = 'success'
        ORDER BY q.source_month DESC, q.rule_name
        """
    )
    if ingestion is not None and not ingestion.empty:
        latest = ingestion.iloc[0]
        first, second, third = st.columns(3)
        first.metric("Latest month", str(latest["source_month"]))
        second.metric("Latest status", str(latest["status"]).upper())
        third.metric(
            "Rows rejected", format_number(ingestion["rows_rejected"].sum())
        )
        st.subheader("Recent ingestion runs")
        st.dataframe(ingestion, use_container_width=True, hide_index=True)
        if quality is not None and not quality.empty:
            st.subheader("Quality rules")
            st.caption(
                "Percentages use all rows read for each month. A rejected "
                "trip can violate several rules; do not sum rule rates."
            )
            st.dataframe(quality, use_container_width=True, hide_index=True)
    elif ingestion is not None:
        render_empty_state(
            "No ingestion runs recorded.",
            "The quality panel will populate after the ingestion pipeline "
            "writes "
            "to ops.ingestion_log.",
        )

elif view == "Taxi zones":
    counts = query_or_error(
        """
        SELECT l.location_id, COUNT(*) AS pickups
        FROM fact_trip f
        LEFT JOIN dim_location l ON l.location_key = f.pickup_location_key
        GROUP BY l.location_id
        """
    )
    if counts is not None and not counts.empty:
        boundaries = json.loads(
            Path(__file__).with_name("taxi_zones.geojson").read_bytes()
        )
        zones = pd.DataFrame(
            feature["properties"] for feature in boundaries["features"]
        ).merge(counts, left_on="LocationID", right_on="location_id",
                how="left", validate="one_to_one")
        zones["pickups"] = zones["pickups"].fillna(0).astype(int)
        mapped = zones["pickups"].sum()
        left, right = st.columns(2)
        left.metric("Mapped pickups", format_number(mapped))
        right.metric("Pickups without geometry",
                     format_number(counts["pickups"].sum() - mapped))
        chart = px.choropleth_map(
            zones, geojson=boundaries, locations="LocationID",
            featureidkey="properties.LocationID", color="pickups",
            hover_name="zone", color_continuous_scale="Teal",
            map_style="white-bg", center={"lat": 40.71, "lon": -73.94},
            zoom=9, height=610,
        )
        chart.update_layout(
            template="plotly_white",
            margin=dict(l=0, r=0, t=0, b=0),
            paper_bgcolor=SURFACE,
            font=dict(color=INK),
            hoverlabel=dict(bgcolor=NAVY, font_color=SURFACE),
        )
        st.plotly_chart(chart, use_container_width=True, theme=None)
        st.caption("All loaded pickups. Zone boundaries: NYC TLC.")
    elif counts is not None:
        st.info("No validated pickups to map yet.")

elif view == "Fare quote":
    with st.form("fare"):
        st.caption("Estimate a fare before departure, excluding tips.")
        date = st.date_input("Pickup date")
        time = st.time_input("Pickup time (New York)")
        pickup = st.number_input("Pickup TLC zone", 1, 265, 161)
        dropoff = st.number_input("Drop-off TLC zone", 1, 265, 132)
        miles = st.number_input("Distance (miles)", 0.01, 500.0, 17.5)
        rate = st.selectbox("Rate code", [1, 2, 3, 4, 5, 6, 99], index=1)
        submit = st.form_submit_button("Estimate fare")
    if submit:
        payload = {
            "pickup_datetime": datetime.combine(date, time).isoformat(),
            "pu_location_id": pickup, "do_location_id": dropoff,
            "trip_distance": miles, "ratecode_id": rate,
        }
        base = os.getenv("TAXI_FARE_API", "http://host.docker.internal:8000")
        request = urllib.request.Request(
            f"{base.rstrip('/')}/predict", data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                price = float(json.load(response)["prix_estime"])
            if not math.isfinite(price):
                raise ValueError("Non-finite fare")
            st.metric("Estimated fare", f"${price:,.2f}")
        except urllib.error.HTTPError as error:
            st.error(f"Fare API rejected the request (HTTP {error.code}).")
        except (OSError, ValueError, KeyError, TypeError):
            st.error("Fare estimate unavailable. Check the fare API service.")
