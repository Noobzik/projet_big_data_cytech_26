"""Estimate the total amount of one request with the versioned model.

Run ``uv run --locked streamlit run app.py --server.port 8502
--server.address 127.0.0.1 --server.headless true
--browser.gatherUsageStats false`` from this directory. The page loads only
``models/fare-v1.zip`` beside this file, with ``artifacts.load``, and accepts
no upload and no path, because unpickling executes code. It builds one
request with the four fields of ``inference.FIELDS`` and passes it to
``inference.estimate`` with the directions of the manifest, as ``predict.py``
does. Only the display rounds the estimate to the cent. The pickup date and
time is sent as the New York wall-clock time ``YYYY-MM-DDTHH:MM:SS``, without
an offset, and ``inference`` alone decides whether it is valid. The zones are
the keys of ``datasets.ZONE_KEYS``, without names. The passenger count is
typed as text and never converted. It is sent as an integer when
``inference.decode`` reads the text as a JSON integer, as the typed text
otherwise, and as None only when the unknown box is checked, so
``inference.estimate`` alone refuses it. The request is shown as exact JSON
text, because a JSON viewer would round an integer above 2**53.

``st.cache_resource`` keeps the loaded model, keyed by the SHA-256 of the
archive, so changed bytes load again. A model whose archive changed during
its load, or whose manifest holds July scores that the page cannot show, is
not kept, and Streamlit caches no exception. An undefined July score is
shown as ``n/a``. The page needs no RustFS, PostgreSQL, Spark, network, or
environment variable.
"""

from datetime import date, time
import hashlib
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfoNotFoundError

import streamlit as st

import artifacts
import datasets
import inference

ARCHIVE = Path(__file__).resolve().parent / artifacts.ARCHIVE
# The target of the specification, also evaluation.TARGET_RMSE, which the
# page does not import because inference needs no training module.
TARGET_RMSE = 10.0
PICKUP_DATE, PICKUP_TIME = date(2026, 7, 14), time(18, 30)
PICKUP_ZONE, DESTINATION_ZONE, PASSENGER_COUNT = 161, 132, 2
SCORES = {"rmse": "July RMSE, USD", "mae": "July MAE, USD", "r2": "July R²"}


def digest():
    """Return the SHA-256 of the versioned archive.

    Returns
    -------
    str
        Hexadecimal SHA-256 of the bytes of ``ARCHIVE``.

    Raises
    ------
    OSError
        If the archive cannot be read.
    """
    return hashlib.sha256(ARCHIVE.read_bytes()).hexdigest()


@st.cache_resource(max_entries=1, show_spinner="Loading the saved model")
def load(sha256):
    """Load the versioned model whose archive has a given SHA-256.

    Parameters
    ----------
    sha256 : str
        SHA-256 of the archive, read before the load. It keys the cache.

    Returns
    -------
    model : ZonePairMean or GradientBoosting
        The saved model.
    manifest : dict
        The content of ``manifest.json``.

    Raises
    ------
    OSError
        If the archive cannot be read.
    ValueError
        If ``artifacts.load`` refuses the archive, if its bytes no longer
        have this SHA-256 after the load, or if ``check_scores`` refuses its
        July scores.
    """
    model, manifest = artifacts.load(ARCHIVE)
    if digest() != sha256:
        raise ValueError(f"{ARCHIVE} changed while it was loaded. Reload the "
                         "page")
    check_scores(manifest)
    return model, manifest


def check_scores(manifest):
    """Require July scores that ``describe`` can show.

    ``artifacts.load`` does not check the content of ``evaluation``, so a
    manifest with other scores loads and would fail only in the display.

    Parameters
    ----------
    manifest : dict
        The content of ``manifest.json``.

    Raises
    ------
    ValueError
        If ``evaluation`` is not an object, if its ``servedTrips`` is not an
        integer of 0 or more, or if one of ``rmse``, ``mae``, and ``r2`` is
        missing or is neither a finite number nor None. A boolean is not a
        number.
    """
    scores = manifest["evaluation"]
    # A number beyond the 64-bit floats would overflow when it is formatted.
    if not (isinstance(scores, dict)
            and type(scores.get("servedTrips")) is int
            and scores["servedTrips"] >= 0
            and all(name in scores for name in SCORES)
            and all(value is None or type(value) in (int, float)
                    and abs(value) <= sys.float_info.max
                    for value in map(scores.get, SCORES))):
        raise ValueError(f"{artifacts.MANIFEST} of {ARCHIVE} holds no usable "
                         "July scores")


def describe(manifest):
    """Show the saved selection and its July scores, read in the manifest.

    An undefined score, None in the manifest, is shown as ``n/a``, and an
    undefined RMSE leaves the target unassessed.

    Parameters
    ----------
    manifest : dict
        The content of ``manifest.json``, whose July scores passed
        ``check_scores``.
    """
    selection, scores = manifest["selection"], manifest["evaluation"]
    st.subheader("Saved model")
    st.markdown(f"Candidate: `{selection['candidate']}`")
    columns = st.columns(4)
    for column, (name, label) in zip(columns, SCORES.items()):
        value = scores[name]
        column.metric(label, "n/a" if value is None else f"{value:.4f}")
    columns[3].metric("July served trips", f"{scores['servedTrips']:,}")
    if scores["rmse"] is None:
        st.caption(f"The July RMSE is undefined, so the target of an RMSE "
                   f"below {TARGET_RMSE:g} USD is not assessed.")
    else:
        outcome = "meets" if scores["rmse"] < TARGET_RMSE else "misses"
        st.caption(f"The July RMSE {outcome} the target of an RMSE below "
                   f"{TARGET_RMSE:g} USD.")
    directions = ", ".join(selection["directions"]) or "none"
    st.caption(f"Directions with zone {datasets.OUTSIDE_NYC} that the saved "
               f"selection enables: {directions}.")
    if selection["passengerCount"]:
        st.caption("The saved model reads the passenger count.")
    else:
        st.caption("The passenger count is checked, but the saved model does "
                   "not read it, so a valid count changes no estimate.")


def typed_count(text):
    """Read a typed passenger count without converting it.

    Parameters
    ----------
    text : str
        Text of the passenger count field.

    Returns
    -------
    int or str
        The integer when ``inference.decode`` reads the text as a JSON
        integer, the text exactly as typed otherwise. A decimal number, a
        literal too long for Python to convert, another JSON value, and a
        text that is not JSON all stay text, so ``inference.estimate``
        refuses them.
    """
    try:
        value = inference.decode(text)
    except ValueError:
        return text
    return value if type(value) is int else text


def request_inputs():
    """Read one request from the widgets.

    Returns
    -------
    dict
        The four fields of ``inference.FIELDS``. The zones are Python
        integers. The count is None when the unknown box is checked, and
        otherwise the result of ``typed_count``, an integer when the typed
        text is a JSON integer and the typed text otherwise.
    """
    st.subheader("Request")
    left, right = st.columns(2)
    day = left.date_input("Pickup date", PICKUP_DATE, key="pickup_date",
                          format="YYYY-MM-DD")
    clock = right.time_input("Pickup time, New York wall clock", PICKUP_TIME,
                             key="pickup_time", step=60)
    left, right = st.columns(2)
    origin = left.selectbox("Pickup zone", datasets.ZONE_KEYS,
                            datasets.ZONE_KEYS.index(PICKUP_ZONE),
                            key="pickup_zone")
    destination = right.selectbox("Destination zone", datasets.ZONE_KEYS,
                                  datasets.ZONE_KEYS.index(DESTINATION_ZONE),
                                  key="destination_zone")
    st.caption(f"Zone keys of the TLC zone lookup, from "
               f"{datasets.ZONE_KEYS[0]} to {datasets.ZONE_KEYS[-1]}, "
               "without names.")
    unknown = st.checkbox("Unknown passenger count", key="unknown_count")
    # A number input would convert the typed text in the browser, so 3.5
    # would become 3 before inference sees it.
    text = st.text_input("Passenger count", str(PASSENGER_COUNT),
                         key="passenger_count", disabled=unknown)
    return {"pickup_datetime": f"{day:%Y-%m-%d}T{clock:%H:%M:%S}",
            "pickup_zone": origin, "destination_zone": destination,
            "passenger_count": None if unknown else typed_count(text)}


def show(result):
    """Show an estimate rounded to the cent, or the refusal reason.

    Parameters
    ----------
    result : dict
        Result of ``inference.estimate``.
    """
    if result["status"] == "estimated":
        st.success(f"Estimated total amount: "
                   f"{round(result['estimate_usd'], 2):.2f} USD")
    else:
        st.warning(f"Refused: `{result['reason']}`. A refusal carries no "
                   "amount.")


st.set_page_config(page_title="NYC Taxi Fare Estimate")
st.title("NYC Taxi Fare Estimate")
try:
    model, manifest = load(digest())
except (OSError, ValueError) as error:
    st.error(f"The saved model cannot be loaded: {error}")
else:
    describe(manifest)
    request = request_inputs()
    try:
        result = inference.estimate(request, model,
                                    manifest["selection"]["directions"])
    except ZoneInfoNotFoundError:
        st.error(f"No time zone data holds {inference.NEW_YORK}.")
    else:
        show(result)
    st.caption("Request passed to inference.estimate:")
    # st.json parses numbers as doubles in the browser and would round an
    # integer above 2**53, so the exact JSON text is shown instead.
    st.code(json.dumps(request, indent=4), language="json")
