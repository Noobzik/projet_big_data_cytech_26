"""Write and read the saved model of interface I10.

Training saves the model that the July test scored, and inference loads it.
The artifact is a ZIP archive with exactly two members. ``model.pkl`` holds
the pickled model, its encoder and its learned tables included.
``manifest.json`` holds the format version, the target and its currency,
the frozen selection, the model description, the runtime versions, the
inputs of each partition frozen with the selection, the July scores, and
the SHA-256 of ``model.pkl``.

A publication writes a temporary archive beside the destination, loads it
back with ``load``, requires the same estimates as the model in memory on a
fixed probe, and only then replaces the destination. A failure before the
replacement removes the temporary archive and leaves the destination as it
was.

The members are stored without compression. ``load`` checks the member
names and refuses a compressed member before it reads any. It then checks
the manifest, the runtime versions, and the digest before it unpickles the
model, and finally compares the model with its manifest. Unpickling
executes code, so an artifact must be loaded only from a trusted source.
The digest detects a corrupted ``model.pkl``, not an archive whose two
members were both replaced. No digest covers ``manifest.json``. The CRC-32
of the archive detects its accidental damage, not a deliberate edit.
"""

import contextlib
import hashlib
import json
import os
from pathlib import Path
import pickle
import platform
import tempfile
import zipfile

import numpy as np
import pyarrow
import sklearn

import candidates
import datasets
import inference
import strict_json

ARCHIVE = Path("models") / "fare-v1.zip"
FORMAT_VERSION = 1
TARGET, CURRENCY = "total_amount", "USD"
MODEL, MANIFEST = "model.pkl", "manifest.json"
KEYS = ("formatVersion", "target", "currency", "selection", "model",
        "versions", "inputs", "evaluation", "modelSha256")
CLASSES = {candidates.ZONE_PAIR_MEAN: candidates.ZonePairMean,
           candidates.GRADIENT_BOOSTING: candidates.GradientBoosting}


def versions():
    """Return the versions of Python and of the runtime libraries.

    Returns
    -------
    dict of str to str
        Version by name.
    """
    return {"python": platform.python_version(), "numpy": np.__version__,
            "pyarrow": pyarrow.__version__,
            "scikit-learn": sklearn.__version__}


def probe():
    """Return the fixed inputs on which a saved model is compared.

    Returns
    -------
    inference.Inputs
        4,240 inputs, each with its own pair of zones. Every key of the
        lookup appears at both ends, every hour of every weekday appears,
        and the passenger count takes the values 0 to 3 and the unknown
        state.
    """
    keys = np.array(datasets.ZONE_KEYS, dtype=np.int64)
    index = np.arange(16 * len(keys), dtype=np.int64)
    # 7 and the 265 keys have no common divisor, so the destinations also
    # run through every key. Each of the 16 rounds of pickups shifts the
    # destinations by one more key, so no pair of zones repeats.
    return inference.Inputs(
        pickup_zone=keys[index % len(keys)],
        destination_zone=keys[(7 * index + index // len(keys))
                              % len(keys)],
        hour=index % 24, weekday=index // 24 % 7,
        passengers=np.where(index % 5 == 4, np.nan,
                            index % 5).astype(np.float64))


def manifest(model, selection, report, data):
    """Describe a model and the run that tested it.

    Parameters
    ----------
    model : ZonePairMean or GradientBoosting
        Model that the July test scored.
    selection : evaluation.Selection
        Frozen selection of the model.
    report : dict
        Report of the run, with ``task``, ``runDate``, and ``july``.
    data : bytes
        Pickled model.

    Returns
    -------
    dict
        The content of ``manifest.json``, with the keys of ``KEYS``.
    """
    july = report["july"]["overall"]
    return {
        "formatVersion": FORMAT_VERSION,
        "target": TARGET,
        "currency": CURRENCY,
        "selection": selection.as_dict(),
        "model": candidates.describe(model),
        "versions": versions(),
        "inputs": {month: datasets.inputs(json.loads(receipt))
                   for month, receipt in selection.receipts},
        "evaluation": {"task": report["task"], "runDate": report["runDate"],
                       **{name: july[name] for name in
                          ("servedTrips", "rmse", "mae", "r2")}},
        "modelSha256": hashlib.sha256(data).hexdigest(),
    }


def publish(path, model, selection, report):
    """Save a tested model at a path, replacing it only once verified.

    Parameters
    ----------
    path : str or pathlib.Path
        Destination archive. Its directory is created when missing.
    model : ZonePairMean or GradientBoosting
        Model that the July test scored.
    selection : evaluation.Selection
        Frozen selection of the model.
    report : dict
        Report of the run, with ``task``, ``runDate``, and ``july``.

    Raises
    ------
    ValueError
        If the archive does not load back, or if the loaded model does not
        give exactly the same estimates on ``probe``.
    OSError
        If the archive cannot be written or moved.

    Notes
    -----
    The exception raised is always the one that stopped the publication,
    an interrupt included. Before the replacement, the destination is
    unchanged and the temporary archive is removed, unless its removal
    fails. Once the replacement is done, the destination holds the whole
    new archive, even if the publication is stopped afterwards. The
    published archive keeps the mode 0600 of its temporary file.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = pickle.dumps(model)
    document = manifest(model, selection, report, data)
    handle, temporary = tempfile.mkstemp(prefix=f".{path.name}.",
                                         suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(handle, "wb") as file:
            with zipfile.ZipFile(file, "w") as archive:
                archive.writestr(MANIFEST, json.dumps(
                    document, indent=4, allow_nan=False) + "\n")
                archive.writestr(MODEL, data)
            file.flush()
            os.fsync(file.fileno())
        loaded, _ = load(temporary)
        inputs = probe()
        if not np.array_equal(model.predict(inputs), loaded.predict(inputs)):
            raise ValueError("the saved model changes the estimates")
        os.replace(temporary, path)
    except BaseException:
        # After the replacement the temporary name no longer exists, and a
        # failed removal must not hide what stopped the publication.
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def load(path):
    """Load a saved model after checking its archive.

    Parameters
    ----------
    path : str or pathlib.Path
        Archive written by ``publish``.

    Returns
    -------
    model : ZonePairMean or GradientBoosting
        The saved model.
    manifest : dict
        The content of ``manifest.json``.

    Raises
    ------
    FileNotFoundError
        If the archive does not exist.
    ValueError
        If ``zipfile`` cannot read the file and its members, if the members
        are not exactly ``model.pkl`` and ``manifest.json``, each once, if
        a member is compressed, which is refused before any member is
        read, if the manifest is not the expected strict JSON object, if
        its format version differs from that of this code, if its target
        and currency are not ``total_amount`` in ``USD``, if its training
        categories do not match its directions, if its runtime versions
        differ from those of this code, if ``model.pkl`` does not match its
        digest, if it does not unpickle, or if the model is not the
        candidate of the manifest or does not match its model description.
        Only these two last checks run after the model is unpickled.
    """
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            if sorted(names) != sorted([MODEL, MANIFEST]):
                # repr keeps the message on one line whatever a name holds.
                raise ValueError(
                    f"{path} must hold exactly {MODEL} and {MANIFEST}, "
                    f"not {', '.join(map(repr, names)) or 'nothing'}")
            # publish stores its members, so no codec ever runs and a
            # member reads no more bytes than the file holds.
            if any(info.compress_type != zipfile.ZIP_STORED
                   for info in archive.infolist()):
                raise ValueError(
                    f"{path} must store its members without compression")
            data = archive.read(MODEL)
            text = archive.read(MANIFEST)
    except (zipfile.BadZipFile, EOFError, RuntimeError) as error:
        # zipfile raises RuntimeError for an encrypted member and its
        # subclass NotImplementedError for an unknown version or flag. A
        # changed byte of a stored member fails its CRC-32 with BadZipFile.
        raise ValueError(f"{path} is not a readable ZIP archive: {error}")
    try:
        document = strict_json.loads(text)
    except ValueError:
        document = None
    if not _expected(document):
        raise ValueError(f"{MANIFEST} of {path} is not the expected JSON")
    if document["formatVersion"] != FORMAT_VERSION:
        raise ValueError(f"{path} has format version "
                         f"{document['formatVersion']}, not {FORMAT_VERSION}")
    if (document["target"], document["currency"]) != (TARGET, CURRENCY):
        raise ValueError(
            f"{path} estimates {document['target']!r} in "
            f"{document['currency']!r}, not {TARGET!r} in {CURRENCY!r}")
    selection = document["selection"]
    # A model estimates a direction only if it learned every category. This
    # repeats the rule of evaluation.Selection.training_categories, because
    # inference must not import the training modules.
    if selection["trainingCategories"] != (
            list(datasets.CATEGORIES) if selection["directions"]
            else ["internal"]):
        raise ValueError(f"the training categories of {path} do not match "
                         "its directions")
    if document["versions"] != versions():
        raise ValueError(f"{path} was saved with the runtime versions "
                         f"{document['versions']}, not {versions()}")
    if hashlib.sha256(data).hexdigest() != document["modelSha256"]:
        raise ValueError(f"{MODEL} of {path} does not match its digest")
    try:
        model = pickle.loads(data)
    except Exception as error:
        # A model pickled by another version of candidates.py can fail in
        # many ways, such as a class that no longer exists.
        raise ValueError(f"{MODEL} of {path} does not load with this code: "
                         f"{error!r}")
    if (not isinstance(model, CLASSES[selection["candidate"]])
            or getattr(model, "passenger_count", None)
            != selection["passengerCount"]):
        raise ValueError(f"the model of {path} is not the candidate of its "
                         "manifest")
    try:
        description = candidates.describe(model)
    except AttributeError:
        # A model pickled by other code can lack an attribute that the
        # description reads, and it then matches no description.
        description = None
    if description != document["model"]:
        raise ValueError(f"the model of {path} does not match the model "
                         "description of its manifest")
    return model, document


def _expected(document):
    # The fields that loading and inference read must have their types, so
    # a damaged manifest fails here and not in a later lookup. Only known
    # directions, all strings, reach the set that finds a repeated one.
    if not isinstance(document, dict) or sorted(document) != sorted(KEYS):
        return False
    selection = document["selection"]
    return (type(document["formatVersion"]) is int
            and isinstance(document["versions"], dict)
            and isinstance(document["modelSha256"], str)
            and isinstance(selection, dict)
            and selection.get("candidate") in candidates.PREFERENCE
            and type(selection.get("passengerCount")) is bool
            and isinstance(selection.get("directions"), list)
            and all(direction in datasets.DIRECTIONS
                    for direction in selection["directions"])
            and len(set(selection["directions"]))
            == len(selection["directions"])
            and isinstance(selection.get("trainingCategories"), list))
