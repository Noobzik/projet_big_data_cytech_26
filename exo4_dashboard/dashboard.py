"""Show whether every configured month of the warehouse is certified.

Each run of the page reads the validation summaries and checks the fact table
through ``warehouse_access``. It shows the check of each month only when
every month passes, and the cause of the failure otherwise. A failed check or
setting, raised as ``warehouse_access.WarehouseError``, shows its own
message. Any other error shows only its class and the settings to check,
because the messages of psycopg, PyArrow, and the standard library can name
the host, the user, the endpoint, the bucket, or a key.
"""

import psycopg
import pyarrow as pa
import streamlit as st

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


st.title("NYC Taxi Warehouse")
try:
    reading = warehouse_access.read(warehouse_access.from_environment())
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
