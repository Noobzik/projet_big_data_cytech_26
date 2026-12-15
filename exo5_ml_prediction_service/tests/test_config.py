"""Tests de la lecture de la configuration."""

import pytest

from taxi_fare.config import DEFAULT_BUCKET, load_s3_settings

COMPLETE_ENV = {
    "S3_ENDPOINT": "http://localhost:9000",
    "S3_ACCESS_KEY": "access",
    "S3_SECRET_KEY": "secret",
    "S3_BUCKET": "autre-bucket",
}


def test_lit_toutes_les_variables():
    """Les quatre variables sont reprises telles quelles."""
    settings = load_s3_settings(COMPLETE_ENV)
    assert settings.endpoint == "http://localhost:9000"
    assert settings.bucket == "autre-bucket"
    assert settings.clean_uri == "autre-bucket/nyc_clean"


def test_bucket_par_defaut():
    """Sans S3_BUCKET, le bucket du groupe est utilisé."""
    env = {k: v for k, v in COMPLETE_ENV.items() if k != "S3_BUCKET"}
    assert load_s3_settings(env).bucket == DEFAULT_BUCKET


@pytest.mark.parametrize(
    "absente", ["S3_ENDPOINT", "S3_ACCESS_KEY", "S3_SECRET_KEY"]
)
def test_variable_obligatoire_absente(absente):
    """Une variable obligatoire absente ou vide lève une erreur explicite."""
    env = dict(COMPLETE_ENV, **{absente: ""})
    with pytest.raises(KeyError, match=absente):
        load_s3_settings(env)
