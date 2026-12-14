"""Show whether every configured month of the warehouse is certified.

Each run of the page reads the validation summaries and checks the fact table
through ``warehouse_access``. It shows the check of each month only when
every month passes, and the cause of the failure otherwise.
"""

import psycopg
import streamlit as st

import warehouse_access

st.title("NYC Taxi Warehouse")
try:
    reading = warehouse_access.read(warehouse_access.from_environment())
except (OSError, ValueError, psycopg.Error) as error:
    st.error(f"The warehouse cannot be read: {error}")
else:
    st.success(f"All {len(reading.months)} months are certified.")
    st.table([{
        "Month": month.month,
        "Accepted rows in the summary": month.accepted,
        "Trips in the warehouse": month.trips,
        "Trips without their date key": month.trips_without_date_key,
        "Summary completed at": month.completed_at,
        "Status": "certified",
    } for month in reading.months])
