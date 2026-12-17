"""Turn the warehouse aggregations into the table behind each chart (pure pandas)."""

from __future__ import annotations

import pandas as pd

from dashboard.warehouse import (DISTANCE_BIN_MILES, DISTANCE_LAST_BIN, DURATION_BIN_MINUTES,
                                 DURATION_LAST_BIN, PASSENGERS_LAST_BIN,
                                 PASSENGERS_NOT_RECORDED, Filters)

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
AIRPORT_SERVICE_ZONES = ("Airports", "EWR")

REVENUE_COMPONENTS = {
    "fare": "Metered fare",
    "tip": "Tips",
    "congestion": "Congestion surcharge",
    "tolls": "Tolls",
    "extra": "Extras (rush hour, overnight)",
    "airport": "Airport fee",
    "improvement": "Improvement surcharge",
    "cbd": "CBD congestion fee",
    "mta_tax": "MTA tax",
}


def _ratio(numerator: float, denominator: float) -> float | None:
    return numerator / denominator if denominator else None


#Time (by_hour)

def split_periods(by_hour: pd.DataFrame, filters: Filters) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split by_hour into (selected period, previous period)."""
    day = pd.to_datetime(by_hour["day"]).dt.date
    current = day >= filters.start
    return by_hour[current].copy(), by_hour[~current].copy()


def kpis(by_hour: pd.DataFrame) -> dict[str, float | None]:
    """Headline numbers; distance, duration and speed on realistic trips only."""
    total = by_hour.sum(numeric_only=True)
    trips = float(total.get("trips", 0))
    realistic = total.get("realistic_trips", 0)
    hours = total.get("realistic_seconds", 0) / 3600
    tip_rate = _ratio(total.get("card_tips", 0), total.get("card_fares", 0))
    return {
        "trips": trips,
        "revenue": float(total.get("revenue", 0)),
        "avg_total": _ratio(total.get("revenue", 0), trips),
        "avg_distance": _ratio(total.get("realistic_distance", 0), realistic),
        "avg_minutes": _ratio(total.get("realistic_seconds", 0) / 60, realistic),
        "avg_mph": _ratio(total.get("realistic_distance", 0), hours),
        "card_tip_pct": None if tip_rate is None else 100 * tip_rate,
    }


def daily(by_hour: pd.DataFrame, filters: Filters) -> pd.DataFrame:
    """Trips and amount paid per day, with a row for every day of the period."""
    days = pd.date_range(filters.start, filters.end, freq="D")
    per_day = (by_hour.assign(day=pd.to_datetime(by_hour["day"]))
               .groupby("day")[["trips", "revenue"]].sum()
               .reindex(days, fill_value=0)
               .rename_axis("day").reset_index())
    per_day["avg_total"] = (per_day["revenue"] / per_day["trips"]).where(per_day["trips"] > 0)
    return per_day


def weekday_hour(by_hour: pd.DataFrame, filters: Filters) -> pd.DataFrame:
    """Average trips per weekday and hour (divided by how often each weekday occurs)."""
    calendar = pd.date_range(filters.start, filters.end, freq="D")
    occurrences = pd.Series(calendar.day_of_week).value_counts().reindex(range(7), fill_value=0)
    weekday = pd.to_datetime(by_hour["day"]).dt.day_of_week
    totals = (by_hour.assign(weekday=weekday)
              .pivot_table(index="weekday", columns="hour", values="trips", aggfunc="sum")
              .reindex(index=range(7), columns=range(24))
              .fillna(0))
    averages = totals.div(occurrences.replace(0, pd.NA), axis=0).astype(float)
    averages.index = WEEKDAYS
    return averages


def hourly_profile(by_hour: pd.DataFrame) -> pd.DataFrame:
    """Average speed (realistic trips) and card tip rate for each hour 0-23."""
    per_hour = (by_hour.groupby("hour")[["trips", "realistic_seconds", "realistic_distance",
                                         "card_tips", "card_fares"]].sum()
                .reindex(range(24), fill_value=0).rename_axis("hour").reset_index())
    hours = per_hour["realistic_seconds"] / 3600
    per_hour["avg_mph"] = (per_hour["realistic_distance"] / hours).where(hours > 0)
    per_hour["tip_pct"] = (100 * per_hour["card_tips"] / per_hour["card_fares"]).where(
        per_hour["card_fares"] > 0)
    return per_hour[["hour", "trips", "avg_mph", "tip_pct"]]


#Geography (by_zone)

def label_zones(by_zone: pd.DataFrame, zones: pd.DataFrame) -> pd.DataFrame:
    """Add zone, borough and service zone names for the pickup (pu_) and dropoff (do_)."""
    labels = zones.set_index("zone_id")[["zone_name", "borough", "service_zone"]]
    labeled = by_zone
    for side in ("pu", "do"):
        side_labels = labels.rename(columns={"zone_name": f"{side}_zone",
                                             "borough": f"{side}_borough",
                                             "service_zone": f"{side}_service_zone"})
        labeled = labeled.join(side_labels, on=f"{side}_zone_id")
    return labeled


def borough_totals(labeled: pd.DataFrame) -> pd.DataFrame:
    pickups = labeled.groupby("pu_borough")["trips"].sum().rename("pickups")
    dropoffs = labeled.groupby("do_borough")["trips"].sum().rename("dropoffs")
    totals = pd.concat([pickups, dropoffs], axis=1).fillna(0).astype(int)
    return (totals.sort_values("pickups", ascending=False)
            .rename_axis("borough").reset_index())


def borough_flows(labeled: pd.DataFrame) -> pd.DataFrame:
    """Share of trips (%) per pickup borough (rows) and dropoff borough (columns)."""
    order = borough_totals(labeled)["borough"].tolist()
    flows = labeled.pivot_table(index="pu_borough", columns="do_borough",
                                values="trips", aggfunc="sum", fill_value=0)
    flows = flows.reindex(index=order, columns=order, fill_value=0)
    total = flows.to_numpy().sum()
    return 100 * flows / total if total else flows.astype(float)


def top_zones(labeled: pd.DataFrame, side: str, n: int = 15) -> pd.DataFrame:
    """The n busiest pickup (side="pu") or dropoff (side="do") zones."""
    totals = (labeled.groupby([f"{side}_zone", f"{side}_borough"])["trips"].sum()
              .nlargest(n).reset_index())
    totals.columns = ["zone", "borough", "trips"]
    totals["share"] = 100 * totals["trips"] / labeled["trips"].sum()
    return totals


def airport_summary(labeled: pd.DataFrame) -> dict[str, float | None]:
    """Share of trips touching an airport, and the average paid with and without one."""
    is_airport = (labeled["pu_service_zone"].isin(AIRPORT_SERVICE_ZONES)
                  | labeled["do_service_zone"].isin(AIRPORT_SERVICE_ZONES))
    airport, other = labeled[is_airport], labeled[~is_airport]
    return {
        "share": _ratio(100 * airport["trips"].sum(), labeled["trips"].sum()),
        "airport_total": _ratio(airport["revenue"].sum(), airport["trips"].sum()),
        "other_total": _ratio(other["revenue"].sum(), other["trips"].sum()),
    }


def top_routes(labeled: pd.DataFrame, n: int = 20) -> pd.DataFrame:
    """The n most frequent routes, with average paid and distance (realistic trips)."""
    routes = labeled.nlargest(n, "trips").copy()
    routes["avg_total"] = routes["revenue"] / routes["trips"]
    routes["avg_distance"] = (routes["realistic_distance"] / routes["realistic_trips"]).where(
        routes["realistic_trips"] > 0)
    return routes[["pu_zone", "pu_borough", "do_zone", "do_borough",
                   "trips", "avg_total", "avg_distance"]].reset_index(drop=True)


#Payments, rate codes, vendors (by_mix)

def _by_dimension(by_mix: pd.DataFrame, key: str, names: pd.DataFrame,
                  name_column: str) -> pd.DataFrame:
    """Totals and averages per value of one dimension, with its label."""
    grouped = by_mix.groupby(key)[["trips", "total", "fare", "tip", "realistic_trips",
                                   "realistic_distance"]].sum()
    labels = names.set_index(key)[name_column]
    grouped.insert(0, "name", labels.reindex(grouped.index).fillna("Not in dimension"))
    grouped["share"] = 100 * grouped["trips"] / grouped["trips"].sum()
    grouped["avg_total"] = grouped["total"] / grouped["trips"]
    grouped["avg_fare"] = grouped["fare"] / grouped["trips"]
    grouped["avg_distance"] = (grouped["realistic_distance"]
                               / grouped["realistic_trips"]).where(grouped["realistic_trips"] > 0)
    return grouped.sort_values("trips", ascending=False).reset_index()


def payment_mix(by_mix: pd.DataFrame, payment_types: pd.DataFrame) -> pd.DataFrame:
    return _by_dimension(by_mix, "payment_type_id", payment_types, "payment_type_name")


def rate_code_mix(by_mix: pd.DataFrame, rate_codes: pd.DataFrame) -> pd.DataFrame:
    return _by_dimension(by_mix, "rate_code_id", rate_codes, "rate_code_name")


def vendor_mix(by_mix: pd.DataFrame, vendors: pd.DataFrame) -> pd.DataFrame:
    return _by_dimension(by_mix, "vendor_id", vendors, "vendor_name")


def revenue_breakdown(by_mix: pd.DataFrame) -> pd.DataFrame:
    """Each component of the amount paid: total, share and average per trip."""
    amounts = by_mix[list(REVENUE_COMPONENTS)].sum()
    breakdown = pd.DataFrame({"component": [REVENUE_COMPONENTS[c] for c in amounts.index],
                              "amount": amounts.to_numpy()})
    total = by_mix["total"].sum()
    trips = by_mix["trips"].sum()
    breakdown["share"] = 100 * breakdown["amount"] / total if total else 0.0
    breakdown["per_trip"] = breakdown["amount"] / trips if trips else 0.0
    return breakdown.sort_values("amount", ascending=False).reset_index(drop=True)


#Distributions

def distribution(distributions: pd.DataFrame, measure: str) -> pd.DataFrame:
    """One histogram ("distance", "duration" or "passengers") with readable bin labels."""
    rows = (distributions[distributions["measure"] == measure]
            .sort_values("bin").reset_index(drop=True)[["bin", "trips"]])
    rows["bin"] = rows["bin"].astype(int)
    if measure == "distance":
        rows["label"] = [f"{DISTANCE_LAST_BIN * DISTANCE_BIN_MILES:g}+" if b == DISTANCE_LAST_BIN
                         else f"{b * DISTANCE_BIN_MILES:g}" for b in rows["bin"]]
    elif measure == "duration":
        rows["label"] = [f"{DURATION_LAST_BIN * DURATION_BIN_MINUTES}+" if b == DURATION_LAST_BIN
                         else f"{b * DURATION_BIN_MINUTES}" for b in rows["bin"]]
    else:
        rows["label"] = ["Not recorded" if b == PASSENGERS_NOT_RECORDED
                         else f"{PASSENGERS_LAST_BIN}+" if b == PASSENGERS_LAST_BIN
                         else str(b) for b in rows["bin"]]
    total = rows["trips"].sum()
    rows["share"] = 100 * rows["trips"] / total if total else 0.0
    return rows[["bin", "label", "trips", "share"]]
