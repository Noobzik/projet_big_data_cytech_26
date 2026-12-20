"""Adresse du Data Warehouse PostgreSQL, lue dans l'environnement."""
import os

from sqlalchemy.engine import URL

DEFAULTS = {
    "POSTGRES_HOST": "localhost",
    "POSTGRES_PORT": "5432",
    "POSTGRES_DB": "nyc_dw",
    "POSTGRES_USER": "nyc",
    "POSTGRES_PASSWORD": "nyc",
}
"""Valeurs de la stack locale (``docker-compose.yml``, ``.env.example``)."""


def setting(name, env=None):
    """Lit une variable d'environnement, ou sa valeur par défaut.

    Parameters
    ----------
    name : str
        Nom de la variable, parmi les clés de ``DEFAULTS``.
    env : Mapping[str, str], optional
        Environnement à lire (``os.environ`` par défaut).

    Returns
    -------
    str
        La valeur définie et non vide, sinon la valeur par défaut.
    """
    env = os.environ if env is None else env
    return env.get(name, "").strip() or DEFAULTS[name]


def database_url(env=None):
    """Construit l'URL SQLAlchemy du Data Warehouse (pilote psycopg 3).

    Parameters
    ----------
    env : Mapping[str, str], optional
        Environnement à lire (``os.environ`` par défaut).

    Returns
    -------
    sqlalchemy.engine.URL
        L'URL, avec le mot de passe correctement échappé.
    """
    return URL.create(
        drivername="postgresql+psycopg",
        username=setting("POSTGRES_USER", env),
        password=setting("POSTGRES_PASSWORD", env),
        host=setting("POSTGRES_HOST", env),
        port=int(setting("POSTGRES_PORT", env)),
        database=setting("POSTGRES_DB", env),
    )
