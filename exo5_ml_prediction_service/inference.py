"""Apply the request rules of the prediction specification and estimate.

A request is a JSON object with at most the fields of ``FIELDS``, which
``check_request`` checks. Any other document, and an object with another
field, is not a request, so an outcome such as ``total_amount`` can never
enter. ``decode`` reads the text of a request as strict JSON, where an
integer literal too long for Python to convert becomes a float, so it is
refused like any other value that is not an integer. A request receives an
estimate, or one refusal reason, the first that applies in this order:
``missing_zone_key``, ``unmatched_zone_key``, ``zone_264``,
``zone_265_both_ends``, ``invalid_pickup_datetime``,
``invalid_passenger_count``, ``inbound_disabled``, and
``outbound_disabled``. The zone reasons come from ``datasets.zone_group``,
the function that sorts the historical trips. A refusal carries no amount.

The pickup date and time is a New York wall-clock time written
``YYYY-MM-DDTHH:MM[:SS[.ffffff]]``, without an offset. It must match exactly
one instant in ``America/New_York``, and it is never converted. The zone is
read from the system database or the ``tzdata`` package only once a pickup
date and time passed its other checks. Its hour and weekday are derived as
``datasets`` derives them from ``tpep_pickup_datetime``. A zone key or a
passenger count is never converted, so a boolean, a number with a decimal
point, and a string are not integers.
"""

from dataclasses import dataclass
from datetime import datetime
import re
from zoneinfo import ZoneInfo

import numpy as np

import datasets
import strict_json

FIELDS = ("pickup_datetime", "pickup_zone", "destination_zone",
          "passenger_count")
PICKUP_PATTERN = re.compile(
    r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2})"
    r"(?::([0-9]{2})(?:\.([0-9]{6}))?)?")
NEW_YORK = "America/New_York"


@dataclass(frozen=True)
class Inputs:
    """Model inputs of requests, one array entry per request.

    The attributes are the only inputs that the models read. No target,
    date, or group exists for a request.

    Attributes
    ----------
    pickup_zone, destination_zone : numpy.ndarray of int64
        Zone keys.
    hour : numpy.ndarray of int64
        Local pickup hour, from 0 to 23.
    weekday : numpy.ndarray of int64
        Local pickup weekday, from 0 for Monday to 6 for Sunday.
    passengers : numpy.ndarray of float64
        Passenger count, NaN when it is unknown.
    """

    pickup_zone: np.ndarray
    destination_zone: np.ndarray
    hour: np.ndarray
    weekday: np.ndarray
    passengers: np.ndarray

    def __len__(self):
        return len(self.pickup_zone)


def decode(text):
    """Decode the text of a request as strict JSON.

    Parameters
    ----------
    text : str
        JSON text of the request.

    Returns
    -------
    object
        Decoded document, not yet checked by ``check_request``. An integer
        literal beyond the integer string conversion limit of Python
        becomes an infinite float.

    Raises
    ------
    ValueError
        If ``strict_json.loads`` refuses the text.
    """
    return strict_json.loads(text, parse_int=_integer)


def check_request(document):
    """Require a JSON object whose fields are all in ``FIELDS``.

    Parameters
    ----------
    document : object
        Decoded JSON document.

    Raises
    ------
    ValueError
        If the document is not an object or holds a field outside
        ``FIELDS``.
    """
    if not isinstance(document, dict):
        raise ValueError("a request is a JSON object")
    extra = sorted(set(document) - set(FIELDS))
    if extra:
        # repr keeps the message on one line whatever a name holds.
        raise ValueError(
            f"a request has no field {', '.join(map(repr, extra))}")


def prepare(request, directions):
    """Apply the request rules and build the model inputs.

    Parameters
    ----------
    request : object
        Decoded JSON document of the request.
    directions : sequence of str
        Directions of ``datasets.DIRECTIONS`` that the saved selection
        enabled.

    Returns
    -------
    reason : str or None
        First refusal reason that applies, None when the request is served.
    inputs : Inputs or None
        One-row inputs of a served request, None for a refusal.

    Raises
    ------
    ValueError
        If the document is not an object or holds a field outside
        ``FIELDS``.
    zoneinfo.ZoneInfoNotFoundError
        If no time zone data holds ``America/New_York`` when a pickup date
        and time passed the other checks. This is never a refusal.
    """
    check_request(request)
    origin = _zone(request.get("pickup_zone"))
    destination = _zone(request.get("destination_zone"))
    group = datasets.GROUPS[datasets.zone_group(origin, destination)[0]]
    if group in datasets.REFUSALS:
        return group, None
    when = _pickup(request.get("pickup_datetime"))
    if when is None:
        return "invalid_pickup_datetime", None
    count = request.get("passenger_count")
    if count is None:
        passengers = np.nan
    elif type(count) is int and count >= 0:
        try:
            passengers = float(count)
        except OverflowError:
            # The models read the count as a float64. A count below
            # 2**1024 - 2**970 rounds to a finite float64, and any larger
            # count overflows.
            return "invalid_passenger_count", None
    else:
        return "invalid_passenger_count", None
    if group in datasets.DIRECTIONS and group not in directions:
        return f"{group}_disabled", None
    return None, Inputs(
        pickup_zone=np.array([request["pickup_zone"]], dtype=np.int64),
        destination_zone=np.array([request["destination_zone"]],
                                  dtype=np.int64),
        hour=np.array([when.hour], dtype=np.int64),
        weekday=np.array([when.weekday()], dtype=np.int64),
        passengers=np.array([passengers], dtype=np.float64))


def estimate(request, model, directions):
    """Estimate the total amount of one request, or refuse it.

    Parameters
    ----------
    request : object
        Decoded JSON document of the request.
    model : ZonePairMean or GradientBoosting
        Saved model.
    directions : sequence of str
        Directions that the saved selection enabled.

    Returns
    -------
    dict
        ``status`` (``estimated`` or ``refused``), ``estimate_usd``, the
        unrounded estimate in US dollars or None, and ``reason``, None or
        the refusal reason.

    Raises
    ------
    ValueError
        If the document is not a request.
    zoneinfo.ZoneInfoNotFoundError
        If no time zone data holds ``America/New_York``, as in ``prepare``.
    """
    reason, inputs = prepare(request, directions)
    if reason is not None:
        return {"status": "refused", "estimate_usd": None, "reason": reason}
    return {"status": "estimated",
            "estimate_usd": float(model.predict(inputs)[0]), "reason": None}


def _integer(literal):
    try:
        return int(literal)
    except ValueError:
        # The JSON scanner passes only valid integer literals, so this is
        # the conversion limit. The float is infinite, which no integer rule
        # accepts, and the limit of Python stays in force.
        return float(literal)


def _zone(value):
    # Only an integer of the lookup matches, so True, 161.0, and "161" stay
    # unmatched although Python finds them in a range.
    missing = value is None
    matched = type(value) is int and value in datasets.ZONE_KEYS
    return datasets.zone_state(
        np.array([value if matched else -1], dtype=np.int64),
        np.array([missing]), np.array([not missing and not matched]))


def _pickup(value):
    if not isinstance(value, str):
        return None
    found = PICKUP_PATTERN.fullmatch(value)
    if found is None:
        return None
    try:
        # The fields are given to the constructor, which refuses an hour of
        # 24 that fromisoformat would turn into the next midnight.
        when = datetime(*(int(part or 0) for part in found.groups()))
    except ValueError:
        return None
    # The zone is read at its first use, not at import, so a process
    # without time zone data can still import this module. ZoneInfo keeps
    # the zone once read.
    local = when.replace(tzinfo=ZoneInfo(NEW_YORK))
    # Under PEP 495, the two folds of a wall-clock time give different
    # offsets exactly when the time is skipped or repeated.
    if local.replace(fold=0).utcoffset() != local.replace(fold=1).utcoffset():
        return None
    return when
