"""Taxi zones shown by the app: outlines, names, and the rate code of a route."""

import json

import numpy as np
import pandas as pd

from taxi_fare import config

ZONES_FILE = config.PROJECT_DIR / "assets" / "taxi_zones.geojson"

NEWARK_ZONE = 1
JFK_ZONE = 132
OUTSIDE_ZONE = 265

STANDARD_RATE = 1
JFK_RATE = 2
NEWARK_RATE = 3
SUBURB_RATE = 4


def load_outlines():
    """Read the outlines of the taxi zones.

    Returns
    -------
    dict
        GeoJSON collection, with ``zone_id``, ``name``, ``borough``, ``lon`` and ``lat`` as
        properties of each zone.
    """
    return json.loads(ZONES_FILE.read_text(encoding="utf-8"))


def zone_table(outlines):
    """List the zones a customer can choose, sorted by label.

    Zone 265 (anywhere outside New York City) has no outline: it is added at the end.

    Parameters
    ----------
    outlines : dict
        Result of ``load_outlines``.

    Returns
    -------
    pandas.DataFrame
        ``name``, ``borough``, ``lon``, ``lat`` and ``label``, indexed by ``zone_id``.
    """
    zones = pd.DataFrame([feature["properties"] for feature in outlines["features"]])
    zones = zones.set_index("zone_id")
    zones["label"] = zones["name"] + " (" + zones["borough"] + ")"
    zones.loc[zones["borough"] == "EWR", "label"] = "Newark Airport (New Jersey)"
    # a few neighbouring zones have the same name (Corona, the harbor islands)
    same = zones["label"].duplicated(keep=False)
    zones.loc[same, "label"] += ", zone " + zones.index[same].astype(str)
    zones = zones.sort_values("label")
    zones.loc[OUTSIDE_ZONE, ["name", "borough", "label"]] = [
        "Outside New York City", "Outside", "Outside New York City"]
    return zones


def suggest_rate_code(pickup_zone, dropoff_zone, zones):
    """Find the rate code most used on a route.

    Checked on the rides of October 2024: it is the code of 96 % of the rides between JFK
    and Manhattan, 84 % of the rides to Newark airport, 98 % of the other rides inside the
    city, but only 50 % of the rides that leave the city.

    Parameters
    ----------
    pickup_zone : int
        Pickup zone.
    dropoff_zone : int
        Dropoff zone.
    zones : pandas.DataFrame
        Result of ``zone_table``.

    Returns
    -------
    int
        2 (JFK flat fare) between JFK and Manhattan, 3 to Newark airport, 4 (Nassau or
        Westchester) outside the city, otherwise 1.
    """
    if dropoff_zone == NEWARK_ZONE:
        return NEWARK_RATE
    if dropoff_zone == OUTSIDE_ZONE:
        return SUBURB_RATE
    if JFK_ZONE in (pickup_zone, dropoff_zone):
        other = dropoff_zone if pickup_zone == JFK_ZONE else pickup_zone
        if zones.loc[other, "borough"] == "Manhattan":
            return JFK_RATE
    return STANDARD_RATE


def manhattan_zones():
    """List the zones of Manhattan.

    Returns
    -------
    set of int
        Zone numbers whose borough is Manhattan.
    """
    zones = zone_table(load_outlines())
    return {int(zone) for zone in zones.index[zones["borough"] == "Manhattan"]}


def usual_rate_codes(pickup_zones, dropoff_zones, manhattan):
    """Apply ``suggest_rate_code`` to many rides at once.

    Parameters
    ----------
    pickup_zones : array-like of int
        Pickup zone of each ride.
    dropoff_zones : array-like of int
        Dropoff zone of each ride.
    manhattan : set of int
        Result of ``manhattan_zones``.

    Returns
    -------
    numpy.ndarray of int
        The rate code found from the zones for each ride.
    """
    pickup = np.asarray(pickup_zones)
    dropoff = np.asarray(dropoff_zones)
    in_manhattan = list(manhattan)
    jfk = (((pickup == JFK_ZONE) & np.isin(dropoff, in_manhattan))
           | ((dropoff == JFK_ZONE) & np.isin(pickup, in_manhattan)))
    return np.select([dropoff == NEWARK_ZONE, dropoff == OUTSIDE_ZONE, jfk],
                     [NEWARK_RATE, SUBURB_RATE, JFK_RATE], STANDARD_RATE)
