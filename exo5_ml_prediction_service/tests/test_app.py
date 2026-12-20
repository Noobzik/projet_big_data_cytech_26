"""Zones of the app, and the page itself with a model trained on fake trips."""

import pytest
from streamlit.testing.v1 import AppTest

from taxi_fare import config, evaluation
from taxi_fare.models import get_model
from taxi_fare.zones import OUTSIDE_ZONE, load_outlines, suggest_rate_code, zone_table

JFK, LAGUARDIA, NEWARK, UPPER_EAST_SIDE, MIDTOWN = 132, 138, 1, 236, 161


@pytest.fixture(scope="module")
def zones():
    """Table of the real zones."""
    return zone_table(load_outlines())


def test_every_zone_can_be_chosen(zones):
    assert set(zones.index) == set(range(1, 264)) | {OUTSIDE_ZONE}
    assert zones["label"].is_unique
    inside = zones.drop(OUTSIDE_ZONE)
    assert inside["lon"].between(-74.3, -73.6).all()
    assert inside["lat"].between(40.4, 41.0).all()


@pytest.mark.parametrize("pickup, dropoff, expected", [
    (JFK, UPPER_EAST_SIDE, 2),
    (UPPER_EAST_SIDE, JFK, 2),
    (JFK, LAGUARDIA, 1),
    (JFK, NEWARK, 3),
    (UPPER_EAST_SIDE, OUTSIDE_ZONE, 4),
    (UPPER_EAST_SIDE, MIDTOWN, 1),
])
def test_suggested_rate_code(zones, pickup, dropoff, expected):
    assert suggest_rate_code(pickup, dropoff, zones) == expected


@pytest.fixture
def page(monkeypatch, tmp_path, trips):
    """The page, with a small model instead of the real one."""
    monkeypatch.setattr(config, "MODELS_DIR", tmp_path)
    pipeline = get_model("route_linear", min_pair_count=2).fit(trips, trips[config.TARGET])
    evaluation.save_model(pipeline, {}, tmp_path / "lightgbm_final.joblib")
    return AppTest.from_file(str(config.PROJECT_DIR / "app.py"), default_timeout=60)


def test_page_asks_for_the_zones(page):
    page.run()
    assert not page.exception
    assert "Choose a pickup" in page.info[0].value


def test_page_shows_a_price(page):
    page.session_state["pickup"] = JFK
    page.session_state["dropoff"] = UPPER_EAST_SIDE
    page.run()
    assert not page.exception
    assert page.metric[0].value.startswith("$")
    assert "JFK flat fare" in page.expander[0].label
    assert not any("DO NOT TRUST" in text.value for text in page.markdown)


@pytest.mark.parametrize("dropoff, message", [
    (OUTSIDE_ZONE, "leaves New York City"),
    (2, "Almost no taxi"),
])
def test_page_shows_a_red_box_for_unreliable_prices(page, dropoff, message):
    page.session_state["pickup"] = JFK
    page.session_state["dropoff"] = dropoff
    page.run()
    danger = next(text.value for text in page.markdown if "DO NOT TRUST" in text.value)
    assert message in danger
    assert not page.metric  # the price is not shown as a normal one


@pytest.mark.parametrize("rate, message", [(5, "negotiated"), (1, "not the usual one")])
def test_page_shows_a_red_box_for_an_unusual_rate(page, rate, message):
    page.session_state["pickup"] = JFK
    page.session_state["dropoff"] = UPPER_EAST_SIDE
    page.run()
    page.selectbox(key="rate_2").select(rate).run()
    assert any("DO NOT TRUST" in text.value and message in text.value for text in page.markdown)


def test_page_without_a_model(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "MODELS_DIR", tmp_path)
    page = AppTest.from_file(str(config.PROJECT_DIR / "app.py"), default_timeout=60).run()
    assert "No trained model" in page.error[0].value


def test_page_uses_the_model_given_after_the_arguments(monkeypatch, tmp_path, trips):
    monkeypatch.setattr(config, "MODELS_DIR", tmp_path / "empty")  # no lightgbm_final there
    pipeline = get_model("route_linear", min_pair_count=2).fit(trips, trips[config.TARGET])
    evaluation.save_model(pipeline, {}, tmp_path / "quickstart.joblib")
    monkeypatch.setattr("sys.argv", ["app.py", "--model", str(tmp_path / "quickstart.joblib")])
    page = AppTest.from_file(str(config.PROJECT_DIR / "app.py"), default_timeout=60).run()
    assert not page.error
