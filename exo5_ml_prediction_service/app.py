"""Web page estimating the price of a taxi ride, from a map of the New York taxi zones.

Example
-------
    uv run streamlit run app.py
    uv run streamlit run app.py -- --model models/quickstart.joblib
"""

import argparse
import sys
from datetime import date, datetime, time
from pathlib import Path

import pandas as pd
import pydeck as pdk
import streamlit as st

from taxi_fare import config, evaluation
from taxi_fare.validation import validate_request_frame
from taxi_fare.zones import load_outlines, suggest_rate_code, zone_table


def model_file(argv=None):
    """Read the model to use from the arguments given after ``--``.

    Parameters
    ----------
    argv : list of str, optional
        Arguments of the page; ``sys.argv[1:]`` by default.

    Returns
    -------
    pathlib.Path
        The model file, ``models/lightgbm_final.joblib`` by default.
    """
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=Path, default=config.MODELS_DIR / "lightgbm_final.joblib")
    return parser.parse_known_args(sys.argv[1:] if argv is None else argv)[0].model


MODEL_FILE = model_file()

RATE_LABELS = {
    1: "Standard",
    2: "JFK flat fare",
    3: "Newark airport",
    4: "Nassau or Westchester",
    5: "Negotiated fare",
    6: "Group ride",
}
VENDOR_LABELS = {
    1: "Creative Mobile Technologies",
    2: "Curb Mobility",
    6: "Myle Technologies",
    7: "Helix",
}
DEFAULT_VENDOR = 2

PICKUP_COLOR = [22, 140, 90]
DROPOFF_COLOR = [205, 50, 50]
ZONE_COLOR = [250, 200, 60, 70]
BORDER_COLOR = [120, 100, 50, 160]
MAP_HEIGHT = 560
START_VIEW = {"latitude": 40.73, "longitude": -73.93, "zoom": 9.8}


@st.cache_resource
def load_model():
    """Load the trained model once for every visitor.

    Returns
    -------
    sklearn.pipeline.Pipeline
        The fitted pipeline.
    """
    return evaluation.load_model(MODEL_FILE)[0]


@st.cache_data
def load_zones():
    """Read the zones once.

    Returns
    -------
    tuple
        GeoJSON outlines and the table of ``zone_table``.
    """
    outlines = load_outlines()
    return outlines, zone_table(outlines)


def on_map_click():
    """Use the clicked zone as pickup or dropoff, then switch to the other one."""
    clicked = st.session_state["map"].selection.objects.get("zones", [])
    if not clicked:
        return
    zone_id = clicked[0]["properties"]["zone_id"]
    if st.session_state["next_click"] == "Pickup":
        st.session_state["pickup"] = zone_id
        st.session_state["next_click"] = "Dropoff"
    else:
        st.session_state["dropoff"] = zone_id
        st.session_state["next_click"] = "Pickup"


def swap_zones():
    """Exchange the pickup and the dropoff."""
    state = st.session_state
    state["pickup"], state["dropoff"] = state["dropoff"], state["pickup"]


def build_map(outlines, zones, pickup, dropoff):
    """Draw the zones, the chosen pickup and dropoff, and the line between them.

    Parameters
    ----------
    outlines : dict
        GeoJSON outlines.
    zones : pandas.DataFrame
        Table of the zones.
    pickup, dropoff : int or None
        Chosen zones.

    Returns
    -------
    pydeck.Deck
        The map.
    """
    # opaque: Streamlit fades the zones other than the last one clicked
    chosen = {dropoff: DROPOFF_COLOR + [255], pickup: PICKUP_COLOR + [255]}
    features = []
    for feature in outlines["features"]:
        zone_id = feature["properties"]["zone_id"]
        features.append({**feature, "properties": {
            **feature["properties"],
            "color": chosen.get(zone_id, ZONE_COLOR),
            "border": chosen.get(zone_id, BORDER_COLOR),
        }})
    layers = [pdk.Layer(
        "GeoJsonLayer", {"type": "FeatureCollection", "features": features}, id="zones",
        pickable=True, auto_highlight=True, stroked=True, filled=True,
        get_fill_color="properties.color", get_line_color="properties.border",
        line_width_min_pixels=1, highlight_color=[255, 255, 255, 110])]
    ends = zones.reindex([pickup, dropoff]).dropna(subset=["lon"])
    if len(ends) == 2 and pickup != dropoff:
        start, end = ends[["lon", "lat"]].to_numpy().tolist()
        layers.append(pdk.Layer(
            "ArcLayer", [{"start": start, "end": end}], id="route", get_width=6,
            get_source_position="start", get_target_position="end",
            get_source_color=PICKUP_COLOR, get_target_color=DROPOFF_COLOR, get_height=0.3))
    return pdk.Deck(layers=layers, initial_view_state=pdk.ViewState(**START_VIEW),
                    map_style="light", tooltip={"text": "{name}\n{borough}"})


def estimate(pipeline, ride):
    """Price a ride, with the distance and duration the model expects.

    Parameters
    ----------
    pipeline : sklearn.pipeline.Pipeline
        Fitted model.
    ride : dict
        One value for each of ``config.REQUEST_COLUMNS``.

    Returns
    -------
    tuple
        Price before tip, typical distance in miles, typical duration in minutes, and
        whether the training rides were enough to know this pair of zones.
    """
    request = validate_request_frame(pd.DataFrame([ride]))
    price = pipeline.predict(request)[0]
    route = pipeline[:2].transform(request).iloc[0]
    pair = (ride["pickup_location_id"], ride["dropoff_location_id"])
    known = pair in pipeline.named_steps["route"].pair_distance_.index
    return price, route["est_distance"], route["est_duration"], known


def ride_form(zones):
    """Show the inputs of the ride.

    Parameters
    ----------
    zones : pandas.DataFrame
        Table of the zones.

    Returns
    -------
    dict
        One value for each of ``config.REQUEST_COLUMNS`` (``None`` for a zone not chosen).
    """
    ids, labels = zones.index.tolist(), zones["label"].to_dict()
    pickup = st.selectbox("🟢 Pickup", ids, key="pickup", index=None,
                          format_func=labels.get, placeholder="Click the map or type a name")
    dropoff = st.selectbox("🔴 Dropoff", ids, key="dropoff", index=None,
                           format_func=labels.get, placeholder="Click the map or type a name")
    st.button("⇅ Swap", on_click=swap_zones, disabled=pickup is None and dropoff is None)
    day_column, time_column = st.columns(2)
    day = day_column.date_input("Date", date.today(), format="DD/MM/YYYY")
    hour = time_column.time_input("Time", time(datetime.now().hour), step=900)

    suggested = suggest_rate_code(pickup, dropoff, zones) if pickup and dropoff else 1
    with st.expander(f"Rate: {RATE_LABELS[suggested]} (found from the zones)"):
        # the key changes with the suggestion, so a new route gets its own rate
        rate = st.selectbox("Rate", list(RATE_LABELS), key=f"rate_{suggested}",
                            index=list(RATE_LABELS).index(suggested),
                            format_func=RATE_LABELS.get)
        vendor = st.selectbox("Meter company (almost no effect)", list(VENDOR_LABELS),
                              index=list(VENDOR_LABELS).index(DEFAULT_VENDOR),
                              format_func=VENDOR_LABELS.get)
    return {
        "pickup_location_id": pickup,
        "dropoff_location_id": dropoff,
        "pickup_datetime": datetime.combine(day or date.today(), hour or time(12)),
        "rate_code_id": rate,
        "vendor_id": vendor,
    }


def find_problems(ride, known, zones):
    """List the reasons not to trust the price of a ride.

    Parameters
    ----------
    ride : dict
        Result of ``ride_form``.
    known : bool
        Whether the model knows the route (see ``estimate``).
    zones : pandas.DataFrame
        Table of the zones.

    Returns
    -------
    list of str
        One sentence per problem, empty when the price can be trusted.
    """
    pickup, dropoff = ride["pickup_location_id"], ride["dropoff_location_id"]
    problems = []
    if dropoff in config.UNKNOWN_ZONES:
        problems.append("This ride leaves New York City: the model has no idea how far it goes.")
    elif not known:
        problems.append("Almost no taxi makes this trip: the model does not know its distance "
                        "and is guessing.")
    if ride["rate_code_id"] == 5:
        problems.append("A negotiated fare is agreed with the driver: no model can predict it.")
    elif ride["rate_code_id"] != suggest_rate_code(pickup, dropoff, zones):
        problems.append("The rate you chose is not the usual one for this route.")
    return problems


def show_danger(price, problems):
    """Show a huge red box instead of the normal price.

    Parameters
    ----------
    price : float
        Price given by the model.
    problems : list of str
        Result of ``find_problems``.
    """
    reasons = "".join(f"<p style='font-size:1.25rem;margin:.6rem 0 0'>{text}</p>"
                      for text in problems)
    st.markdown(
        "<div role='alert' style='background:#C40000;color:#FFFFFF;padding:1.5rem;"
        "border-radius:.75rem;text-align:center;line-height:1.2'>"
        "<div style='font-size:2.6rem;font-weight:900'>⚠️ DO NOT TRUST<br>THIS PRICE</div>"
        f"{reasons}"
        "<p style='font-size:1.25rem;margin:1rem 0 0'>The model says "
        f"<s>&#36;{price:.2f}</s>. Ignore it.</p></div>", unsafe_allow_html=True)


def show_estimate(ride, zones):
    """Show the price of the ride, or why there is no price to trust.

    Parameters
    ----------
    ride : dict
        Result of ``ride_form``.
    zones : pandas.DataFrame
        Table of the zones.
    """
    if ride["pickup_location_id"] is None or ride["dropoff_location_id"] is None:
        st.info("Choose a pickup and a dropoff to see the price.")
        return
    price, distance, duration, known = estimate(load_model(), ride)
    problems = find_problems(ride, known, zones)
    if problems:
        show_danger(price, problems)
        return
    with st.container(border=True):
        st.metric("Estimated price, before tip", f"${price:.2f}")
        distance_column, duration_column = st.columns(2)
        distance_column.metric("Typical distance", f"{distance:.1f} mi")
        duration_column.metric("Typical duration", f"{duration:.0f} min")
    if ride["pickup_datetime"].year > 2024:
        st.caption("Based on the 2024 rates: the Manhattan congestion fee added in January "
                   "2025 is not included.")


def main():
    """Show the page."""
    st.set_page_config("NYC taxi fare", "🚕", layout="wide")
    st.html("<style>.stMainBlockContainer {padding-top: 2rem}</style>")
    st.title("🚕 How much will my taxi ride cost?")
    if not MODEL_FILE.exists():
        st.error(f"No trained model in {MODEL_FILE}. Train it first: see the README.")
        st.stop()
    st.session_state.setdefault("next_click", "Pickup")
    outlines, zones = load_zones()

    map_column, form_column = st.columns([3, 2], gap="large")
    with form_column:
        ride = ride_form(zones)
        show_estimate(ride, zones)
    with map_column:
        st.segmented_control("A click on the map sets the", ["Pickup", "Dropoff"],
                             key="next_click", required=True)
        st.pydeck_chart(
            build_map(outlines, zones, ride["pickup_location_id"], ride["dropoff_location_id"]),
            key="map", on_select=on_map_click, selection_mode="single-object", height=MAP_HEIGHT)


main()
