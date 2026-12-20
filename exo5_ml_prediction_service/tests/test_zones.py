"""Tests du référentiel utilisé dans la démonstration."""

import pytest

from zones import load_zones


def write_zones(tmp_path, count=265, duplicate=False):
    """Crée un référentiel synthétique pour les tests du parseur."""
    path = tmp_path / "insertion.sql"
    rows = [f"    ({i}, 'Manhattan', 'Zone {i}', 'Yellow Zone'),"
            for i in range(1, count + 1)]
    rows[0] = "    (1, 'Manhattan', 'Prince''s Bay', 'Yellow Zone'),"
    if duplicate:
        rows.append(rows[0])
    path.write_text("\n".join(rows), encoding="utf-8")
    return path


def test_all_zone_labels(tmp_path):
    zones = load_zones(write_zones(tmp_path))
    assert len(zones) == 265
    assert zones[1] == "Prince's Bay — Manhattan (ID 1)"
    assert zones[265] == "Zone 265 — Manhattan (ID 265)"


def test_incomplete_zone_reference(tmp_path):
    with pytest.raises(ValueError, match="incomplet"):
        load_zones(write_zones(tmp_path, count=264))


def test_duplicate_zone_reference(tmp_path):
    with pytest.raises(ValueError, match="double"):
        load_zones(write_zones(tmp_path, duplicate=True))
