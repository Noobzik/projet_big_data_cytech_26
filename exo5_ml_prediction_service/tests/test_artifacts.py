"""Check the saved model: its archive, its manifest, and its checks."""

import hashlib
import json
import os
from pathlib import Path
import pickle
import stat
import struct
import zipfile

import numpy as np
import pytest

import artifacts
import candidates
import datasets
import evaluation
from conftest import trips

MAY, JUNE = datasets.TRAINING, datasets.VALIDATION
RECEIPT = {"formatVersion": 1, "contractVersion": 1,
           "source": {"sha256": "a" * 64},
           "reference": {"lookupSha256": "b" * 64},
           "completedAt": "2026-12-10T16:31:06Z"}
REPORT = {"task": "M6.2", "runDate": "2026-12-18T09:00:00+00:00",
          "july": {"overall": {"servedTrips": 120, "rmse": 4.5, "mae": 2.25,
                               "r2": None, "errors": {}}}}


def frozen(candidate, passenger_count, directions=()):
    """Fit a candidate on generated May trips and freeze its selection."""
    rows = []
    for i in range(900):
        origin, destination, group = 1 + i % 263, 1 + 7 * i % 263, "internal"
        if i % 3 == 1:
            origin, group = 265, "inbound"
        elif i % 3 == 2:
            destination, group = 265, "outbound"
        count = None if i % 4 == 0 else i % 3
        rows.append((origin, destination, i % 24, i % 7, 20600, count,
                     10.0 + i % 17 + (6.0 if count is None else count),
                     group))
    may = trips(*rows)
    selection = evaluation.freeze(candidate, passenger_count, directions,
                                  may, candidates.baselines(may),
                                  {MAY: RECEIPT, JUNE: RECEIPT})
    model = candidates.fit(candidate, may.of(
        *selection.training_categories), passenger_count, True)
    return model, selection


@pytest.fixture(scope="module")
def saved(tmp_path_factory):
    """Save gradient boosting with the passenger count once."""
    model, selection = frozen(candidates.GRADIENT_BOOSTING, True)
    path = tmp_path_factory.mktemp("saved") / "fare-v1.zip"
    artifacts.publish(path, model, selection, REPORT)
    return path, model


def members(path):
    """Return the bytes of each member of an archive."""
    with zipfile.ZipFile(path) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def write(path, content):
    """Write an archive with the given members."""
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in content.items():
            archive.writestr(name, data)
    return path


def manifest_with(content, **changes):
    """Return the members with changed fields in the manifest."""
    document = json.loads(content[artifacts.MANIFEST])
    document.update(changes)
    return {**content, artifacts.MANIFEST: json.dumps(document)}


def manifest_without(content, key):
    """Return the members without one field in the manifest."""
    document = json.loads(content[artifacts.MANIFEST])
    del document[key]
    return {**content, artifacts.MANIFEST: json.dumps(document)}


def selection_with(content, **changes):
    """Return the members with changed fields in the selection."""
    document = json.loads(content[artifacts.MANIFEST])
    document["selection"].update(changes)
    return {**content, artifacts.MANIFEST: json.dumps(document)}


class Trap:
    """Create a directory when unpickled, as any code in a pickle could."""

    def __init__(self, path):
        self.path = str(path)

    def __reduce__(self):
        return os.mkdir, (self.path,)


def trapped(content, witness):
    """Return the members with a trap as the model, under its own digest."""
    data = pickle.dumps(Trap(witness))
    return manifest_with({**content, artifacts.MODEL: data},
                         modelSha256=hashlib.sha256(data).hexdigest())


@pytest.mark.parametrize("candidate", candidates.PREFERENCE)
@pytest.mark.parametrize("passenger_count", [True, False])
def test_a_saved_model_gives_the_same_estimates(tmp_path, candidate,
                                                passenger_count):
    model, selection = frozen(candidate, passenger_count)
    path = tmp_path / "models" / "fare-v1.zip"
    artifacts.publish(path, model, selection, REPORT)
    loaded, manifest = artifacts.load(path)
    assert type(loaded) is type(model) and loaded is not model
    assert loaded.passenger_count is passenger_count
    probe = artifacts.probe()
    assert np.array_equal(loaded.predict(probe), model.predict(probe))
    assert manifest["selection"]["candidate"] == candidate
    if candidate == candidates.GRADIENT_BOOSTING:
        # The encoder keeps its categories and its encodings.
        for name in ("categories_", "encodings_"):
            for kept, fitted in zip(getattr(loaded.encoder_, name),
                                    getattr(model.encoder_, name)):
                assert np.array_equal(kept, fitted)
        assert loaded.model_.n_iter_ == model.model_.n_iter_
    assert sorted(path.parent.iterdir()) == [path]


def test_the_manifest_describes_the_model_and_its_run(saved):
    path, model = saved
    content = members(path)
    assert sorted(content) == [artifacts.MANIFEST, artifacts.MODEL]
    manifest = json.loads(content[artifacts.MANIFEST])
    _, selection = frozen(candidates.GRADIENT_BOOSTING, True)
    inputs = datasets.inputs(RECEIPT)
    assert list(manifest) == list(artifacts.KEYS)
    assert manifest == {
        "formatVersion": 1, "target": "total_amount", "currency": "USD",
        "selection": selection.as_dict(),
        "model": candidates.describe(model),
        "versions": artifacts.versions(),
        "inputs": {MAY: inputs, JUNE: inputs},
        "evaluation": {"task": "M6.2", "runDate": REPORT["runDate"],
                       "servedTrips": 120, "rmse": 4.5, "mae": 2.25,
                       "r2": None},
        "modelSha256": hashlib.sha256(
            content[artifacts.MODEL]).hexdigest(),
    }
    assert set(manifest["versions"]) == {"python", "numpy", "pyarrow",
                                         "scikit-learn"}
    assert content[artifacts.MANIFEST].decode().splitlines()[1] == (
        '    "formatVersion": 1,')


def test_the_probe_covers_every_key_hour_weekday_and_count():
    probe = artifacts.probe()
    assert len(probe) == 4240
    assert set(probe.pickup_zone) == set(datasets.ZONE_KEYS)
    assert set(probe.destination_zone) == set(datasets.ZONE_KEYS)
    assert len(set(zip(probe.weekday, probe.hour))) == 7 * 24
    assert np.isnan(probe.passengers).any()
    assert set(probe.passengers[~np.isnan(probe.passengers)]) == {
        0.0, 1.0, 2.0, 3.0}
    assert np.array_equal(artifacts.probe().passengers, probe.passengers,
                          equal_nan=True)


def test_every_probe_input_has_its_own_pair_of_zones():
    probe = artifacts.probe()
    pairs = set(zip(probe.pickup_zone.tolist(),
                    probe.destination_zone.tolist()))
    assert len(pairs) == 4240


def test_a_missing_archive(tmp_path):
    with pytest.raises(FileNotFoundError):
        artifacts.load(tmp_path / "fare-v1.zip")


def flipped(content):
    """Change one byte in the middle of the pickled model."""
    data = bytearray(content[artifacts.MODEL])
    data[len(data) // 2] ^= 0xFF
    return {**content, artifacts.MODEL: bytes(data)}


@pytest.mark.parametrize("damage, message", [
    (lambda c: {artifacts.MANIFEST: c[artifacts.MANIFEST]}, "exactly"),
    (lambda c: {artifacts.MODEL: c[artifacts.MODEL]}, "exactly"),
    (lambda c: {}, "exactly"),
    (lambda c: {**c, "notes.txt": b""}, "exactly"),
    (lambda c: {**c, artifacts.MANIFEST: b"{"}, "expected JSON"),
    (lambda c: {**c, artifacts.MANIFEST: b"[]"}, "expected JSON"),
    (lambda c: {**c, artifacts.MANIFEST: b"\xff"}, "expected JSON"),
    (lambda c: {**c, artifacts.MANIFEST: b"\xff\xfe\xfd"}, "expected JSON"),
    (lambda c: manifest_without(c, "currency"), "expected JSON"),
    (lambda c: manifest_with(c, extra=1), "expected JSON"),
    (lambda c: manifest_with(c, selection=[]), "expected JSON"),
    (lambda c: manifest_with(c, formatVersion="1"), "expected JSON"),
    (lambda c: manifest_with(c, formatVersion=2), "format version 2"),
    (lambda c: manifest_with(c, versions={
        **artifacts.versions(), "numpy": "0.0.0"}), "runtime versions"),
    (lambda c: manifest_with(c, versions={
        **artifacts.versions(), "scikit-learn": "1.9.0"}),
     "runtime versions"),
    (flipped, "digest"),
    (lambda c: manifest_with(c, modelSha256="0" * 64), "digest"),
], ids=["no-model", "no-manifest", "empty", "extra-member", "not-json",
        "not-object", "not-utf8", "not-text", "missing-key", "extra-key",
        "selection-not-object", "format-version-string", "format-version-2",
        "numpy-version", "scikit-learn-version", "changed-model-byte",
        "changed-digest"])
def test_a_failed_check_never_unpickles(saved, tmp_path, monkeypatch, damage,
                                        message):
    path = write(tmp_path / "fare-v1.zip", damage(members(saved[0])))
    unpickled = []

    def forbidden(*arguments, **options):
        unpickled.append(arguments)
        raise AssertionError("pickle.loads was reached")

    monkeypatch.setattr(pickle, "loads", forbidden)
    with pytest.raises(ValueError, match=message):
        artifacts.load(path)
    assert unpickled == []


@pytest.mark.parametrize("data", [
    b"", b"not a zip archive", "truncated"], ids=["empty", "text",
                                                  "truncated"])
def test_a_file_that_is_not_a_readable_archive(saved, tmp_path, data):
    if data == "truncated":
        whole = saved[0].read_bytes()
        data = whole[:len(whole) // 2]
    path = tmp_path / "fare-v1.zip"
    path.write_bytes(data)
    with pytest.raises(ValueError, match="not a readable ZIP archive"):
        artifacts.load(path)


def with_entries(change):
    """Return a copy of an archive whose central entries are changed."""
    def copy(source, path):
        with zipfile.ZipFile(path, "w") as archive:
            for name, data in members(source).items():
                archive.writestr(name, data)
            # close() writes the central directory from these entries.
            for info in archive.infolist():
                change(info)
    return copy


def with_compression(method):
    """Return a copy of an archive whose members use a compression."""
    def copy(source, path):
        with zipfile.ZipFile(path, "w", method) as archive:
            for name, data in members(source).items():
                archive.writestr(name, data)
    return copy


def model_data(data, path):
    """Return the offset and the info of the model data in an archive."""
    with zipfile.ZipFile(path) as archive:
        info = archive.getinfo(artifacts.MODEL)
    start = info.header_offset
    name, extra = struct.unpack("<HH", data[start + 26:start + 30])
    return start + 30 + name + extra, info


def with_broken_deflate(source, path):
    """Deflate the members, then make the model start a reserved block."""
    with_compression(zipfile.ZIP_DEFLATED)(source, path)
    data = bytearray(path.read_bytes())
    first, _ = model_data(data, path)
    # The block type sits in bits 1 and 2 of the first byte, so 0xFF
    # announces the reserved type 3, which zlib refuses.
    data[first] = 0xFF
    path.write_bytes(data)


def with_changed_stored_byte(source, path):
    """Copy an archive with one byte of the stored model changed."""
    data = bytearray(source.read_bytes())
    first, info = model_data(data, source)
    data[first + info.file_size // 2] ^= 0xFF
    path.write_bytes(data)


@pytest.mark.parametrize("damage", [
    with_entries(lambda info: setattr(info, "flag_bits",
                                      info.flag_bits | 0x01)),
    with_entries(lambda info: setattr(info, "extract_version", 99)),
    with_entries(lambda info: setattr(info, "flag_bits",
                                      info.flag_bits | 0x20)),
    with_changed_stored_byte,
], ids=["encrypted", "unknown-version", "patched-data",
        "changed-stored-byte"])
def test_an_archive_that_zipfile_cannot_read(saved, tmp_path, monkeypatch,
                                             damage):
    path = tmp_path / "fare-v1.zip"
    damage(saved[0], path)

    def forbidden(*arguments, **options):
        raise AssertionError("pickle.loads was reached")

    monkeypatch.setattr(pickle, "loads", forbidden)
    with pytest.raises(ValueError, match="not a readable ZIP archive") as \
            raised:
        artifacts.load(path)
    assert "\n" not in str(raised.value)


@pytest.mark.parametrize("damage", [
    with_compression(zipfile.ZIP_DEFLATED), with_broken_deflate,
    with_compression(zipfile.ZIP_LZMA),
    with_entries(lambda info: setattr(info, "compress_type", 99)),
], ids=["deflated", "broken-deflate", "lzma", "unknown-method"])
def test_a_compressed_member_is_refused_before_any_read(
        saved, tmp_path, monkeypatch, damage):
    path = tmp_path / "fare-v1.zip"
    damage(saved[0], path)

    def forbidden(*arguments, **options):
        raise AssertionError("a member was read or unpickled")

    monkeypatch.setattr(zipfile.ZipFile, "open", forbidden)
    monkeypatch.setattr(pickle, "loads", forbidden)
    with pytest.raises(ValueError, match="must store its members without "
                       "compression") as raised:
        artifacts.load(path)
    assert "\n" not in str(raised.value)


def test_the_trap_runs_once_the_checks_before_unpickling_pass(saved,
                                                              tmp_path):
    witness = tmp_path / "unpickled"
    path = write(tmp_path / "fare-v1.zip",
                 trapped(members(saved[0]), witness))
    with pytest.raises(ValueError, match="not the candidate"):
        artifacts.load(path)
    assert witness.is_dir()


def repeated_digest(content):
    """Write a wrong digest before the right one in the manifest."""
    text = json.dumps(json.loads(content[artifacts.MANIFEST]))
    return {**content, artifacts.MANIFEST: text.replace(
        "{", '{"modelSha256": "' + "0" * 64 + '", ', 1)}


def nested(content):
    """Nest the inputs of the manifest too deeply to decode."""
    text = manifest_with(content, inputs="DEEP")[artifacts.MANIFEST]
    return {**content, artifacts.MANIFEST: text.replace(
        '"DEEP"', "[" * 100000 + "]" * 100000)}


EVERY = ["internal", "inbound", "outbound"]


@pytest.mark.parametrize("damage, message", [
    (lambda c: manifest_with(c, target="fare_amount"),
     "estimates 'fare_amount' in 'USD', not 'total_amount' in 'USD'"),
    (lambda c: manifest_with(c, currency="EUR"),
     "estimates 'total_amount' in 'EUR', not 'total_amount' in 'USD'"),
    (repeated_digest, "expected JSON"),
    (lambda c: manifest_with(c, evaluation={"rmse": float("nan")}),
     "expected JSON"),
    (lambda c: manifest_with(c, evaluation={"rmse": float("-inf")}),
     "expected JSON"),
    (nested, "expected JSON"),
    (lambda c: selection_with(c, directions=["inbound", "inbound"],
                              trainingCategories=EVERY), "expected JSON"),
    (lambda c: selection_with(c, trainingCategories="internal"),
     "expected JSON"),
    (lambda c: selection_with(c, directions=["inbound"]),
     "training categories of .* do not match its directions"),
    (lambda c: selection_with(c, trainingCategories=EVERY),
     "training categories of .* do not match its directions"),
    (lambda c: selection_with(c, directions=["outbound"],
                              trainingCategories=["outbound", "internal",
                                                  "inbound"]),
     "training categories of .* do not match its directions"),
    (lambda c: selection_with(c, directions=["inbound", "outbound"],
                              trainingCategories=["internal", "inbound"]),
     "training categories of .* do not match its directions"),
], ids=["target", "currency", "repeated-name", "nan", "infinity", "deep",
        "repeated-direction", "categories-not-list",
        "inbound-trained-on-internal", "none-trained-on-every",
        "categories-out-of-order", "category-missing"])
def test_a_manifest_check_runs_before_any_code_of_the_model(
        saved, tmp_path, damage, message):
    witness = tmp_path / "unpickled"
    path = write(tmp_path / "fare-v1.zip",
                 damage(trapped(members(saved[0]), witness)))
    with pytest.raises(ValueError, match=message) as raised:
        artifacts.load(path)
    assert "\n" not in str(raised.value)
    assert not witness.exists()


@pytest.mark.parametrize("name", [artifacts.MODEL, artifacts.MANIFEST])
def test_a_repeated_member_is_refused_before_unpickling(saved, tmp_path,
                                                        name):
    witness = tmp_path / "unpickled"
    path = tmp_path / "fare-v1.zip"
    with pytest.warns(UserWarning, match="Duplicate name"), \
            zipfile.ZipFile(path, "w") as archive:
        archive.writestr(name, members(saved[0])[name])
        # zipfile reads the last member of a name, and the last ones form
        # a coherent archive around the trap.
        for member, data in trapped(members(saved[0]), witness).items():
            archive.writestr(member, data)
    with pytest.raises(ValueError, match="exactly"):
        artifacts.load(path)
    assert not witness.exists()


@pytest.mark.parametrize("data", [b"not a pickle", b"ccandidates\nGone\n."],
                         ids=["not-a-pickle", "class-that-no-longer-exists"])
def test_a_model_that_does_not_unpickle(saved, tmp_path, data):
    content = {**members(saved[0]), artifacts.MODEL: data}
    path = write(tmp_path / "fare-v1.zip", manifest_with(
        content, modelSha256=hashlib.sha256(data).hexdigest()))
    with pytest.raises(ValueError, match="does not load with this code"):
        artifacts.load(path)


@pytest.mark.parametrize("selection", [
    {"candidate": candidates.ZONE_PAIR_MEAN},
    {"passengerCount": False}], ids=["candidate", "passenger-count"])
def test_a_model_that_disagrees_with_its_manifest(saved, tmp_path,
                                                  selection):
    content = members(saved[0])
    found = json.loads(content[artifacts.MANIFEST])["selection"]
    path = write(tmp_path / "fare-v1.zip",
                 manifest_with(content, selection={**found, **selection}))
    with pytest.raises(ValueError, match="not the candidate"):
        artifacts.load(path)


@pytest.mark.parametrize("change", [
    lambda found: {**found, "iterations": found["iterations"] + 1},
    lambda found: {**found, "features": found["features"][:-1]},
    lambda found: {"features": found["features"]},
], ids=["iterations", "features", "no-iterations"])
def test_a_model_that_its_description_does_not_describe(saved, tmp_path,
                                                        change):
    content = members(saved[0])
    found = json.loads(content[artifacts.MANIFEST])["model"]
    path = write(tmp_path / "fare-v1.zip",
                 manifest_with(content, model=change(found)))
    with pytest.raises(ValueError, match="does not match the model "
                       "description of its manifest"):
        artifacts.load(path)


@pytest.mark.parametrize("attribute", ["model_", "destination"])
def test_a_model_without_an_attribute_that_its_description_reads(
        saved, tmp_path, attribute):
    model, _ = artifacts.load(saved[0])
    delattr(model, attribute)
    data = pickle.dumps(model)
    path = write(tmp_path / "fare-v1.zip", manifest_with(
        {**members(saved[0]), artifacts.MODEL: data},
        modelSha256=hashlib.sha256(data).hexdigest()))
    with pytest.raises(ValueError, match="does not match the model "
                       "description of its manifest"):
        artifacts.load(path)


@pytest.mark.parametrize("name, shown", [
    ("model.pkl\nInjected line", "'model.pkl\\nInjected line'"),
    ("model.pkl\rInjected line", "'model.pkl\\rInjected line'"),
], ids=["line-feed", "carriage-return"])
def test_a_member_name_stays_on_one_line_of_the_message(saved, tmp_path,
                                                        name, shown):
    content = members(saved[0])
    path = write(tmp_path / "fare-v1.zip", {
        artifacts.MANIFEST: content[artifacts.MANIFEST],
        name: content[artifacts.MODEL]})
    with pytest.raises(ValueError, match="must hold exactly") as raised:
        artifacts.load(path)
    assert len(str(raised.value).splitlines()) == 1
    assert str(raised.value).endswith(f"not 'manifest.json', {shown}")


def earlier_artifact(tmp_path):
    """Save a zone-pair mean and return its path and bytes."""
    model, selection = frozen(candidates.ZONE_PAIR_MEAN, False)
    path = tmp_path / "models" / "fare-v1.zip"
    artifacts.publish(path, model, selection, REPORT)
    return path, path.read_bytes()


def test_a_failed_replacement_keeps_the_earlier_artifact(tmp_path,
                                                         monkeypatch):
    path, before = earlier_artifact(tmp_path)

    def failing(source, target):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", failing)
    model, selection = frozen(candidates.GRADIENT_BOOSTING, True)
    with pytest.raises(OSError, match="disk full"):
        artifacts.publish(path, model, selection, REPORT)
    assert path.read_bytes() == before
    assert list(path.parent.iterdir()) == [path]


@pytest.mark.parametrize("earlier", [True, False])
def test_different_estimates_after_loading_publish_nothing(
        tmp_path, monkeypatch, earlier):
    if earlier:
        path, before = earlier_artifact(tmp_path)
    else:
        path, before = tmp_path / "models" / "fare-v1.zip", None
    other, _ = frozen(candidates.ZONE_PAIR_MEAN, False)
    load = artifacts.load
    monkeypatch.setattr(artifacts, "load",
                        lambda found: (other, load(found)[1]))
    model, selection = frozen(candidates.GRADIENT_BOOSTING, True)
    with pytest.raises(ValueError, match="changes the estimates"):
        artifacts.publish(path, model, selection, REPORT)
    if earlier:
        assert path.read_bytes() == before
        assert list(path.parent.iterdir()) == [path]
    else:
        assert list(path.parent.iterdir()) == []


class Nudged:
    """Give the estimates of a model, with one moved by one ulp."""

    def __init__(self, model):
        self.model = model

    def predict(self, inputs):
        found = np.array(self.model.predict(inputs), dtype=np.float64)
        found[123] = np.nextafter(found[123], np.inf)
        return found


def test_an_estimate_one_ulp_away_publishes_nothing(tmp_path, monkeypatch):
    path, before = earlier_artifact(tmp_path)
    model, selection = frozen(candidates.GRADIENT_BOOSTING, True)
    probe = artifacts.probe()
    # A tolerance would accept the difference, so only exact equality
    # refuses it.
    assert np.allclose(Nudged(model).predict(probe), model.predict(probe))
    load = artifacts.load

    def nudged(found):
        loaded, manifest = load(found)
        return Nudged(loaded), manifest

    monkeypatch.setattr(artifacts, "load", nudged)
    with pytest.raises(ValueError, match="changes the estimates"):
        artifacts.publish(path, model, selection, REPORT)
    assert path.read_bytes() == before
    assert list(path.parent.iterdir()) == [path]


def test_the_archive_reaches_the_disk_beside_its_destination(tmp_path,
                                                             monkeypatch):
    path, _ = earlier_artifact(tmp_path)
    events, fsync, replace = [], os.fsync, os.replace

    def record_fsync(descriptor):
        status = os.fstat(descriptor)
        events.append(("fsync", status.st_dev, status.st_ino,
                       status.st_size))
        return fsync(descriptor)

    def record_replace(source, target):
        status = os.stat(source)
        events.append(("replace", status.st_dev, status.st_ino,
                       status.st_size, Path(source).parent, Path(target)))
        return replace(source, target)

    monkeypatch.setattr(os, "fsync", record_fsync)
    monkeypatch.setattr(os, "replace", record_replace)
    model, selection = frozen(candidates.GRADIENT_BOOSTING, True)
    artifacts.publish(path, model, selection, REPORT)
    # The renamed file keeps its inode, so the published archive is the
    # temporary file that was synced whole, then renamed in its directory.
    published = os.stat(path)
    file = (published.st_dev, published.st_ino, published.st_size)
    assert events == [("fsync", *file),
                      ("replace", *file, path.parent, path)]
    assert list(path.parent.iterdir()) == [path]


@pytest.mark.skipif(os.name != "posix", reason="needs POSIX file modes")
@pytest.mark.parametrize("earlier", [True, False])
def test_the_published_archive_is_readable_by_its_owner_only(tmp_path,
                                                             earlier):
    if earlier:
        path, _ = earlier_artifact(tmp_path)
        path.chmod(0o644)
    else:
        path = tmp_path / "models" / "fare-v1.zip"
    model, selection = frozen(candidates.GRADIENT_BOOSTING, True)
    artifacts.publish(path, model, selection, REPORT)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_an_interrupted_publication_keeps_the_earlier_artifact(
        tmp_path, monkeypatch):
    path, before = earlier_artifact(tmp_path)

    def interrupted(found):
        raise KeyboardInterrupt

    monkeypatch.setattr(artifacts, "load", interrupted)
    model, selection = frozen(candidates.GRADIENT_BOOSTING, True)
    with pytest.raises(KeyboardInterrupt):
        artifacts.publish(path, model, selection, REPORT)
    assert path.read_bytes() == before
    assert list(path.parent.iterdir()) == [path]


def test_an_interrupt_after_the_replacement_keeps_the_new_artifact(
        tmp_path, monkeypatch):
    path, before = earlier_artifact(tmp_path)
    replace = os.replace

    def replace_then_interrupt(source, target):
        replace(source, target)
        raise KeyboardInterrupt

    monkeypatch.setattr(os, "replace", replace_then_interrupt)
    model, selection = frozen(candidates.GRADIENT_BOOSTING, True)
    with pytest.raises(KeyboardInterrupt):
        artifacts.publish(path, model, selection, REPORT)
    assert path.read_bytes() != before
    loaded, manifest = artifacts.load(path)
    assert manifest["selection"]["candidate"] == "gradient_boosting"
    probe = artifacts.probe()
    assert np.array_equal(loaded.predict(probe), model.predict(probe))
    assert list(path.parent.iterdir()) == [path]


def test_a_failed_removal_keeps_the_error_that_stopped_the_publication(
        tmp_path, monkeypatch):
    path, before = earlier_artifact(tmp_path)
    other, _ = frozen(candidates.ZONE_PAIR_MEAN, False)
    load = artifacts.load

    def busy(found):
        raise PermissionError("the temporary archive is busy")

    monkeypatch.setattr(artifacts, "load",
                        lambda found: (other, load(found)[1]))
    monkeypatch.setattr(os, "unlink", busy)
    model, selection = frozen(candidates.GRADIENT_BOOSTING, True)
    with pytest.raises(ValueError, match="changes the estimates"):
        artifacts.publish(path, model, selection, REPORT)
    assert path.read_bytes() == before
    # The temporary archive that could not be removed stays beside it.
    left = sorted(set(path.parent.iterdir()) - {path})
    assert len(left) == 1 and left[0].name.startswith(".fare-v1.zip.")
