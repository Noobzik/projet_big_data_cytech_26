"""Decode JSON text as RFC 8259 defines it, with one meaning per text.

The ``json`` module of Python also accepts the tokens ``NaN``,
``Infinity``, and ``-Infinity``, keeps the last value of a name repeated in
an object, and raises ``RecursionError`` on a document nested too deeply.
``loads`` refuses all three with ``ValueError``, like any text that is not
JSON.
"""

import json


def loads(text, parse_int=int):
    """Decode a strict JSON document.

    Parameters
    ----------
    text : str or bytes
        JSON text. ``json`` reads bytes as UTF-8, UTF-16, or UTF-32.
    parse_int : callable, optional
        Called with the text of each integer literal. The default, ``int``,
        raises ``ValueError`` beyond the integer string conversion limit of
        Python, 4,300 digits by default.

    Returns
    -------
    object
        The decoded document.

    Raises
    ------
    ValueError
        If bytes do not decode as text, or if the text is not JSON, holds
        ``NaN``, ``Infinity``, or ``-Infinity``, repeats a name in an
        object, or is nested too deeply to decode.
    """
    try:
        return json.loads(text, parse_int=parse_int,
                          parse_constant=_constant,
                          object_pairs_hook=_object)
    except RecursionError:
        raise ValueError("the JSON document is nested too deeply") from None


def _constant(token):
    raise ValueError(f"{token} is not a JSON value")


def _object(pairs):
    found = {}
    for name, value in pairs:
        if name in found:
            # repr keeps the message on one line whatever the name holds.
            raise ValueError(f"a JSON object repeats the name {name!r}")
        found[name] = value
    return found
