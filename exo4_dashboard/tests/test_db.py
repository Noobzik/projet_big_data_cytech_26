"""Tests de l'adresse du Data Warehouse."""
from sqlalchemy.engine import make_url

from dashboard.db import database_url


def test_defaults_point_to_the_local_stack():
    url = database_url({})
    assert url.drivername == "postgresql+psycopg"
    assert (url.host, url.port, url.database) == ("localhost", 5432,
                                                  "nyc_dw")
    assert url.username == "nyc"


def test_environment_overrides_defaults_and_ignores_blanks():
    url = database_url({"POSTGRES_HOST": "postgres", "POSTGRES_PORT": "5433",
                        "POSTGRES_DB": "  "})
    assert (url.host, url.port, url.database) == ("postgres", 5433,
                                                  "nyc_dw")


def test_password_with_special_characters_survives_the_url():
    password = "p@ss:w/rd%"
    url = database_url({"POSTGRES_PASSWORD": password})
    rendered = url.render_as_string(hide_password=False)
    assert make_url(rendered).password == password


def test_password_is_hidden_when_printed():
    url = database_url({"POSTGRES_PASSWORD": "tres-secret"})
    assert "tres-secret" not in str(url)
