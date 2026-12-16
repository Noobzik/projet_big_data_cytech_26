"""Show the dashboard indicators of the certified warehouse.

The indicators K01 to K22 of ``indicators.py`` come from one call of
``warehouse_access.read`` with the twelve query files of
``exo3_sql_olap/queries/``, which certifies every configured month and runs
the files in one snapshot. ``st.cache_data`` keeps the result of that read,
keyed by the connection target, the month, accepted rows, and completion
time of each validation summary, and the text of each query file. Each run
of the page reads the summaries again, without a database connection, so a
filter change reads no query file while every summary is unchanged. A failed
read raises, and Streamlit caches no exception.

The page shows the certification table and the indicators only when the
read succeeds, and only the cause of the failure otherwise. A failed check
or setting, raised as ``warehouse_access.WarehouseError``, shows its own
message. Any other error shows only its class and the settings to check,
because the messages of psycopg, PyArrow, and the standard library can name
the host, the user, the endpoint, the bucket, or a key.
"""

import json

import altair as alt
import psycopg
import pyarrow as pa
import streamlit as st

import cleaned_months
import indicators
import warehouse_access

DATABASE_ERROR = ("PostgreSQL refused the connection or the read ({}). Check "
                  "PG_HOST, PG_PORT, PG_DATABASE, PG_USER, and PG_PASSWORD, "
                  "and that PostgreSQL runs")
MISSING_SUMMARY = ("a validation summary does not exist ({}). Check S3_BUCKET "
                   "and TAXI_MONTHS, and that each month is published")
STORAGE_ERROR = ("the data lake cannot be read ({}). Check S3_ENDPOINT, "
                 "S3_ACCESS_KEY, and S3_SECRET_KEY, and that RustFS runs")
UNEXPECTED_ERROR = ("an unexpected error stopped the read ({}). Check the "
                    "PG_, S3_, and TAXI_MONTHS variables")
DATE_KEY_NOTE = ("A trip misses a required date key when the calendar holds "
                 "its pickup date and its pickup_date_key is NULL. A trip "
                 "whose pickup date is outside the calendar has no date key "
                 "and is not counted.")
MONTHS_CHANGED = ("a validation summary changed between its check by the "
                  "page and the read of the query files, so the results are "
                  "discarded. Reload the page")
QUERY_CHANGED = ("a query file changed during the read, so the results are "
                 "discarded. Reload the page")
SECTIONS = (
    ("Activity", ("K01", "K02", "K03")),
    ("Zones", ("K04", "K05", "K06")),
    ("Flows", ("K07", "K08")),
    ("Airports", ("K09", "K10")),
    ("Amounts", ("K11", "K12")),
    ("Payments and tips", ("K13", "K14", "K15")),
    ("Vendors and rate codes", ("K16", "K17", "K18")),
    ("Distributions", ("K19",)),
    ("File quality", ("K20", "K21", "K22")),
)
PALETTE = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17",
           "#6a4ce2", "#ec4647")
SEQUENTIAL = ("#cce3fd", "#0e3d7e")
LABEL_LIMIT = 260
EMPTY = "No row: the filters select none, or the file returns none."


def cause(error):
    """Return the cause of a failed read that the page can show.

    Parameters
    ----------
    error : Exception
        Error that the read raised.

    Returns
    -------
    str
        The message of a ``WarehouseError``, or, for any other error, its
        class and the settings to check.
    """
    name = type(error).__name__
    if isinstance(error, warehouse_access.WarehouseError):
        return str(error)
    if isinstance(error, psycopg.Error):
        return DATABASE_ERROR.format(name)
    if isinstance(error, FileNotFoundError):
        return MISSING_SUMMARY.format(name)
    if isinstance(error, (OSError, pa.ArrowException)):
        return STORAGE_ERROR.format(name)
    return UNEXPECTED_ERROR.format(name)


def query_texts():
    """Return the name and text of each query file of the indicators.

    Returns
    -------
    tuple of tuple
        ``(name, text)`` of each file of ``indicators.QUERY_FILES``, read
        from ``warehouse_access.QUERY_DIRECTORY``.

    Raises
    ------
    warehouse_access.WarehouseError
        If a query file does not exist.
    """
    texts = []
    for name in indicators.QUERY_FILES:
        path = warehouse_access.QUERY_DIRECTORY / name
        try:
            texts.append((name, path.read_text(encoding="utf-8")))
        except FileNotFoundError:
            raise warehouse_access.WarehouseError(
                f"the query file {name} does not exist in "
                "exo3_sql_olap/queries/") from None
    return tuple(texts)


def target(warehouse):
    """Return the connection target of the reads, without the password.

    Parameters
    ----------
    warehouse : warehouse_access.Warehouse
        Settings of the reads.

    Returns
    -------
    tuple
        Host, port, database, user, and schema.
    """
    return (warehouse.host, warehouse.port, warehouse.database,
            warehouse.user, warehouse.schema)


def summaries(warehouse):
    """Return the month, accepted rows, and completion time of each summary.

    Parameters
    ----------
    warehouse : warehouse_access.Warehouse
        Settings of the reads.

    Returns
    -------
    tuple of tuple
        ``(month, accepted, completed_at)`` of the validation summary of each
        configured month, read without a database connection.

    Raises
    ------
    FileNotFoundError
        If a validation summary does not exist.
    OSError
        If PyArrow cannot read a validation summary.
    warehouse_access.WarehouseError
        If a validation summary lacks one of these fields.
    """
    found = []
    for month in warehouse.months:
        key = cleaned_months.SUMMARY_KEY.format(month=month)
        with warehouse.filesystem.open_input_stream(
                f"{warehouse.bucket}/{key}") as stream:
            data = stream.read()
        try:
            summary = json.loads(data)
            found.append((month, summary["rows"]["accepted"],
                          summary["completedAt"]))
        except (KeyError, TypeError, ValueError):
            raise warehouse_access.WarehouseError(
                f"the validation summary of {month} is incomplete") from None
    return tuple(found)


def certified(months):
    """Return the month, accepted rows, and completion time of each month.

    Parameters
    ----------
    months : tuple of warehouse_access.CertifiedMonth
        Months of a ``Reading``.

    Returns
    -------
    tuple of tuple
        ``(month, accepted, completed_at)`` of each month, in the form of
        ``summaries``.
    """
    return tuple((month.month, month.accepted, month.completed_at)
                 for month in months)


@st.cache_data(max_entries=1, show_spinner=False)
def read_indicators(connection, months, texts, _warehouse):
    """Read the query files of the indicators in one certified snapshot.

    Streamlit hashes every parameter but ``_warehouse``, which holds the
    password and the filesystem, to find a kept result. It keeps one result
    and caches no exception.

    Parameters
    ----------
    connection : tuple
        Connection target returned by ``target``, part of the key only.
    months : tuple of tuple
        Summaries returned by ``summaries`` for the check of the page.
    texts : tuple of tuple
        Query files returned by ``query_texts``.
    _warehouse : warehouse_access.Warehouse
        Settings of the read.

    Returns
    -------
    warehouse_access.Reading
        Months and results of the read.

    Raises
    ------
    warehouse_access.WarehouseError
        If the read certifies other summaries than the check of the page, if
        a query file changed during the read, or if a result lacks a column or
        a grouping of the indicators, and every error of
        ``warehouse_access.read``.
    """
    reading = warehouse_access.read(_warehouse, [name for name, _ in texts])
    if certified(reading.months) != months:
        raise warehouse_access.WarehouseError(MONTHS_CHANGED)
    if query_texts() != texts:
        raise warehouse_access.WarehouseError(QUERY_CHANGED)
    indicators.check(reading.results)
    return reading


def _encode(channel, field, stacked=False):
    options = {"type": field.type, "title": field.title}
    if field.sort is not None:
        options["sort"] = list(field.sort)
    if field.type == "quantitative" and channel in (alt.X, alt.Y):
        options["stack"] = "zero" if stacked else None
    if field.type == "temporal":
        options["scale"] = alt.Scale(type="utc")
    if field.type in ("nominal", "ordinal") and channel in (alt.X, alt.Y):
        options["axis"] = alt.Axis(labelLimit=LABEL_LIMIT)
    if channel is alt.Color:
        if field.type == "quantitative":
            options["scale"] = alt.Scale(range=list(SEQUENTIAL))
        else:
            options["scale"] = alt.Scale(domain=list(field.sort),
                                         range=list(PALETTE))
    return channel(field.name, **options)


def chart(spec):
    """Return the Altair chart of a chart of an indicator view.

    Parameters
    ----------
    spec : indicators.Chart
        Data and encoding, with one row per mark.

    Returns
    -------
    altair.Chart
        The chart, which aggregates nothing and stacks only when the spec
        stacks.
    """
    encoding = {
        "x": _encode(alt.X, spec.x, spec.stacked),
        "y": _encode(alt.Y, spec.y, spec.stacked),
        "tooltip": [alt.Tooltip(field.name, type=field.type,
                                title=field.title,
                                **({"format": field.format}
                                   if field.format else {}))
                    for field in spec.tooltip],
    }
    if spec.color is not None:
        encoding["color"] = _encode(alt.Color, spec.color)
    if spec.offset is not None:
        encoding["xOffset"] = _encode(alt.XOffset, spec.offset)
    base = alt.Chart(alt.Data(values=list(spec.rows)))
    if spec.mark == "bar":
        base = base.mark_bar(cornerRadiusEnd=0 if spec.stacked else 4)
    elif spec.mark == "line":
        base = base.mark_line(point=True, strokeWidth=2)
    else:
        base = base.mark_rect()
    return base.encode(**encoding)


def sidebar(choices):
    """Show the global filters and the display settings.

    Parameters
    ----------
    choices : dict of str to tuple
        Options of each filter returned by ``indicators.options``.

    Returns
    -------
    tuple of dict
        Selected values of each filter, and the settings of
        ``indicators.view``.
    """
    selection = {}
    st.sidebar.header("Global filters")
    for filter_ in indicators.FILTERS:
        pairs = choices[filter_.name]
        labels = [text for text, _ in pairs]
        chosen = st.sidebar.multiselect(filter_.title, labels,
                                        default=labels,
                                        key=f"filter_{filter_.name}")
        values = dict(pairs)
        selection[filter_.name] = {values[text] for text in chosen}
        columns = dict.fromkeys(column for _, _, column in filter_.reach)
        reached = dict.fromkeys(key for key, _, _ in filter_.reach)
        st.sidebar.caption(f"Column {', '.join(columns)}. Reaches "
                           f"{', '.join(reached)}.")
    st.sidebar.header("Display")
    settings = {
        "zones": st.sidebar.slider("Bars per role in K04", 5, 50, 20,
                                   key="zones"),
        "flows": st.sidebar.slider("zone_flow rows in K07", 5, 50, 10,
                                   key="flows"),
        "amount": st.sidebar.selectbox(
            "Amount of the charts of K11 and K12", indicators.AMOUNTS,
            index=indicators.AMOUNTS.index("total_amount"), key="amount"),
    }
    return selection, settings


def show(view):
    """Show one indicator view.

    Parameters
    ----------
    view : indicators.View
        Labels, counts, filters, charts, and tables of the indicator.
    """
    spec = view.indicator
    st.subheader(f"{spec.id} {spec.title}")
    st.caption(f"{spec.query}. Chart: {spec.chart}.")
    for item in view.charts:
        st.altair_chart(chart(item), width="stretch")
    for note in view.notes:
        st.caption(note)
    for table in view.tables:
        st.markdown(f"**{table.title}**")
        if table.rows:
            st.dataframe(list(table.rows), hide_index=True)
        else:
            st.info(EMPTY)


st.set_page_config(page_title="NYC Taxi Warehouse", layout="wide")
st.title("NYC Taxi Warehouse")
try:
    warehouse = warehouse_access.from_environment()
    texts = query_texts()
    with st.spinner(f"Reading the {len(texts)} query files in one certified "
                    "snapshot"):
        reading = read_indicators(target(warehouse), summaries(warehouse),
                                  texts, warehouse)
    selection, settings = sidebar(indicators.options(reading.results))
    months = tuple(month.month for month in reading.months)
    sections = [(title, [indicators.view(reading.results, key, selection,
                                         months=months, **settings)
                         for key in keys]) for title, keys in SECTIONS]
except (OSError, ValueError, psycopg.Error, pa.ArrowException) as error:
    st.error(f"The warehouse cannot be read: {cause(error)}")
else:
    st.success(f"All {len(reading.months)} months are certified.")
    st.table([{
        "Month": month.month,
        "Accepted rows in the summary": month.accepted,
        "Trips in the warehouse": month.trips,
        "Trips missing a required date key": month.trips_without_date_key,
        "Summary completed at": month.completed_at,
        "Status": "certified",
    } for month in reading.months])
    st.caption(DATE_KEY_NOTE)
    st.caption(f"The months were certified, and every indicator read, in one "
               f"snapshot of the {len(texts)} query files of "
               "exo3_sql_olap/queries/. The page reuses that read while each "
               "validation summary keeps its accepted rows and completion "
               "time, so a filter change runs no query file.")
    for tab, (title, views) in zip(st.tabs([title for title, _ in sections]),
                                   sections):
        with tab:
            for view in views:
                show(view)
