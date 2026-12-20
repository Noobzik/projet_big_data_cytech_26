"""Dashboard of the NYC yellow taxi data warehouse (exercise 4).

Run with ``uv run streamlit run app.py``, PostgreSQL running and loaded by exercise 2.
"""

import datetime as dt
import json

import streamlit as st
from sqlalchemy.exc import OperationalError

from nyc_dashboard import charts, config, db, metrics, queries

AIRPORT_SERVICE_ZONES = ("Airports", "EWR")
# Groups with fewer trips are left out of the charts of averages (too noisy); they stay
# in the tables
MIN_TRIPS_FOR_AVERAGE = 100
MIN_TRIPS_FOR_TIP_RATE = 1000
STATUS_LABELS = {"success": "✅ success", "failed": "❌ failed", "running": "⏳ running"}


@st.cache_resource
def get_engine():
    """Create the database engine once per server.

    Returns
    -------
    sqlalchemy.engine.Engine
        Engine of the data warehouse.
    """
    return db.make_engine()


@st.cache_data(ttl=600, show_spinner=False)
def query(sql, params=None):
    """Run a query, cached for 10 minutes for the same SQL and parameters.

    Parameters
    ----------
    sql : str
        Query.
    params : dict, optional
        Values of its placeholders.

    Returns
    -------
    pandas.DataFrame
        Rows returned.
    """
    return db.run_query(get_engine(), sql, params)


@st.cache_data
def zone_outlines():
    """Read the outlines of the taxi zones.

    Returns
    -------
    dict
        GeoJSON collection of the zones.
    """
    return json.loads(config.ZONES_FILE.read_text(encoding="utf-8"))


def show_table(frame, label="Data"):
    """Show the rows behind a chart in a folded table.

    Parameters
    ----------
    frame : pandas.DataFrame
        Rows to show.
    label : str, optional
        Title of the fold.
    """
    with st.expander(label):
        st.dataframe(frame, hide_index=True, width="stretch")


def filter_row(period, loaded_months):
    """Draw the filter row and return the chosen slice.

    Parameters
    ----------
    period : pandas.Series
        ``first_day`` and ``last_day`` with data.
    loaded_months : pandas.DataFrame
        ``year`` and ``month`` of the months loaded successfully.

    Returns
    -------
    tuple of (queries.Filters, tuple of int)
        Filters, and the (year, month) of the hourly and route views.
    """
    first_day, last_day = period["first_day"], period["last_day"]
    boroughs = query(queries.BOROUGHS)
    payments = query(queries.PAYMENT_TYPES)
    vendors = query(queries.VENDORS)

    cols = st.columns([2.2, 2, 2, 2, 1.6])
    chosen = cols[0].date_input("Period (pickup day)", value=(first_day, last_day),
                                min_value=first_day, max_value=last_day)
    # while the second day is not picked yet, the period is that single day
    start, end = (chosen[0], chosen[-1]) if chosen else (first_day, last_day)
    borough_names = cols[1].multiselect("Pickup borough", boroughs["borough_name"],
                                        placeholder="All")
    payment_names = cols[2].multiselect("Payment type", payments["description"],
                                        placeholder="All")
    vendor_names = cols[3].multiselect("Vendor", vendors["vendor_name"], placeholder="All")
    months = [(int(row.year), int(row.month)) for row in loaded_months.itertuples()]
    default = next((i for i, (y, m) in reversed(list(enumerate(months)))
                    if dt.date(y, m, 1) <= end), len(months) - 1)
    month = cols[4].selectbox("Month (hourly views)", months, index=max(default, 0),
                              format_func=lambda ym: dt.date(ym[0], ym[1], 1).strftime("%b %Y"))

    def ids(frame, id_column, name_column, names):
        return tuple(int(i) for i in frame.loc[frame[name_column].isin(names), id_column])

    filters = queries.Filters(
        start=start, end=end,
        borough_ids=ids(boroughs, "borough_id", "borough_name", borough_names),
        payment_type_ids=ids(payments, "payment_type_id", "description", payment_names),
        vendor_ids=ids(vendors, "vendor_id", "vendor_name", vendor_names))
    return filters, month


def overview_tab(daily):
    """Key figures, daily trips, monthly revenue.

    Parameters
    ----------
    daily : pandas.DataFrame
        Result of ``queries.daily_query``.
    """
    figures = metrics.headline(daily)
    cols = st.columns(7)
    cols[0].metric("Trips", f"{figures['trips']:,}")
    cols[1].metric("Trips per day", f"{figures['trips_per_day']:,.0f}")
    cols[2].metric("Net revenue", f"${figures['revenue'] / 1e6:,.1f} M")
    cols[3].metric("Net revenue per trip", f"${figures['avg_total_amount']:.2f}")
    cols[4].metric("Average distance", f"{figures['avg_distance']:.1f} mi")
    cols[5].metric("Average duration", f"{figures['avg_minutes']:.1f} min")
    cols[6].metric("Reversal rows", f"{figures['reversal_share']:.1%}",
                   help="Rows cancelling an earlier trip (refund, dispute). They are not "
                        "counted as trips, but their negative amounts are in the net revenue.")

    trips = daily.assign(trips=daily["trip_count"].astype(float))
    st.plotly_chart(charts.line(trips, "full_date", "trips", "Trips per day", "Trips"),
                    width="stretch", theme=None)

    by_month = metrics.monthly(daily)
    by_month["label"] = by_month["month"].dt.strftime("%b %Y")
    by_month["revenue_m"] = by_month["total_amount_sum"] / 1e6
    left, right = st.columns(2)
    left.plotly_chart(charts.bars(by_month, "label", "revenue_m", "Net revenue per month",
                                  "Million $", value_format="$,.1f"),
                      width="stretch", theme=None)
    right.plotly_chart(charts.bars(by_month, "label", "avg_total_amount",
                                   "Net revenue per trip", "$ per trip", value_format="$.2f"),
                       width="stretch", theme=None)
    show_table(by_month[["label", "days", "trip_count", "trips_per_day", "total_amount_sum",
                         "avg_total_amount", "avg_distance", "avg_minutes", "reversal_count"]],
               "Data per month")


def map_tab(zones):
    """Map of the pickup zones and comparison of the boroughs.

    Parameters
    ----------
    zones : pandas.DataFrame
        Result of ``queries.zone_query``.
    """
    per_zone = metrics.summarize(zones, ["location_id", "zone_name", "service_zone",
                                         "borough_name"])
    choices = {
        "Trips": ("trip_count", "Trips", ",.0f"),
        "Net revenue per trip": ("avg_total_amount", "$ per trip", "$.2f"),
        "Average distance": ("avg_distance", "Miles", ".1f"),
    }
    choice = st.segmented_control("Color the zones by", list(choices), default="Trips")
    column, title, value_format = choices[choice or "Trips"]
    shown = per_zone
    if column != "trip_count":
        shown = per_zone[per_zone["trip_count"] >= MIN_TRIPS_FOR_AVERAGE]
        st.caption(f"Zones with fewer than {MIN_TRIPS_FOR_AVERAGE} trips are left blank.")
    st.plotly_chart(charts.zone_map(shown, zone_outlines(), column, title, value_format),
                    width="stretch", theme=None)

    left, right = st.columns(2)
    top = per_zone.nlargest(15, "trip_count")
    left.plotly_chart(charts.bars(top, "zone_name", "trip_count", "Busiest pickup zones",
                                  "Trips", horizontal=True, height=460),
                      width="stretch", theme=None)
    boroughs = metrics.summarize(zones, "borough_name").sort_values("trip_count",
                                                                    ascending=False)
    boroughs["share"] = boroughs["trip_count"] / boroughs["trip_count"].sum()
    right.plotly_chart(charts.bars(boroughs, "borough_name", "avg_total_amount",
                                   "Net revenue per trip, by pickup borough", "$ per trip",
                                   horizontal=True, value_format="$.2f", height=460),
                       width="stretch", theme=None)
    show_table(boroughs[["borough_name", "trip_count", "share", "avg_total_amount",
                         "avg_distance", "avg_minutes"]], "Data per borough")
    show_table(per_zone.sort_values("trip_count", ascending=False)[
        ["zone_name", "borough_name", "service_zone", "trip_count", "avg_total_amount",
         "avg_distance", "avg_minutes"]], "Data per zone")


def rhythm_tab(daily, hourly, month):
    """When people take a taxi: day of the week, hour, traffic speed.

    Parameters
    ----------
    daily : pandas.DataFrame
        Result of ``queries.daily_query``.
    hourly : pandas.DataFrame
        Result of ``queries.hourly_query`` for ``month``.
    month : tuple of int
        (year, month) of ``hourly``.
    """
    label = dt.date(month[0], month[1], 1).strftime("%B %Y")
    weekdays = metrics.weekday_profile(daily)
    st.plotly_chart(charts.bars(weekdays, "day_name", "trips_per_day",
                                "Average trips per day, by day of the week (whole period)",
                                "Trips per day"),
                    width="stretch", theme=None)
    if hourly.empty:
        st.info(f"No trips in {label} for these filters.")
        return
    grid = metrics.hourly_grid(hourly, *month)
    st.plotly_chart(charts.heatmap(grid, "trips_per_day",
                                   f"Average trips per hour of pickup, {label}",
                                   "Trips"), width="stretch", theme=None)
    hours = metrics.by_hour(hourly)
    hours["label"] = hours["hour"].map(lambda hour: f"{hour}h")
    st.plotly_chart(charts.line(hours, "label", "speed_mph",
                                f"Average speed by hour of pickup, {label}", "Miles per hour",
                                hover_format=".1f"),
                    width="stretch", theme=None)
    st.caption("Speed = total distance / total time of the trips of that hour, leaving out "
               "reversals and trips shorter than 1 minute or longer than 3 hours.")
    show_table(grid[["day_name", "hour", "trips_per_day", "speed_mph"]], "Data per hour")


def payments_tab(breakdown, hourly, month):
    """Payment types, reversals and tips.

    Parameters
    ----------
    breakdown : pandas.DataFrame
        Result of ``queries.breakdown_query``.
    hourly : pandas.DataFrame
        Result of ``queries.hourly_query`` for ``month``.
    month : tuple of int
        (year, month) of ``hourly``.
    """
    payments = metrics.summarize(breakdown, "payment_type").sort_values("trip_count",
                                                                        ascending=False)
    payments["share"] = payments["trip_count"] / payments["trip_count"].sum() * 100
    payments["reversal_pct"] = payments["reversal_share"] * 100
    left, right = st.columns(2)
    left.plotly_chart(charts.bars(payments, "payment_type", "share", "Share of trips",
                                  "% of trips", horizontal=True, value_format=".1f"),
                      width="stretch", theme=None)
    right.plotly_chart(charts.bars(payments, "payment_type", "reversal_pct",
                                   "Reversal rows, by payment type", "% of rows",
                                   horizontal=True, value_format=".1f"),
                       width="stretch", theme=None)
    show_table(payments[["payment_type", "trip_count", "share", "reversal_count",
                         "reversal_pct", "avg_total_amount"]], "Data per payment type")

    st.markdown("**Tips** are only recorded for card payments (cash tips are always 0 in "
                "the data), so the tip rate below is tip / fare of card trips.")
    tips = metrics.card_tips(breakdown, "borough_name").sort_values("tip_rate",
                                                                    ascending=False)
    tips["tip_pct"] = tips["tip_rate"] * 100
    left, right = st.columns(2)
    left.plotly_chart(charts.bars(tips[tips["trip_count"] >= MIN_TRIPS_FOR_TIP_RATE],
                                  "borough_name", "tip_pct",
                                  "Card tip rate, by pickup borough", "% of the fare",
                                  horizontal=True, value_format=".1f"),
                      width="stretch", theme=None)
    if not hourly.empty:
        hours = metrics.by_hour(hourly)
        hours["label"] = hours["hour"].map(lambda hour: f"{hour}h")
        hours["tip_pct"] = hours["card_tip_rate"] * 100
        label = dt.date(month[0], month[1], 1).strftime("%B %Y")
        right.plotly_chart(charts.line(hours, "label", "tip_pct",
                                       f"Card tip rate by hour of pickup, {label}",
                                       "% of the fare", hover_format=".1f"),
                           width="stretch", theme=None)
    st.caption(f"Boroughs with fewer than {MIN_TRIPS_FOR_TIP_RATE:,} card trips are only in "
               "the table.")
    show_table(tips, "Data per borough")


def airports_tab(zones, breakdown, routes, month):
    """Airports, rate codes and most frequent routes.

    Parameters
    ----------
    zones : pandas.DataFrame
        Result of ``queries.zone_query``.
    breakdown : pandas.DataFrame
        Result of ``queries.breakdown_query``.
    routes : pandas.DataFrame
        Result of ``queries.route_query`` for ``month``.
    month : tuple of int
        (year, month) of ``routes``.
    """
    airports = metrics.summarize(
        zones[zones["service_zone"].isin(AIRPORT_SERVICE_ZONES)], "zone_name")
    airports = airports.sort_values("trip_count", ascending=False)
    total_trips = zones["trip_count"].sum()
    st.markdown("**Pickups at the airports**")
    cols = st.columns(max(len(airports), 1))
    for col, row in zip(cols, airports.itertuples()):
        col.metric(row.zone_name, f"{int(row.trip_count):,} trips",
                   help=f"{row.trip_count / total_trips:.1%} of the pickups")
        col.caption(f"${row.avg_total_amount:.2f} per trip · {row.avg_distance:.1f} mi")

    rates = metrics.summarize(breakdown, "rate_code").sort_values("avg_total_amount",
                                                                  ascending=False)
    rates = rates[rates["trip_count"] >= MIN_TRIPS_FOR_AVERAGE]
    st.plotly_chart(charts.bars(rates, "rate_code", "avg_total_amount",
                                "Net revenue per trip, by rate code", "$ per trip",
                                horizontal=True, value_format="$.2f"),
                    width="stretch", theme=None)
    show_table(rates[["rate_code", "trip_count", "avg_total_amount", "avg_distance",
                      "avg_minutes"]], "Data per rate code")

    label = dt.date(month[0], month[1], 1).strftime("%B %Y")
    st.markdown(f"**Most frequent routes, {label}** (pickup zone → dropoff zone)")
    if routes.empty:
        st.info(f"No trips in {label} for these filters.")
        return
    shown = routes.assign(route=routes["pickup_zone"] + " → " + routes["dropoff_zone"])
    st.plotly_chart(charts.bars(shown, "route", "trip_count", None, "Trips", horizontal=True,
                                height=480),
                    width="stretch", theme=None)
    show_table(routes, "Data per route")


def loads_tab(loads):
    """History of the monthly loads (exercise 2, table etl_load).

    Parameters
    ----------
    loads : pandas.DataFrame
        Result of ``queries.LOADS``.
    """
    st.markdown("Each run of the monthly job of exercise 2 adds a row to `etl_load`. "
                "Reloading a month replaces it, so a month can appear several times.")
    last = loads.sort_values("load_id").groupby(["year", "month"], as_index=False).last()
    last = last[last["status"] == "success"]
    last["label"] = last.apply(lambda r: dt.date(int(r.year), int(r.month), 1)
                               .strftime("%b %Y"), axis=1)
    last["rejected_pct"] = metrics.ratio(last["rows_rejected"].astype(float),
                                         last["rows_read"].astype(float)) * 100
    cols = st.columns(4)
    cols[0].metric("Months loaded", len(last))
    cols[1].metric("Rows loaded", f"{int(last['rows_loaded'].fillna(0).sum()):,}")
    cols[2].metric("Rows rejected", f"{int(last['rows_rejected'].fillna(0).sum()):,}")
    cols[3].metric("Failed runs", int((loads["status"] == "failed").sum()))
    left, right = st.columns(2)
    left.plotly_chart(charts.bars(last, "label", "rows_loaded", "Trips loaded per month",
                                  "Rows"), width="stretch", theme=None)
    right.plotly_chart(charts.bars(last, "label", "rejected_pct",
                                   "Rows rejected by the cleaning, per month", "% of rows read",
                                   value_format=".3f"), width="stretch", theme=None)
    history = loads.assign(status=loads["status"].map(STATUS_LABELS).fillna(loads["status"]))
    st.dataframe(history.drop(columns=["finished_at"]), hide_index=True, width="stretch")


def main():
    """Draw the page."""
    st.set_page_config(page_title="NYC yellow taxis", page_icon="🚕", layout="wide")
    st.title("🚕 NYC yellow taxis")
    st.caption("Data warehouse of exercises 2 and 3 (PostgreSQL), trips of the TLC.")

    try:
        period = query(queries.PERIOD).iloc[0]
        loaded_months = query(queries.LOADED_MONTHS)
    except OperationalError:
        st.error(f"Cannot reach PostgreSQL on {config.DB_HOST}:{config.DB_PORT}. Start it with "
                 "`docker compose up -d` at the root of the repo.")
        st.stop()
    if period.isna().any() or loaded_months.empty:
        st.info("The warehouse is empty: load a month with exercise 2 "
                "(`sbt \"run ingest 2024 1\"` in `exo2_data_ingestion/`).")
        st.stop()

    filters, month = filter_row(period, loaded_months)
    with st.spinner("Reading the warehouse..."):
        daily = query(*queries.daily_query(filters))
    if daily.empty:
        st.info("No trips for these filters.")
        st.stop()

    tabs = st.tabs(["Overview", "Map", "City rhythm", "Payments & tips",
                    "Airports & routes", "Data loads"])
    with tabs[0]:
        overview_tab(daily)
    with tabs[1]:
        map_tab(query(*queries.zone_query(filters)))
    with tabs[2], st.spinner("Reading the trips of the month..."):
        hourly = query(*queries.hourly_query(filters, *month))
        rhythm_tab(daily, hourly, month)
    with tabs[3]:
        payments_tab(query(*queries.breakdown_query(filters)), hourly, month)
    with tabs[4], st.spinner("Reading the trips of the month..."):
        airports_tab(query(*queries.zone_query(filters)),
                     query(*queries.breakdown_query(filters)),
                     query(*queries.route_query(filters, *month)), month)
    with tabs[5]:
        loads_tab(query(queries.LOADS))


if __name__ == "__main__":
    main()
