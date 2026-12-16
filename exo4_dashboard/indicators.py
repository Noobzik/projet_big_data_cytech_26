"""Select the rows of the dashboard indicators from the M4.4 query results.

The indicators K01 to K22 of ``docs/dashboard-indicators.md`` read the rows
that the query files of ``exo3_sql_olap/queries/`` return in one certified
``warehouse_access.read``. An indicator selects rows by the value of their
``grouping`` column, except in ``bq10_rate_codes.sql``, which has one
grouping and no such column. A global filter keeps the rows whose listed
column holds a selected value. Nothing is computed across rows: shares,
means, rates, percentiles, and sums are shown as the files return them, and
rows are only selected, ordered, or limited. Tables keep the values of
psycopg, ``decimal.Decimal`` included, and only the data of a chart turns
them into ``float``. A result that lacks a column that an indicator uses,
holds an unexpected ``grouping`` value, does not return exactly one row of
a count grouping or of the airport total, or does not return one source file
row per certified month with accepted trips raises
``warehouse_access.WarehouseError``, whose message the page shows.
"""

from dataclasses import dataclass
from decimal import Decimal

import warehouse_access

QUERY_FILES = (
    "bq01_daily_monthly_trips.sql",
    "bq02_weekday_hour_trips.sql",
    "bq03_zone_trips.sql",
    "bq04_zone_borough_flows.sql",
    "bq05_airport_trips.sql",
    "bq06_amount_components.sql",
    "bq07_payment_types.sql",
    "bq08_card_tips.sql",
    "bq09_vendors.sql",
    "bq10_rate_codes.sql",
    "bq11_trip_distributions.sql",
    "bq12_file_quality.sql",
)
AMOUNTS = ("fare_amount", "extra", "mta_tax", "tip_amount", "tolls_amount",
           "improvement_surcharge", "total_amount", "congestion_surcharge",
           "airport_fee", "cbd_congestion_fee")
COVERED_FIELDS = (
    "vendor_id", "tpep_pickup_datetime", "tpep_dropoff_datetime",
    "passenger_count", "trip_distance", "ratecode_id", "store_and_fwd_flag",
    "pu_location_id", "do_location_id", "payment_type", "fare_amount",
    "extra", "mta_tax", "tip_amount", "tolls_amount", "improvement_surcharge",
    "total_amount", "congestion_surcharge", "airport_fee",
    "cbd_congestion_fee", "request_source", "trip_duration_seconds")
ROLES = {"pickup_zone": "pickup", "pickup_borough": "pickup",
         "pickup_service_zone": "pickup", "dropoff_zone": "dropoff",
         "dropoff_borough": "dropoff", "dropoff_service_zone": "dropoff"}
COUNTS = {
    "without_date_key": ("Trips without a date key, whose pickup date is "
                         "outside the calendar"),
    "without_pickup_hour": "Trips without a pickup hour",
    "outside_source_months": ("Trips with a date key outside the source "
                              "months"),
}
DATE_KEY_COUNT = ("They are not the trips missing a required date key of the "
                  "certification table, whose pickup date the calendar "
                  "holds.")
FRACTION = Decimal("0.0001")
HIDDEN = "below 1, rounds to 1.0000"
HIDDEN_NOTE = "Below 1, although the table shows 1 at four decimals: "
KEYS = ("year_month", "source_month", "full_date", "day_name", "pickup_hour",
        "borough_name", "service_zone_name", "zone_name", "role",
        "pu_zone_name", "do_zone_name", "pu_borough_name", "do_borough_name",
        "payment_type_name", "vendor_name", "ratecode_name",
        "store_and_fwd_name", "request_source", "quality_flag", "amount")


@dataclass(frozen=True)
class Indicator:
    """One indicator of the catalog and the rows that it reads.

    Attributes
    ----------
    id, title : str
        Identifier and name of the indicator in the catalog.
    query : str
        Name of the query file whose rows it reads.
    groupings : tuple of str
        Values of ``grouping`` of the rows that it shows. Empty for
        ``bq10_rate_codes.sql``, which has no ``grouping`` column.
    counts : tuple of str
        Values of ``grouping`` of the single rows whose trip count it shows
        beside the result, never as a category.
    columns : tuple of str
        Columns that it reads, ``grouping`` excluded.
    chart : str
        Chart family of the catalog.
    labels : tuple of str
        Labels that it displays whatever the rows.
    """

    id: str
    title: str
    query: str
    groupings: tuple
    counts: tuple
    columns: tuple
    chart: str
    labels: tuple


@dataclass(frozen=True)
class Filter:
    """One global filter of the catalog.

    Attributes
    ----------
    name, title : str
        Key and name of the filter.
    names : str or None
        Column that names the code of an option, or None when the value of
        the filter column is its own name.
    reach : tuple of tuple
        ``(indicator id, grouping, column)`` of each set of rows that the
        filter reaches, with the grouping None for ``bq10_rate_codes.sql``.
        The column ``grouping`` gives the role of a ``bq03_zone_trips.sql``
        row through ``ROLES``.
    """

    name: str
    title: str
    names: str
    reach: tuple


@dataclass(frozen=True)
class Field:
    """One field of a chart.

    Attributes
    ----------
    name, title : str
        Key in the rows of the chart, and title of its axis or legend.
    type : str
        Vega-Lite type: ``quantitative``, ``nominal``, ``ordinal``, or
        ``temporal``.
    sort : tuple or None
        Order of the values on the axis or in the legend, or None for the
        default order.
    format : str or None
        Number format of a quantitative tooltip.
    """

    name: str
    title: str
    type: str
    sort: tuple = None
    format: str = None


@dataclass(frozen=True)
class Chart:
    """Data and encoding of one chart, with one row per mark.

    Attributes
    ----------
    mark : str
        ``bar``, ``line``, or ``rect``.
    rows : tuple of dict
        One row per mark, with ``float`` instead of ``decimal.Decimal`` and
        ISO dates instead of ``datetime.date``.
    x, y : Field
        Position fields.
    color, offset : Field or None
        Color field, and field that places bars side by side.
    detail : Field or None
        Field that splits a line into separate segments, without a color.
    stacked : bool
        Whether the bars stack. Only K10 and K14 stack.
    tooltip : tuple of Field
        Fields shown on hover.
    """

    mark: str
    rows: tuple
    x: Field
    y: Field
    color: Field = None
    offset: Field = None
    detail: Field = None
    stacked: bool = False
    tooltip: tuple = ()

    @property
    def keys(self):
        """Return the fields that identify one mark.

        Returns
        -------
        tuple of str
            Names of the position, color, offset, and detail fields that are
            not quantitative.
        """
        fields = (self.x, self.y, self.color, self.offset, self.detail)
        return tuple(dict.fromkeys(
            field.name for field in fields
            if field is not None and field.type != "quantitative"))


@dataclass(frozen=True)
class Table:
    """Rows of one table, with the values of the query file.

    Attributes
    ----------
    title : str
        Title shown above the table.
    rows : tuple of dict
        Rows as returned, with each ``<measure>_incomplete`` written
        ``incomplete`` or ``complete``.
    """

    title: str
    rows: tuple


@dataclass(frozen=True)
class View:
    """What the page shows for one indicator.

    Attributes
    ----------
    indicator : Indicator
        The indicator.
    notes : tuple of str
        Labels, counts beside the result, and the filters that reach it.
    charts : tuple of Chart
        Charts, each with one row per mark.
    tables : tuple of Table
        Tables of the rows, with the values as returned.
    """

    indicator: Indicator
    notes: tuple
    charts: tuple
    tables: tuple


def _amounts(*suffixes):
    return tuple(f"{amount}_{suffix}" for amount in AMOUNTS
                 for suffix in suffixes)


def _distributions():
    columns = ["trips"]
    for field in ("trip_distance", "trip_duration_seconds"):
        columns += [f"{field}_{suffix}" for suffix in
                    ("mean", "median", "p90", "coverage", "zero_trips")]
    return tuple(columns + [
        "speed_mph_mean", "speed_mph_median", "speed_mph_coverage",
        "fare_per_mile", "fare_per_mile_coverage", "passenger_count_mean",
        "passenger_count_coverage", "passenger_count_zero_trips",
        "passenger_count_null_trips", "above_review_marker_trips"])


FLOW_MEASURES = ("is_geographic", "trips", "trip_distance_mean",
                 "trip_distance_coverage", "above_review_marker_trips",
                 "total_amount_mean", "total_amount_coverage")
AIRPORT_MEASURES = ("trips", "airport_fee_sum", "airport_fee_coverage",
                    "airport_fee_incomplete", "total_amount_mean",
                    "total_amount_coverage")
TIP_MEASURES = ("card_trips", "usable_trips", "tip_rate_coverage",
                "tip_rate", "tipped_share")
ZONES = "bq03_zone_trips.sql"
TOTAL = ("bq05_airport_trips.sql", "total")
SOURCE_FILES = ("bq12_file_quality.sql", "source_month")
AMOUNT_LABELS = ("total_amount excludes cash tips and is not the sum of the "
                 "components.",
                 "Each sum shows its coverage, and the word incomplete when "
                 "its coverage is below 1.")
SEPARATE = "The (missing) and (unrecognized) groups are shown apart."

INDICATORS = {indicator.id: indicator for indicator in (
    Indicator("K01", "Trips per pickup day", "bq01_daily_monthly_trips.sql",
              ("day",), ("without_date_key",),
              ("date_key", "full_date", "year_month", "trips"), "Line",
              ("The line breaks between two shown days that are not "
               "consecutive, such as around a pickup month that the filter "
               "removes.",)),
    Indicator("K02", "Trips per pickup month",
              "bq01_daily_monthly_trips.sql", ("month",),
              ("without_date_key",), ("year_month", "trips"), "Bar", ()),
    Indicator("K03", "Mean trips per weekday and pickup hour",
              "bq02_weekday_hour_trips.sql", ("weekday_hour",),
              ("without_date_key", "outside_source_months"),
              ("iso_day_of_week", "day_name", "is_weekend", "pickup_hour",
               "trips", "days", "trips_per_day"), "Heatmap", ()),
    Indicator("K04", "Trips per geographic zone, for each role", ZONES,
              ("pickup_zone", "dropoff_zone"), (),
              ("location_id", "zone_name", "is_geographic", "trips",
               "trips_share"), "Bar of the zones ranked by trips",
              ("Geographic zones only. The zones that are not geographic "
               "appear in K06.",
               "A geographic zone without trips has no row and no bar.",
               "trips_share divides by all trips of the role, so the shares "
               "of the geographic zones add up to less than 1.")),
    Indicator("K05", "Trips per borough and per service zone, for each role",
              ZONES, ("pickup_borough", "dropoff_borough",
                      "pickup_service_zone", "dropoff_service_zone"), (),
              ("borough_id", "borough_name", "service_zone_id",
               "service_zone_name", "trips", "trips_share"), "Bar",
              ("The boroughs Unknown and N/A hold only the zones that are "
               "not geographic, which K06 lists.",
               "The (missing) and (unrecognized) groups appear when the file "
               "returns them.",
               "trips_share divides by all trips of the role at the same "
               "level.")),
    Indicator("K06", "Trips of the zones that are not geographic and of "
              "missing or unrecognized keys", ZONES,
              ("pickup_zone", "dropoff_zone"), (),
              ("location_id", "zone_name", "is_geographic", "trips",
               "trips_share"), "Table",
              ("Not geographic, kept out of the zone bars of K04.",
               "A group without trips has no row, not a returned 0.")),
    Indicator("K07", "Busiest zone-to-zone flows",
              "bq04_zone_borough_flows.sql", ("zone_flow",), (),
              ("pu_location_id", "pu_zone_name", "do_location_id",
               "do_zone_name") + FLOW_MEASURES, "Table",
              ("Coverage beside each mean.",
               "A flow with a zone that is not geographic has is_geographic "
               "false and no mean distance.")),
    Indicator("K08", "Borough-to-borough flows",
              "bq04_zone_borough_flows.sql", ("borough_flow",), (),
              ("pu_borough_id", "pu_borough_name", "do_borough_id",
               "do_borough_name") + FLOW_MEASURES, "Heatmap",
              ("The flows of the boroughs Unknown and N/A are not "
               "geographic and are shown apart, in their own table.",
               "Coverage beside each mean.")),
    Indicator("K09", "Airport trips and fees", "bq05_airport_trips.sql",
              ("airport_role", "total"), (),
              ("location_id", "zone_name", "role") + AIRPORT_MEASURES, "Bar",
              ("Each fee sum shows its coverage, and the word incomplete "
               "when airport_fee_incomplete is true.",
               "Pickup and drop-off rows overlap and are never added: a trip "
               "with an airport at both ends counts in both roles.",
               "The total row counts each eligible trip once, has no role, "
               "and stays visible whatever the role filter. It is not the "
               "sum of the role rows.")),
    Indicator("K10", "Rate codes of the airport trips",
              "bq05_airport_trips.sql", ("airport_role_ratecode",), (),
              ("location_id", "zone_name", "role", "ratecode_id",
               "ratecode_name", "trips"), "Bar, stacked by rate code",
              ("The bars stack the rate codes within one airport zone and "
               "role only.",
               "The (missing) and (unrecognized) rate codes are shown "
               "apart.")),
    Indicator("K11", "Amounts per pickup month",
              "bq06_amount_components.sql", ("month",),
              ("without_date_key",),
              ("year_month", "trips") + _amounts(
                  "sum", "coverage", "incomplete"), "Bar", AMOUNT_LABELS),
    Indicator("K12", "Amounts per pickup hour and per pickup borough",
              "bq06_amount_components.sql", ("pickup_hour", "pickup_borough"),
              ("without_pickup_hour",),
              ("pickup_hour", "borough_id", "borough_name", "trips")
              + _amounts("sum", "coverage", "incomplete"),
              "Line for hours, bar for boroughs", AMOUNT_LABELS),
    Indicator("K13", "Trips and receipts per payment type",
              "bq07_payment_types.sql", ("payment_type",), (),
              ("payment_type", "payment_type_name", "trips", "trips_share",
               "total_amount_sum", "total_amount_coverage",
               "total_amount_incomplete"), "Bar",
              ("Flex Fare (0) and Unknown (5) are documented codes.",
               SEPARATE)),
    Indicator("K14", "Payment type shares per pickup month",
              "bq07_payment_types.sql", ("payment_type_month",),
              ("without_date_key",),
              ("payment_type", "payment_type_name", "year_month", "trips",
               "trips_share"), "Bar, stacked by payment type within each "
              "month",
              ("trips_share divides by the trips of the same month over "
               "every payment type.",
               "The payment type filter keeps the shares as returned, so a "
               "month reaches 1 only when every payment type with trips in "
               "that month is selected.")),
    Indicator("K15", "Card tip rate and share of trips with a tip",
              "bq08_card_tips.sql", ("pickup_hour", "pickup_borough"),
              ("without_pickup_hour",),
              ("pickup_hour", "borough_id", "borough_name") + TIP_MEASURES,
              "Line for hours, bar for boroughs",
              ("Card trips only.",
               "The tip rate is a ratio of sums, not a mean of rates, with "
               "tip_rate_coverage beside it.",
               "tipped_share is a share of the usable trips, not of the card "
               "trips.")),
    Indicator("K16", "Vendor comparison", "bq09_vendors.sql",
              ("vendor", "vendor_store_and_fwd"), (),
              ("vendor_id", "vendor_name", "store_and_fwd_flag",
               "store_and_fwd_name", "trips", "total_amount_sum",
               "total_amount_coverage", "total_amount_incomplete",
               "store_and_fwd_flag_coverage", "flagged_trips"), "Table",
              ("store_and_fwd_flag is missing on Flex Fare trips, so its "
               "coverage is shown.", SEPARATE,
               "A vendor and store-and-forward value without trips has no "
               "row.")),
    Indicator("K17", "Vendor trips per pickup month", "bq09_vendors.sql",
              ("vendor_month",), ("without_date_key",),
              ("vendor_id", "vendor_name", "year_month", "trips"), "Bar", ()),
    Indicator("K18", "Trips, fares, and distances per rate code",
              "bq10_rate_codes.sql", (), (),
              ("ratecode_id", "ratecode_name", "trips", "fare_amount_mean",
               "fare_amount_coverage", "trip_distance_mean",
               "trip_distance_coverage", "above_review_marker_trips"),
              "Table, with a bar of trips",
              ("Code 99 is shown apart from (missing).",
               "Means include zeros and the distances above the review "
               "marker.")),
    Indicator("K19", "Distance, duration, speed, and passenger "
              "distributions", "bq11_trip_distributions.sql",
              ("month", "pickup_borough"), ("without_date_key",),
              ("year_month", "borough_id", "borough_name")
              + _distributions(), "Table",
              ("Means include zeros and show their count.",
               "The median and the 90th percentile are beside the means of "
               "trip_distance and trip_duration_seconds, the median alone "
               "beside the mean speed, and no percentile for "
               "passenger_count.",
               "Fare per mile is a ratio of sums, with its coverage.",
               "Each measure shows its coverage.")),
    Indicator("K20", "Flags per source file", "bq12_file_quality.sql",
              ("source_month", "source_month_flag"), (),
              ("source_month", "trips", "flagged_trips",
               "pickup_without_date_key_trips", "quality_flag",
               "flag_occurrences"), "Table",
              ("Grouped by source file, not by pickup month, over the "
               "accepted trips only.",
               "pickup_without_date_key_trips counts the trips with a pickup "
               "but no date key, whose pickup date is outside the calendar. "
               + DATE_KEY_COUNT,
               "A flag without occurrence in a file has no row, which the "
               "table shows as 0 occurrences.")),
    Indicator("K21", "Coverage of the nullable fields per source file and "
              "payment code", "bq12_file_quality.sql",
              ("source_month_payment_type",), (),
              ("source_month", "payment_type", "payment_type_name", "trips")
              + tuple(f"{field}_coverage" for field in COVERED_FIELDS),
              "Heatmap",
              ("A field is incomplete below a coverage of 1, read from the "
               "exact value.",
               "A payment code without trips in a file has no row and no "
               "cell.",
               "A NULL coverage, such as request_source_coverage of a file "
               "without a request_source column, has no cell: it is neither "
               "a coverage of 0 nor NULL values.")),
    Indicator("K22", "Request source codes per source file",
              "bq12_file_quality.sql", ("source_month_request_source",), (),
              ("source_month", "request_source", "trips"), "Table",
              ("A file without a request_source column has no row.",
               "The row with a NULL request_source counts actual NULL "
               "values.",
               "A code without trips in a file has no row.")),
)}

FILTERS = (
    Filter("pickup_month", "Pickup month", None, (
        ("K01", "day", "year_month"), ("K02", "month", "year_month"),
        ("K11", "month", "year_month"),
        ("K14", "payment_type_month", "year_month"),
        ("K17", "vendor_month", "year_month"),
        ("K19", "month", "year_month"))),
    Filter("source_file", "Source file", None, (
        ("K20", "source_month", "source_month"),
        ("K20", "source_month_flag", "source_month"),
        ("K21", "source_month_payment_type", "source_month"),
        ("K22", "source_month_request_source", "source_month"))),
    Filter("pickup_borough", "Pickup borough", None, (
        ("K12", "pickup_borough", "borough_name"),
        ("K15", "pickup_borough", "borough_name"),
        ("K19", "pickup_borough", "borough_name"))),
    Filter("role", "Role", None, tuple(
        (indicator, grouping, "grouping")
        for indicator in ("K04", "K05", "K06")
        for grouping in INDICATORS[indicator].groupings) + (
        ("K09", "airport_role", "role"),
        ("K10", "airport_role_ratecode", "role"))),
    Filter("payment_type", "Payment type", "payment_type_name", (
        ("K13", "payment_type", "payment_type"),
        ("K14", "payment_type_month", "payment_type"),
        ("K21", "source_month_payment_type", "payment_type"))),
    Filter("vendor", "Vendor", "vendor_name", (
        ("K16", "vendor", "vendor_id"),
        ("K16", "vendor_store_and_fwd", "vendor_id"),
        ("K17", "vendor_month", "vendor_id"))),
    Filter("rate_code", "Rate code", "ratecode_name", (
        ("K18", None, "ratecode_id"),)),
)


def columns(query):
    """Return the columns that the indicators and filters read in a file.

    Parameters
    ----------
    query : str
        Name of a query file of ``QUERY_FILES``.

    Returns
    -------
    list of str
        Sorted column names, ``grouping`` included when the file has it.
    """
    found = {"grouping"} if query != "bq10_rate_codes.sql" else set()
    for indicator in INDICATORS.values():
        if indicator.query == query:
            found.update(indicator.columns)
    for filter_ in FILTERS:
        for indicator, _, column in filter_.reach:
            if INDICATORS[indicator].query == query:
                found.add(column)
                if filter_.names:
                    found.add(filter_.names)
    return sorted(found)


def groupings(query):
    """Return the ``grouping`` values that the indicators read in a file.

    Parameters
    ----------
    query : str
        Name of a query file of ``QUERY_FILES``.

    Returns
    -------
    dict of str to bool
        Each value, mapped to True for a count grouping or the ``total``
        grouping of ``bq05_airport_trips.sql``, which return one row, even
        without trips. Empty for ``bq10_rate_codes.sql``.
    """
    found = {}
    for indicator in INDICATORS.values():
        if indicator.query == query:
            found.update(dict.fromkeys(indicator.groupings, False))
            found.update(dict.fromkeys(indicator.counts, True))
    if query == TOTAL[0]:
        found[TOTAL[1]] = True
    return found


def check(results, months):
    """Check that the results hold every column, grouping, and row used.

    Parameters
    ----------
    results : dict of str to warehouse_access.QueryResult
        Result of each query file, by file name.
    months : sequence of str
        Certified months with accepted trips. Each has exactly one
        ``source_month`` row in ``bq12_file_quality.sql``, and no other
        month has one. A certified month without accepted trips has no row.

    Raises
    ------
    warehouse_access.WarehouseError
        If a query file of ``QUERY_FILES`` has no result, if a result lacks
        a column that an indicator or a filter reads, if a ``grouping``
        value is not one that an indicator reads, if a count grouping or
        the ``total`` grouping of ``bq05_airport_trips.sql`` does not have
        exactly one row, or if the ``source_month`` rows of
        ``bq12_file_quality.sql`` are not one per month of ``months``. The
        message names the file and the column or the grouping. Groupings
        without a row, such as the airport roles or the flags of a file,
        pass.
    """
    for query in QUERY_FILES:
        if query not in results:
            raise warehouse_access.WarehouseError(
                f"the result of {query} is missing")
        result = results[query]
        for column in columns(query):
            if column not in result.columns:
                raise warehouse_access.WarehouseError(
                    f"{query} returns no column {column}")
        expected = groupings(query)
        if not expected:
            continue
        index = result.columns.index("grouping")
        found = [row[index] for row in result.rows]
        for value in found:
            if value not in expected:
                raise warehouse_access.WarehouseError(
                    f"{query} returns the unexpected value {value!r} in the "
                    "column grouping")
        for value, single in expected.items():
            if single and found.count(value) != 1:
                raise warehouse_access.WarehouseError(
                    f"{query} returns {found.count(value)} rows of "
                    f"{value!r} in the column grouping, not one")
    query, grouping = SOURCE_FILES
    found = [row["source_month"] for row in
             _records(results, query, grouping, ("source_month",))]
    for month in dict.fromkeys(list(months) + found):
        if month not in months:
            raise warehouse_access.WarehouseError(
                f"{query} returns a row of {month} in the grouping "
                f"{grouping}, which is not a certified month with accepted "
                "trips")
        if found.count(month) != 1:
            raise warehouse_access.WarehouseError(
                f"{query} returns {found.count(month)} rows of {month} in "
                f"the grouping {grouping}, not one")


def _records(results, query, grouping, needed):
    result = results[query]
    for column in needed:
        if column not in result.columns:
            raise warehouse_access.WarehouseError(
                f"{query} returns no column {column}")
    rows = (dict(zip(result.columns, row)) for row in result.rows)
    if grouping is None:
        return list(rows)
    return [row for row in rows if row["grouping"] == grouping]


def _value(column, row):
    if column == "grouping":
        return ROLES[row["grouping"]]
    return row[column]


def label(value, name=None):
    """Return the text of a code and its name.

    Parameters
    ----------
    value : object
        Code, or None for a NULL value.
    name : str, optional
        Name of the code, such as ``(missing)``.

    Returns
    -------
    str
        ``<value> <name>``, the name alone for a NULL value, the value alone
        without a name, or ``NULL``.
    """
    if value is None:
        return name or "NULL"
    if name is None:
        return str(value)
    return f"{value} {name}"


def options(results):
    """Return the options of each global filter from the returned rows.

    Parameters
    ----------
    results : dict of str to warehouse_access.QueryResult
        Result of each query file, by file name.

    Returns
    -------
    dict of str to tuple
        For each filter name, ``(label, value)`` pairs in the order in which
        the rows return them, NULL, ``(missing)``, and ``(unrecognized)``
        included.
    """
    found = {}
    for filter_ in FILTERS:
        values = {}
        names = (filter_.names,) if filter_.names else ()
        for indicator, grouping, column in filter_.reach:
            for row in _records(results, INDICATORS[indicator].query,
                                grouping, (column,) + names):
                value = _value(column, row)
                if value not in values:
                    values[value] = label(
                        value, row[filter_.names] if names else None)
        found[filter_.name] = tuple((text, value)
                                    for value, text in values.items())
    return found


def select(results, indicator, grouping=None, selection=None):
    """Return the rows of one grouping of an indicator, filtered.

    Parameters
    ----------
    results : dict of str to warehouse_access.QueryResult
        Result of each query file, by file name.
    indicator : str
        Identifier of the indicator, such as ``K01``.
    grouping : str, optional
        Value of ``grouping`` of the rows. None for ``bq10_rate_codes.sql``.
    selection : dict of str to set, optional
        Selected values of each filter, by filter name. A filter without an
        entry keeps every row.

    Returns
    -------
    list of dict
        Rows in the order of the file, with the values as returned.

    Raises
    ------
    warehouse_access.WarehouseError
        If the result lacks a column of the indicator or of a filter.
    """
    spec = INDICATORS[indicator]
    selection = selection or {}
    reached = [(filter_.name, column) for filter_ in FILTERS
               for key, part, column in filter_.reach
               if key == indicator and part == grouping]
    rows = _records(results, spec.query, grouping,
                    spec.columns + tuple(column for _, column in reached))
    for name, column in reached:
        if name in selection:
            rows = [row for row in rows
                    if _value(column, row) in selection[name]]
    return rows


def count(results, indicator, grouping):
    """Return the trip count of a count grouping of an indicator.

    Parameters
    ----------
    results : dict of str to warehouse_access.QueryResult
        Result of each query file, by file name.
    indicator : str
        Identifier of the indicator.
    grouping : str
        ``without_date_key``, ``without_pickup_hour``, or
        ``outside_source_months``.

    Returns
    -------
    int
        The count of its single row, as returned.

    Raises
    ------
    warehouse_access.WarehouseError
        If the grouping does not have exactly one row.
    """
    query = INDICATORS[indicator].query
    column = "card_trips" if query == "bq08_card_tips.sql" else "trips"
    rows = _records(results, query, grouping, (column,))
    if len(rows) != 1:
        raise warehouse_access.WarehouseError(
            f"{query} returns {len(rows)} rows of {grouping!r} in the column "
            "grouping, not one")
    return rows[0][column]


def fraction(value):
    """Return a fraction with four decimals, never 1.0000 below 1.

    Parameters
    ----------
    value : decimal.Decimal or float or None
        Fraction as returned.

    Returns
    -------
    str
        The fraction rounded to four decimals, ``below 1, rounds to 1.0000``
        when the rounding would hide a value below 1, or ``NULL``.
    """
    if value is None:
        return "NULL"
    exact = Decimal(value)
    shown = exact.quantize(FRACTION)
    if shown == 1 and exact < 1:
        return HIDDEN
    return str(shown)


def status(flag):
    """Return the word of an ``_incomplete`` value.

    Parameters
    ----------
    flag : bool or None
        Value of a ``<measure>_incomplete`` column.

    Returns
    -------
    str or None
        ``incomplete``, ``complete``, or None for a NULL value.
    """
    if flag is None:
        return None
    return "incomplete" if flag else "complete"


def reach(indicator):
    """Return the note that says which global filters reach an indicator.

    Parameters
    ----------
    indicator : str
        Identifier of the indicator.

    Returns
    -------
    str
        The filters that reach it and their rows, the counts beside the
        result that no filter reaches, and the filters that do not reach
        it.
    """
    spec = INDICATORS[indicator]
    reached, missed = [], []
    for filter_ in FILTERS:
        parts = [part for key, part, _ in filter_.reach if key == indicator]
        if parts == [None]:
            reached.append(f"{filter_.title.lower()} on every row")
        elif parts:
            reached.append(f"{filter_.title.lower()} on the "
                           f"{', '.join(dict.fromkeys(parts))} rows")
        else:
            missed.append(filter_.title.lower())
    if not reached:
        return "No global filter reaches this indicator."
    note = "Filtered by " + "; ".join(reached) + "."
    if spec.counts:
        note += " No filter reaches the counts beside the result."
    return note + " Not filtered by " + ", ".join(missed) + "."


def _payment(row):
    return label(row["payment_type"], row["payment_type_name"])


def hidden(rows):
    """Return the coverages below 1 that four decimals show as 1.0000.

    Parameters
    ----------
    rows : sequence of dict
        Rows of a table.

    Returns
    -------
    list of str
        Each column whose name ends with ``coverage`` and whose value is such
        a coverage, with the values of the columns of ``KEYS`` that its row
        holds.
    """
    return [f"{column} of "
            f"{', '.join(str(row[key]) for key in KEYS if key in row)}"
            for row in rows for column, value in row.items()
            if column.endswith("coverage") and fraction(value) == HIDDEN]


def _plain(value):
    if isinstance(value, Decimal):
        return float(value)
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def _table(title, rows, shown):
    return Table(title, tuple(
        {column: status(row[column]) if column.endswith("_incomplete")
         else row[column] for column in shown}
        for row in rows))


def _chart(mark, rows, x, y, **encoding):
    names = {x.name, y.name}
    for key in ("color", "offset", "detail"):
        if encoding.get(key) is not None:
            names.add(encoding[key].name)
    for field in encoding.get("tooltip", ()):
        names.add(field.name)
    return Chart(mark, tuple({name: _plain(row[name]) for name in names}
                             for row in rows), x, y, **encoding)


def _named(row, code, name):
    return dict(row, **{f"{name}_label": label(row[code], row[name])})


def _texts(row, *fractions):
    return dict(row, **{f"{column}_text": fraction(row[column])
                        for column in fractions})


def _order(rows, column):
    return tuple(dict.fromkeys(row[column] for row in rows))


def _counts(results, indicator):
    notes = []
    for grouping in INDICATORS[indicator].counts:
        text = COUNTS[grouping]
        if indicator == "K15":
            text = "Card trips without a pickup hour"
        note = f"{text}: {count(results, indicator, grouping):,}."
        if grouping == "without_date_key":
            note += " " + DATE_KEY_COUNT
        notes.append(note)
    return notes


def _incomplete(rows, measure, key):
    groups = [str(row[key]) for row in rows if row[f"{measure}_incomplete"]]
    if not groups:
        return []
    return [f"{measure}_sum is incomplete, with a coverage below 1, for: "
            f"{', '.join(groups)}."]


COUNT = Field("trips", "Trips", "quantitative", format=",d")
ROLE = Field("role", "Role", "nominal", ("pickup", "dropoff"))
MONTH = Field("year_month", "Pickup month", "ordinal")
SHARE = Field("trips_share_text", "trips_share", "nominal")


def _segments(rows):
    segment, previous, found = 0, None, []
    for row in rows:
        day = row["full_date"]
        if previous is not None and (day - previous).days != 1:
            segment += 1
        previous = day
        found.append(dict(row, segment=segment,
                          full_date_text=day.isoformat()))
    return found


def _k01(results, selection, **_):
    rows = select(results, "K01", "day", selection)
    day = Field("full_date", "Pickup day", "temporal")
    chart = _chart("line", _segments(rows), day, COUNT,
                   detail=Field("segment", "Consecutive days", "nominal"),
                   tooltip=(Field("full_date_text", "Day", "nominal"), COUNT))
    return [chart], [_table("Rows of the grouping day", rows,
                            INDICATORS["K01"].columns)], []


def _k02(results, selection, **_):
    rows = select(results, "K02", "month", selection)
    chart = _chart("bar", rows, MONTH, COUNT, tooltip=(MONTH, COUNT))
    return [chart], [_table("Rows of the grouping month", rows,
                            INDICATORS["K02"].columns)], []


def _k03(results, selection, months=(), **_):
    rows = select(results, "K03", "weekday_hour", selection)
    day = Field("day_name", "Weekday", "ordinal", _order(rows, "day_name"))
    hour = Field("pickup_hour", "Pickup hour", "ordinal")
    mean = Field("trips_per_day", "Mean trips per day", "quantitative",
                 format=",.2f")
    chart = _chart("rect", rows, hour, day, color=mean, tooltip=(
        day, hour, COUNT, Field("days", "Days", "quantitative"), mean))
    note = (f"Mean trips per calendar day of the {len(months)} source "
            f"months: {', '.join(months)}.")
    return [chart], [_table("Rows of the grouping weekday_hour", rows,
                            INDICATORS["K03"].columns)], [note]


def _k04(results, selection, zones=20, **_):
    charts, tables = [], []
    share = Field("trips_share_text", "Share of the trips of the role",
                  "nominal")
    for grouping in INDICATORS["K04"].groupings:
        rows = [row for row in select(results, "K04", grouping, selection)
                if row["is_geographic"] is True]
        if not rows:
            continue
        ranked = sorted(rows, key=lambda row: -row["trips"])
        shown = [_texts(_named(row, "location_id", "zone_name"),
                        "trips_share") for row in ranked[:zones]]
        zone = Field("zone_name_label", f"Zone, {ROLES[grouping]}",
                     "nominal", _order(shown, "zone_name_label"))
        charts.append(_chart("bar", shown, COUNT, zone,
                             tooltip=(zone, COUNT, share)))
        tables.append(_table(
            f"The {len(rows)} geographic rows of {grouping}, ranked by "
            f"trips. The bars show the first {len(shown)}", ranked,
            INDICATORS["K04"].columns))
    return charts, tables, []


def _k05(results, selection, **_):
    charts, tables = [], []
    for level in ("borough", "service_zone"):
        rows = []
        for role in ("pickup", "dropoff"):
            rows += [_texts(dict(row, role=role), "trips_share")
                     for row in select(results, "K05", f"{role}_{level}",
                                       selection)]
        if not rows:
            continue
        name = Field(f"{level}_name", level.replace("_", " ").capitalize(),
                     "nominal", _order(rows, f"{level}_name"))
        charts.append(_chart("bar", rows, name, COUNT, color=ROLE,
                             offset=ROLE, tooltip=(name, ROLE, COUNT, SHARE)))
        tables.append(_table(
            f"Rows of the groupings pickup_{level} and dropoff_{level}",
            rows, ("role", f"{level}_id", f"{level}_name", "trips",
                   "trips_share")))
    return charts, tables, []


def _k06(results, selection, **_):
    rows = []
    for grouping in INDICATORS["K06"].groupings:
        rows += [dict(row, role=ROLES[grouping])
                 for row in select(results, "K06", grouping, selection)
                 if row["is_geographic"] is not True]
    return [], [_table("Zone rows whose is_geographic is not true", rows,
                       ("role", "location_id", "zone_name", "is_geographic",
                        "trips", "trips_share"))], []


def _k07(results, selection, flows=10, **_):
    rows = select(results, "K07", "zone_flow", selection)
    note = (f"The first {min(flows, len(rows))} of the {len(rows):,} "
            "zone_flow rows, in the order of the file: trips descending.")
    return [], [_table("Busiest rows of the grouping zone_flow", rows[:flows],
                       INDICATORS["K07"].columns)], [note]


FLOW_TOOLTIP = (
    Field("trip_distance_mean", "Mean trip_distance", "quantitative",
          format=",.2f"),
    Field("trip_distance_coverage_text", "trip_distance_coverage", "nominal"),
    Field("total_amount_mean", "Mean total_amount, USD", "quantitative",
          format=",.2f"),
    Field("total_amount_coverage_text", "total_amount_coverage", "nominal"))


def _k08(results, selection, **_):
    rows = select(results, "K08", "borough_flow", selection)
    geographic = [_texts(row, "trip_distance_coverage",
                         "total_amount_coverage")
                  for row in rows if row["is_geographic"] is True]
    names = _order(geographic, "pu_borough_name")
    pickup = Field("pu_borough_name", "Pickup borough", "nominal", names)
    dropoff = Field("do_borough_name", "Drop-off borough", "nominal", names)
    charts = [_chart("rect", geographic, dropoff, pickup, color=COUNT,
                     tooltip=(pickup, dropoff, COUNT) + FLOW_TOOLTIP)]
    shown = INDICATORS["K08"].columns
    return charts, [
        _table("Geographic rows of the grouping borough_flow", geographic,
               shown),
        _table("Rows of the grouping borough_flow that are not geographic",
               [row for row in rows if row["is_geographic"] is not True],
               shown)], []


def _k09(results, selection, **_):
    rows = [dict(_texts(row, "airport_fee_coverage", "total_amount_coverage"),
                 airport_fee_status=status(row["airport_fee_incomplete"]),
                 place=f"{row['zone_name']} {row['role']}")
            for row in select(results, "K09", "airport_role", selection)]
    total = [dict(row, place="the total row")
             for row in select(results, "K09", "total", selection)]
    zone = Field("zone_name", "Airport zone", "nominal",
                 _order(rows, "zone_name"))
    fee = Field("airport_fee_sum", "airport_fee_sum, USD", "quantitative",
                format=",.2f")
    tooltip = (zone, ROLE, COUNT, fee,
               Field("airport_fee_coverage_text", "airport_fee_coverage",
                     "nominal"),
               Field("airport_fee_status", "airport_fee_sum", "nominal"),
               Field("total_amount_mean", "Mean total_amount, USD",
                     "quantitative", format=",.2f"),
               Field("total_amount_coverage_text", "total_amount_coverage",
                     "nominal"))
    charts = [_chart("bar", rows, zone, measure, color=ROLE, offset=ROLE,
                     tooltip=tooltip)
              for measure in (COUNT, fee)] if rows else []
    return charts, [
        _table("Rows of the grouping airport_role", rows,
               INDICATORS["K09"].columns),
        _table("Row of the grouping total, each eligible trip counted once",
               total, AIRPORT_MEASURES)], _incomplete(
        rows + total, "airport_fee", "place")


def _k10(results, selection, **_):
    every = [_named(row, "ratecode_id", "ratecode_name")
             for row in select(results, "K10", "airport_role_ratecode")]
    shown = [dict(_named(row, "ratecode_id", "ratecode_name"),
                  place=f"{row['zone_name']}, {row['role']}")
             for row in select(results, "K10", "airport_role_ratecode",
                               selection)]
    place = Field("place", "Airport zone and role", "nominal",
                  _order(shown, "place"))
    code = Field("ratecode_name_label", "Rate code", "nominal",
                 _order(every, "ratecode_name_label"))
    charts = [_chart("bar", shown, place, COUNT, color=code, stacked=True,
                     tooltip=(place, code, COUNT))] if shown else []
    return charts, [_table("Rows of the grouping airport_role_ratecode",
                           shown, INDICATORS["K10"].columns)], []


def _amount_rows(rows, key):
    return [{key: row[key], "amount": amount, "sum": row[f"{amount}_sum"],
             "coverage": row[f"{amount}_coverage"],
             "status": status(row[f"{amount}_incomplete"])}
            for row in rows for amount in AMOUNTS]


def _amount_chart(mark, rows, x, amount):
    data = [dict(row, coverage_text=fraction(row[f"{amount}_coverage"]),
                 status=status(row[f"{amount}_incomplete"])) for row in rows]
    y = Field(f"{amount}_sum", f"{amount}_sum, USD", "quantitative",
              format=",.2f")
    return _chart(mark, data, x, y, tooltip=(
        x, y, Field("coverage_text", f"{amount}_coverage", "nominal"),
        Field("status", f"{amount}_sum", "nominal")))


AMOUNT_COLUMNS = ("amount", "sum", "coverage", "status")


def _k11(results, selection, amount="total_amount", **_):
    rows = select(results, "K11", "month", selection)
    charts = [_amount_chart("bar", rows, MONTH, amount)] if rows else []
    return charts, [_table(
        "Rows of the grouping month, one row per amount",
        _amount_rows(rows, "year_month"), ("year_month",) + AMOUNT_COLUMNS)], (
        _incomplete(rows, amount, "year_month"))


def _k12(results, selection, amount="total_amount", **_):
    hours = select(results, "K12", "pickup_hour", selection)
    boroughs = select(results, "K12", "pickup_borough", selection)
    charts = [_amount_chart("line", hours, Field(
        "pickup_hour", "Pickup hour", "ordinal"), amount)]
    if boroughs:
        charts.append(_amount_chart("bar", boroughs, Field(
            "borough_name", "Pickup borough", "nominal",
            _order(boroughs, "borough_name")), amount))
    return charts, [
        _table("Rows of the grouping pickup_hour, one row per amount",
               _amount_rows(hours, "pickup_hour"),
               ("pickup_hour",) + AMOUNT_COLUMNS),
        _table("Rows of the grouping pickup_borough, one row per amount",
               _amount_rows(boroughs, "borough_name"),
               ("borough_name",) + AMOUNT_COLUMNS)], (
        _incomplete(hours, amount, "pickup_hour")
        + _incomplete(boroughs, amount, "borough_name"))


def _k13(results, selection, **_):
    rows = [dict(_texts(_named(row, "payment_type", "payment_type_name"),
                        "trips_share", "total_amount_coverage"),
                 status=status(row["total_amount_incomplete"]))
            for row in select(results, "K13", "payment_type", selection)]
    code = Field("payment_type_name_label", "Payment type", "nominal",
                 _order(rows, "payment_type_name_label"))
    charts = [_chart("bar", rows, code, COUNT, tooltip=(
        code, COUNT, SHARE,
        Field("total_amount_sum", "total_amount_sum, USD", "quantitative",
              format=",.2f"),
        Field("total_amount_coverage_text", "total_amount_coverage",
              "nominal"),
        Field("status", "total_amount_sum", "nominal")))] if rows else []
    return charts, [_table("Rows of the grouping payment_type", rows,
                           INDICATORS["K13"].columns)], _incomplete(
        rows, "total_amount", "payment_type_name_label")


def _k14(results, selection, **_):
    every = [_named(row, "payment_type", "payment_type_name")
             for row in select(results, "K14", "payment_type_month")]
    rows = [_texts(_named(row, "payment_type", "payment_type_name"),
                   "trips_share")
            for row in select(results, "K14", "payment_type_month",
                              selection)]
    code = Field("payment_type_name_label", "Payment type", "nominal",
                 _order(every, "payment_type_name_label"))
    share = Field("trips_share", "trips_share, stacked", "quantitative")
    charts = [_chart("bar", rows, MONTH, share, color=code, stacked=True,
                     tooltip=(MONTH, code, COUNT, SHARE))] if rows else []
    return charts, [_table("Rows of the grouping payment_type_month", rows,
                           INDICATORS["K14"].columns)], []


def _tip_rows(rows, key):
    return [{key: row[key], "measure": measure, "value": row[measure],
             "value_text": fraction(row[measure]),
             "tip_rate_coverage_text": fraction(row["tip_rate_coverage"])}
            for row in rows for measure in ("tip_rate", "tipped_share")]


def _k15(results, selection, **_):
    hours = select(results, "K15", "pickup_hour", selection)
    boroughs = select(results, "K15", "pickup_borough", selection)
    measure = Field("measure", "Measure", "nominal",
                    ("tip_rate", "tipped_share"))
    value = Field("value", "Fraction", "quantitative")
    tooltip = (measure, Field("value_text", "Value", "nominal"),
               Field("tip_rate_coverage_text", "tip_rate_coverage",
                     "nominal"))
    hour = Field("pickup_hour", "Pickup hour", "ordinal")
    charts = [_chart("line", _tip_rows(hours, "pickup_hour"), hour, value,
                     color=measure, tooltip=(hour,) + tooltip)]
    if boroughs:
        borough = Field("borough_name", "Pickup borough", "nominal",
                        _order(boroughs, "borough_name"))
        charts.append(_chart("bar", _tip_rows(boroughs, "borough_name"),
                             borough, value, color=measure, offset=measure,
                             tooltip=(borough,) + tooltip))
    return charts, [
        _table("Rows of the grouping pickup_hour", hours,
               ("pickup_hour",) + TIP_MEASURES),
        _table("Rows of the grouping pickup_borough", boroughs,
               ("borough_id", "borough_name") + TIP_MEASURES)], []


def _k16(results, selection, **_):
    vendors = select(results, "K16", "vendor", selection)
    flags = select(results, "K16", "vendor_store_and_fwd", selection)
    return [], [
        _table("Rows of the grouping vendor", vendors,
               ("vendor_id", "vendor_name", "trips", "total_amount_sum",
                "total_amount_coverage", "total_amount_incomplete",
                "store_and_fwd_flag_coverage", "flagged_trips")),
        _table("Rows of the grouping vendor_store_and_fwd", flags,
               ("vendor_id", "vendor_name", "store_and_fwd_flag",
                "store_and_fwd_name", "trips"))], _incomplete(
        vendors, "total_amount", "vendor_name")


def _k17(results, selection, **_):
    every = [_named(row, "vendor_id", "vendor_name")
             for row in select(results, "K17", "vendor_month")]
    rows = [_named(row, "vendor_id", "vendor_name")
            for row in select(results, "K17", "vendor_month", selection)]
    vendor = Field("vendor_name_label", "Vendor", "nominal",
                   _order(every, "vendor_name_label"))
    charts = [_chart("bar", rows, MONTH, COUNT, color=vendor, offset=vendor,
                     tooltip=(MONTH, vendor, COUNT))] if rows else []
    return charts, [_table("Rows of the grouping vendor_month", rows,
                           INDICATORS["K17"].columns)], []


def _k18(results, selection, **_):
    rows = [_named(row, "ratecode_id", "ratecode_name")
            for row in select(results, "K18", None, selection)]
    code = Field("ratecode_name_label", "Rate code", "nominal",
                 _order(rows, "ratecode_name_label"))
    charts = [_chart("bar", rows, code, COUNT,
                     tooltip=(code, COUNT))] if rows else []
    return charts, [_table("Rows of bq10_rate_codes.sql", rows,
                           INDICATORS["K18"].columns)], []


def _k19(results, selection, **_):
    shown = _distributions()
    return [], [
        _table("Rows of the grouping month",
               select(results, "K19", "month", selection),
               ("year_month",) + shown),
        _table("Rows of the grouping pickup_borough",
               select(results, "K19", "pickup_borough", selection),
               ("borough_id", "borough_name") + shown)], []


def _k20(results, selection, **_):
    files = select(results, "K20", "source_month", selection)
    flags = select(results, "K20", "source_month_flag")
    months = tuple(row["source_month"] for row in files)
    found = {(row["quality_flag"], row["source_month"]):
             row["flag_occurrences"] for row in flags}
    pivot = [dict({"quality_flag": flag}, **{
        month: found.get((flag, month), 0) for month in months})
        for flag in _order(flags, "quality_flag")] if months else []
    return [], [
        _table("Rows of the grouping source_month", files,
               ("source_month", "trips", "flagged_trips",
                "pickup_without_date_key_trips")),
        _table("flag_occurrences of the grouping source_month_flag, one "
               "column per source file", pivot, ("quality_flag",) + months)
    ], []


def _k21(results, selection, **_):
    rows = select(results, "K21", "source_month_payment_type", selection)
    cells = [{"cell": f"{row['source_month']}, {_payment(row)}",
              "field": field, "coverage": row[f"{field}_coverage"],
              "coverage_text": fraction(row[f"{field}_coverage"]),
              "status": status(row[f"{field}_coverage"] < 1)}
             for row in rows for field in COVERED_FIELDS
             if row[f"{field}_coverage"] is not None]
    cell = Field("cell", "Source file and payment code", "nominal",
                 _order(cells, "cell"))
    field = Field("field", "Field", "nominal", COVERED_FIELDS)
    coverage = Field("coverage", "Coverage", "quantitative")
    charts = [_chart("rect", cells, field, cell, color=coverage, tooltip=(
        cell, field, Field("coverage_text", "Coverage", "nominal"),
        Field("status", "Status", "nominal")))] if cells else []
    return charts, [_table("Rows of the grouping source_month_payment_type",
                           rows, INDICATORS["K21"].columns)], []


def _k22(results, selection, **_):
    rows = select(results, "K22", "source_month_request_source", selection)
    return [], [_table("Rows of the grouping source_month_request_source",
                       rows, INDICATORS["K22"].columns)], []


BUILDERS = {"K01": _k01, "K02": _k02, "K03": _k03, "K04": _k04, "K05": _k05,
            "K06": _k06, "K07": _k07, "K08": _k08, "K09": _k09, "K10": _k10,
            "K11": _k11, "K12": _k12, "K13": _k13, "K14": _k14, "K15": _k15,
            "K16": _k16, "K17": _k17, "K18": _k18, "K19": _k19, "K20": _k20,
            "K21": _k21, "K22": _k22}


def view(results, indicator, selection=None, **settings):
    """Return what the page shows for one indicator.

    Parameters
    ----------
    results : dict of str to warehouse_access.QueryResult
        Result of each query file, by file name.
    indicator : str
        Identifier of the indicator.
    selection : dict of str to set, optional
        Selected values of each filter, by filter name.
    **settings
        ``months``, the certified months, for K03; ``zones``, the number of
        bars of each chart of K04; ``flows``, the number of ``zone_flow``
        rows of K07; ``amount``, the amount of the charts of K11 and K12.

    Returns
    -------
    View
        Labels, counts, filters, charts, and tables of the indicator.
    """
    charts, tables, notes = BUILDERS[indicator](
        results, selection or {}, **settings)
    below = [text for table in tables for text in hidden(table.rows)]
    if below:
        notes = notes + [HIDDEN_NOTE + "; ".join(below) + "."]
    spec = INDICATORS[indicator]
    return View(spec, tuple(list(spec.labels) + notes
                            + _counts(results, indicator)
                            + [reach(indicator)]),
                tuple(charts), tuple(tables))
