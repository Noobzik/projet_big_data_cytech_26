"""Exo 4 dashboard on the NYC Yellow Taxi warehouse (run: uv run streamlit run app.py)."""

from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st
from sqlalchemy.exc import OperationalError, ProgrammingError

from dashboard import charts, theme
from dashboard import components as ui
from dashboard import transform as tf
from dashboard.warehouse import Filters, load_bounds, load_dimensions, load_facts, make_engine

st.set_page_config(page_title="NYC Yellow Taxi · Trip analytics",
                   page_icon=":material/local_taxi:", layout="wide")
st.html(theme.stylesheet())

TITLE, TAGLINE = "NYC Yellow Taxi", "Trip analytics"
MEASURES = {"Trips": ("trips", ",.0f"),
            "Amount paid": ("revenue", "$,.0f"),
            "Paid per trip": ("avg_total", "$,.2f")}


#Cached warehouse access

@st.cache_resource
def engine():
    return make_engine()


@st.cache_data(ttl=3600, show_spinner=False)
def dimensions() -> dict[str, pd.DataFrame]:
    return load_dimensions(engine())


@st.cache_data(ttl=600, show_spinner=False)
def bounds() -> tuple[date | None, date | None, int]:
    return load_bounds(engine())


@st.cache_data(ttl=600, max_entries=32, show_spinner="Querying the warehouse…")
def facts(filters: Filters) -> dict[str, pd.DataFrame]:
    return load_facts(engine(), filters)


#Layout helpers

def card(key: str, title: str, subtitle: str = "", stretch: bool = False):
    """A titled card; stretch makes it as tall as the other cards of its row."""
    container = st.container(border=True, key=f"card-{key}",
                             height="stretch" if stretch else "content")
    container.html(ui.card_title(title, subtitle))
    return container


def plot(figure) -> None:
    st.plotly_chart(figure, theme=None, config=charts.CONFIG)


def money(value: float | None) -> str:
    return "–" if value is None else f"${value:,.2f}"


def percent(value: float | None) -> str:
    return "–" if value is None else f"{value:.1f}%"


def readable(table: pd.DataFrame) -> pd.DataFrame:
    """Display copy: plain dates, and 'Avg total' instead of 'avg_total'."""
    shown = table.copy()
    for column in shown.select_dtypes("datetime").columns:
        shown[column] = shown[column].dt.date
    return shown.rename(columns=lambda c: str(c).replace("_", " ").capitalize())


def table_height(rows: int) -> int:
    """st.dataframe height showing every row, with no scrollbar or empty space."""
    return 35 * (rows + 1) + 3


#Connection and data availability

top_left, top_right = st.columns([3, 2], vertical_alignment="center")
brand = top_left.empty()
brand.html(ui.brand(TITLE, TAGLINE, "PostgreSQL Data Warehouse"))

try:
    dims = dimensions()
    first_day, last_day, warehouse_trips = bounds()
except (OperationalError, ProgrammingError) as error:
    st.error("Cannot read the Data Warehouse (PostgreSQL `nyc_dwh`). Start it from the "
             "repository root with `docker compose up -d`; the tables come from "
             "`exo3_sql_olap`. Connection settings: see `.env.example`.",
             icon=":material/error:")
    with st.expander("Error details"):
        st.code(str(getattr(error, "orig", error)))
    st.stop()

if not warehouse_trips:
    st.info("`fact_trip` is empty. Load a month with exo 2 first: "
            "`cd exo2_data_ingestion && sbt \"run 2026-01\"`.", icon=":material/info:")
    st.stop()

with top_right, st.container(horizontal=True, horizontal_alignment="right",
                             vertical_alignment="center"):
    st.html(ui.source(f"PostgreSQL · nyc_dwh · {ui.compact(warehouse_trips)} trips · "
                      f"{first_day:%b %Y} – {last_day:%b %Y}"), width="content")
    if st.button("Reload", icon=":material/refresh:", type="tertiary",
                 help="Read the warehouse again, e.g. after exo 2 loaded a new month."):
        st.cache_data.clear()
        st.rerun()

zones = dims["zones"]
payment_names = dims["payment_types"].set_index("payment_type_id")["payment_type_name"]
vendor_names = dims["vendors"].set_index("vendor_id")["vendor_name"]
borough_options = sorted(zones["borough"].unique())


#Filter bar: one set of filters for every chart

default_start = max(first_day, last_day.replace(day=1))      #latest month loaded
with st.container(border=True, key="card-filters"), st.form("filters", border=False):
    columns = st.columns([1.3, 1, 1, 1, 0.45], vertical_alignment="bottom")
    period = columns[0].date_input("Pickup dates", value=(default_start, last_day),
                                   min_value=first_day, max_value=last_day,
                                   format="DD/MM/YYYY")
    boroughs = columns[1].multiselect("Pickup borough", borough_options,
                                      placeholder="All boroughs")
    payments = columns[2].multiselect("Payment type", list(payment_names.index),
                                      format_func=payment_names.get,
                                      placeholder="All payment types")
    vendors = columns[3].multiselect("Vendor", list(vendor_names.index),
                                     format_func=vendor_names.get, placeholder="All vendors")
    columns[4].form_submit_button("Apply", type="primary", width="stretch")

start, end = (period[0], period[-1]) if period else (default_start, last_day)
filters = Filters(
    start=start,
    end=end,
    pu_zones=(tuple(int(z) for z in zones.loc[zones["borough"].isin(boroughs), "zone_id"])
              if boroughs else None),
    payment_types=tuple(int(p) for p in payments) if payments else None,
    vendors=tuple(int(v) for v in vendors) if vendors else None,
)
data = facts(filters)
previous_period = filters.previous()
brand.html(ui.brand(TITLE, TAGLINE,
                    f"Pickups {start:%d %b} – {end:%d %b %Y} · {filters.days} days · "
                    f"compared with the previous {filters.days} days"))


#KPIs

current, previous = tf.split_periods(data["by_hour"], filters)
now, before = tf.kpis(current), tf.kpis(previous)
if not now["trips"]:
    st.info("No trip matches these filters.", icon=":material/info:")
    st.stop()

st.html(ui.kpi_cards(
    [
        ui.Kpi("Trips", ui.compact(now["trips"]), ui.change(now["trips"], before["trips"]),
               "Trips picked up in the period."),
        ui.Kpi("Amount paid", ui.compact(now["revenue"], "$"),
               ui.change(now["revenue"], before["revenue"]),
               "Sum of total_amount: fare, surcharges, taxes, tolls and tips."),
        ui.Kpi("Paid per trip", money(now["avg_total"]),
               ui.change(now["avg_total"], before["avg_total"]),
               "Average total_amount per trip."),
        ui.Kpi("Distance", "–" if now["avg_distance"] is None
               else f"{now['avg_distance']:.2f} mi",
               ui.change(now["avg_distance"], before["avg_distance"], neutral=True),
               "Average distance of realistic trips: up to 100 mi, 1 min to 4 h, up to 80 mph."),
        ui.Kpi("Duration", "–" if now["avg_minutes"] is None
               else f"{now['avg_minutes']:.1f} min",
               ui.change(now["avg_minutes"], before["avg_minutes"], neutral=True),
               "Average duration of realistic trips: up to 100 mi, 1 min to 4 h, up to 80 mph."),
        ui.Kpi("Card tip", percent(now["card_tip_pct"]),
               ui.change(now["card_tip_pct"], before["card_tip_pct"], points=True),
               "Tips as a share of the fare, credit-card trips only (cash tips are not "
               "recorded)."),
    ],
    note="vs prev.",
    note_help=f"Previous period: {previous_period.start:%d %b} – "
              f"{previous_period.end:%d %b %Y}"))

demand, geography, revenue, trips, data_tab = st.tabs(
    ["Demand", "Geography", "Revenue & payments", "Trip profile", "Data & definitions"])
tables: dict[str, pd.DataFrame] = {}      #the table behind each chart, for the Data tab


#Demand

with demand:
    per_day = tf.daily(current, filters)
    tables["Daily trips and amount paid"] = per_day
    with st.container(border=True, key="card-daily"):
        with st.container(horizontal=True, vertical_alignment="center"):
            st.html(ui.card_title("Daily trend", f"Pickups per day · {filters.days} days"))
            measure = st.segmented_control("Measure", list(MEASURES), default="Trips",
                                           label_visibility="collapsed") or "Trips"
        column, value_format = MEASURES[measure]
        plot(charts.trend(per_day, column, measure, value_format))

    averages = tf.weekday_hour(current, filters)
    peak_day, peak_hour = averages.stack().idxmax()
    tables["Average trips by weekday and hour"] = (
        averages.round(1).rename(columns=lambda h: f"{h:02d}h").rename_axis("weekday")
        .reset_index())
    with card("weekday-hour", "When are taxis taken?",
              f"Average trips per weekday and pickup hour · busiest slot "
              f"<b>{peak_day} {peak_hour:02d}h</b> "
              f"({averages.loc[peak_day, peak_hour]:,.0f} trips)"):
        plot(charts.weekday_hour_heatmap(averages))

    hourly = tf.hourly_profile(current)
    tables["Speed and card tip rate by hour"] = hourly.round(2)
    timed = hourly.dropna(subset=["avg_mph"])
    slowest = (f" · slowest at <b>{int(timed.loc[timed['avg_mph'].idxmin(), 'hour']):02d}h</b>"
               if len(timed) else "")
    left, right = st.columns(2)
    with left, card("speed", "Average speed by hour", f"Realistic trips only{slowest}",
                    stretch=True):
        plot(charts.hourly_line(hourly, "avg_mph", "mph", ".1f"))
    with right, card("tips", "Card tip rate by hour",
                     "Tip as a share of the fare, credit-card trips only", stretch=True):
        plot(charts.hourly_line(hourly, "tip_pct", "% of fare", ".1f"))


#Geography

with geography:
    labeled = tf.label_zones(data["by_zone"], zones)
    airports = tf.airport_summary(labeled)
    st.html(ui.kpi_cards([
        ui.Kpi("Trips to or from an airport", percent(airports["share"]),
               help="JFK, LaGuardia or Newark at either end of the trip."),
        ui.Kpi("Paid per airport trip", money(airports["airport_total"])),
        ui.Kpi("Paid per other trip", money(airports["other_total"])),
    ], columns=3))

    totals = tf.borough_totals(labeled)
    totals["share"] = 100 * totals["pickups"] / totals["pickups"].sum()
    flows = tf.borough_flows(labeled)
    tables["Pickups and dropoffs by borough"] = totals.round(2)
    tables["Borough to borough flows (% of trips)"] = flows.round(2).reset_index(
        names="pickup borough")
    row_height = 60 + 44 * len(flows)
    left, right = st.columns([2, 3])
    with left, card("boroughs", "Pickups by borough", "Share of all pickups", stretch=True):
        plot(charts.ranked_bars(totals, "borough", "share", "Share of pickups", ".1f", "%",
                                height=row_height, customdata=["pickups"],
                                extra_hover="<br>%{customdata[1]:,} trips"))
    with right, card("flows", "Borough to borough",
                     "Share of all trips · pickup borough in rows, dropoff borough in columns",
                     stretch=True):
        plot(charts.flows_heatmap(flows, height=row_height))

    top_pickups, top_dropoffs = tf.top_zones(labeled, "pu"), tf.top_zones(labeled, "do")
    tables["Top 15 pickup zones"] = top_pickups.round(2)
    tables["Top 15 dropoff zones"] = top_dropoffs.round(2)
    zones_height = charts.bars_height(max(len(top_pickups), len(top_dropoffs)))
    left, right = st.columns(2)
    for holder, key, title, top in ((left, "pickups", "Top 15 pickup zones", top_pickups),
                                    (right, "dropoffs", "Top 15 dropoff zones", top_dropoffs)):
        top["zone_label"] = top["zone"] + " · " + top["borough"]
        with holder, card(key, title, "Trips per zone · borough after the dot", stretch=True):
            plot(charts.ranked_bars(top, "zone_label", "trips", "Trips", ",.0f",
                                    show_values=False, height=zones_height,
                                    customdata=["share"],
                                    extra_hover="<br>%{customdata[1]:.1f}% of trips"))

    routes = tf.top_routes(labeled, n=10)
    tables["Top 20 routes"] = tf.top_routes(labeled, n=20).round(2)
    with card("routes", "Most frequent routes", "Top 10 pickup → dropoff zone pairs"):
        st.dataframe(routes, hide_index=True, height=table_height(len(routes)),
                     column_config={
                         "pu_zone": "Pickup zone", "pu_borough": "Pickup borough",
                         "do_zone": "Dropoff zone", "do_borough": "Dropoff borough",
                         "trips": st.column_config.ProgressColumn(
                             "Trips", format="localized", min_value=0,
                             max_value=int(routes["trips"].max())),
                         "avg_total": st.column_config.NumberColumn("Paid per trip",
                                                                    format="dollar"),
                         "avg_distance": st.column_config.NumberColumn("Distance (mi)",
                                                                       format="%.2f")})


#Revenue & payments

with revenue:
    payments_frame = tf.payment_mix(data["by_mix"], dims["payment_types"])
    breakdown = tf.revenue_breakdown(data["by_mix"])
    rates = tf.rate_code_mix(data["by_mix"], dims["rate_codes"])
    vendor_frame = tf.vendor_mix(data["by_mix"], dims["vendors"])
    tables["Payment types"] = payments_frame.round(2)
    tables["What a fare is made of"] = breakdown.round(2)
    tables["Rate codes"] = rates.round(2)
    tables["Vendors"] = vendor_frame.round(2)

    height = charts.bars_height(max(len(payments_frame), len(breakdown)))
    left, right = st.columns(2)
    with left, card("payments", "How do passengers pay?", "Share of trips per payment type",
                    stretch=True):
        plot(charts.ranked_bars(
            payments_frame, "name", "share", "Share of trips", ".1f", "%", height=height,
            customdata=["trips", "avg_total"],
            extra_hover="<br>%{customdata[1]:,} trips<br>$%{customdata[2]:.2f} per trip"))
    with right, card("breakdown", "What is a fare made of?",
                     "Average amount per trip, by component of the amount paid", stretch=True):
        plot(charts.ranked_bars(
            breakdown, "component", "per_trip", "$ per trip", "$,.2f", height=height,
            customdata=["share"],
            extra_hover="<br>%{customdata[1]:.1f}% of the amount paid"))

    height = charts.bars_height(max(len(rates), len(vendor_frame)))
    left, right = st.columns(2)
    with left, card("rates", "Average fare by rate code", "Metered fare per trip",
                    stretch=True):
        plot(charts.ranked_bars(
            rates.sort_values("avg_fare", ascending=False), "name", "avg_fare",
            "Average metered fare", "$,.2f", height=height,
            customdata=["trips", "avg_distance"],
            extra_hover="<br>%{customdata[1]:,} trips<br>%{customdata[2]:.1f} mi on average"))
    with right, card("vendors", "Market share by vendor",
                     "Share of trips per technology provider", stretch=True):
        plot(charts.ranked_bars(
            vendor_frame, "name", "share", "Share of trips", ".1f", "%", height=height,
            customdata=["trips"], extra_hover="<br>%{customdata[1]:,} trips"))


#Trip profile

with trips:
    distance = tf.distribution(data["distributions"], "distance")
    duration = tf.distribution(data["distributions"], "duration")
    passengers = tf.distribution(data["distributions"], "passengers")
    tables["Distance distribution"] = distance.round(2)
    tables["Duration distribution"] = duration.round(2)
    tables["Passengers distribution"] = passengers.round(2)

    left, right = st.columns(2)
    with left, card("distance", "Trip distance",
                    "Share of trips per 0.5 mile · last bar: 30 miles and more", stretch=True):
        plot(charts.histogram(distance, "Distance (mi)"))
    with right, card("duration", "Trip duration",
                     "Share of trips per 2 minutes · last bar: 90 minutes and more",
                     stretch=True):
        plot(charts.histogram(duration, "Duration (min)"))

    recorded = passengers[passengers["label"] != "Not recorded"]
    solo = (100 * recorded.loc[recorded["label"] == "1", "trips"].sum()
            / recorded["trips"].sum()) if recorded["trips"].sum() else None
    facts_list = [
        (f"{distance.loc[distance['bin'] < 4, 'share'].sum():.0f}%",
         "of trips are shorter than 2 miles"),
        (f"{duration.loc[duration['bin'] >= 15, 'share'].sum():.0f}%",
         "of trips last 30 minutes or more"),
        ("–" if solo is None else f"{solo:.0f}%",
         "of trips with a passenger count carry a single passenger"),
        (f"{passengers.loc[passengers['label'] == 'Not recorded', 'share'].sum():.0f}%",
         "of trips are Flex Fare, recorded without a passenger count"),
    ]
    left, right = st.columns([3, 2])
    with left, card("passengers", "Passengers per trip",
                    "Share of trips · Not recorded: Flex Fare trips", stretch=True):
        plot(charts.histogram(passengers, "Passengers"))
    with right, card("facts", "At a glance", "For the selected trips", stretch=True):
        st.html(ui.fact_tiles(facts_list, height=280))


#Data & definitions

with data_tab:
    left, right = st.columns([3, 2])
    with left, card("explore", "Explore & export",
                    "The table behind each chart, for the current filters", stretch=True):
        with st.container(horizontal=True, vertical_alignment="bottom"):
            name = st.selectbox("Table", list(tables), label_visibility="collapsed")
            st.download_button("CSV", tables[name].to_csv(index=False).encode(),
                               file_name=f"{name.lower().replace(' ', '_')}.csv",
                               mime="text/csv", icon=":material/download:")
        shown = readable(tables[name])
        st.dataframe(shown.style.format(precision=2, thousands=","), hide_index=True,
                     height=table_height(8))
    with right, card("definitions", "Definitions", "How each measure is computed",
                     stretch=True):
        st.html(ui.definitions([
            ("Amount paid", "<code>total_amount</code>: fare, extras, taxes, surcharges, "
                            "tolls and tips"),
            ("Distance, duration, speed", "averages over realistic trips only: up to "
                                          "100 mi, 1 min to 4 h, up to 80 mph (a few trips "
                                          "of thousands of miles would dominate)"),
            ("Card tip", "<code>tip_amount / fare_amount</code> on credit-card trips "
                         "(cash tips are not recorded)"),
            ("Airport trip", "pickup or dropoff in the <i>Airports</i> or <i>EWR</i> "
                             "service zone"),
            ("Flex Fare", "payment type 0: kept by exo 2, without passenger count or "
                          "rate code"),
            ("Deltas", "same filters on the previous period of the same length"),
        ]))
        st.html(ui.lineage(["TLC parquet", "RustFS", "Spark · exo 2", "PostgreSQL",
                            "Dashboard"])
                + '<div class="note-muted">Every chart is computed inside PostgreSQL '
                  "(four GROUP BY queries run in parallel, cached for 10 minutes): only "
                  "aggregated rows reach the dashboard.</div>")
