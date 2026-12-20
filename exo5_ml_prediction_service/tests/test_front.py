"""Tests du front-end Streamlit (option), exécuté sans navigateur."""
import pytest

testing = pytest.importorskip("streamlit.testing.v1")


def selectbox(app, label):
    """La liste déroulante de la page qui porte ce libellé."""
    return next(box for box in app.selectbox if box.label == label)


@pytest.fixture
def front(fare_model, tmp_path, monkeypatch):
    """La page du front-end, avec le modèle des tests."""
    path = tmp_path / "model.joblib"
    fare_model.save(path)
    monkeypatch.setenv("MODEL_PATH", str(path))
    return testing.AppTest.from_file("../front.py", default_timeout=30)


def test_front_prices_the_default_trip(front):
    front.run()
    assert not front.exception
    assert front.metric[0].label == "Prix estimé"
    assert front.metric[0].value.endswith(" $")


def test_flex_fare_sends_no_rate_code(front):
    front.run()
    selectbox(front, "Paiement").set_value(0).run()
    assert not front.exception
    assert selectbox(front, "Tarif").disabled
    assert front.metric[0].label == "Prix estimé"


def test_front_explains_how_to_get_a_model(tmp_path, monkeypatch):
    monkeypatch.setenv("MODEL_PATH", str(tmp_path / "absent.joblib"))
    front = testing.AppTest.from_file("../front.py", default_timeout=30)
    front.run()
    assert "train.py" in front.error[0].value
    assert not front.metric
