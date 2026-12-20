"""Configuration ML fondée sur le fichier .env commun du projet."""

import os
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Settings:
    """Paramètres du Data Lake, sans exposition des secrets dans repr."""

    endpoint: str
    access_key: str = field(repr=False)
    secret_key: str = field(repr=False)
    region: str
    bucket: str
    prefix: str
    default_month: str


def load_settings(config_file=ROOT / ".env", endpoint=None):
    """Charge les paramètres, avec priorité à l'environnement.

    Parameters
    ----------
    config_file : pathlib.Path
        Fichier commun du projet.
    endpoint : str or None
        URL S3 explicite, si une surcharge est nécessaire.

    Returns
    -------
    Settings
        Paramètres de connexion et de nommage.
    """
    values = dotenv_values(config_file)

    def get(name):
        value = os.environ.get(name, values.get(name))
        if not value:
            raise ValueError(f"Paramètre manquant : {name}")
        return value

    address = endpoint or os.environ.get("S3_ENDPOINT")
    if not address:
        address = values.get("S3_ENDPOINT")
    if not address:
        address = (
            f"http://{get('HOST_ADDRESS')}:{get('RUSTFS_HOST_PORT')}"
        )
    scheme, host = endpoint_parts(address)
    return Settings(
        endpoint=f"{scheme}://{host}",
        access_key=get("S3_ACCESS_KEY"),
        secret_key=get("S3_SECRET_KEY"),
        region=get("S3_REGION"),
        bucket=get("CLEAN_BUCKET"),
        prefix=get("NYC_FILE_PREFIX"),
        default_month=get("NYC_DEFAULT_MONTH"),
    )


def endpoint_parts(endpoint):
    """Sépare l'URL S3 en protocole et adresse réseau.

    Parameters
    ----------
    endpoint : str
        URL HTTP(S) sans chemin, identifiant ni query string.

    Returns
    -------
    tuple of str
        Protocole et hôte avec port éventuel.
    """
    url = urlsplit(endpoint)
    if (url.scheme not in {"http", "https"} or not url.hostname
            or url.path not in {"", "/"} or url.query or url.fragment
            or url.username is not None or url.password is not None):
        raise ValueError("Endpoint S3 attendu : http(s)://hote:port")
    _ = url.port  # Valide le port.
    return url.scheme, url.netloc


def validate_month(month):
    """Vérifie le format AAAA-MM et l'existence du mois.

    Parameters
    ----------
    month : str
        Mois demandé.

    Returns
    -------
    str
        Mois validé.
    """
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}", month):
        raise ValueError("Mois attendu au format AAAA-MM")
    date.fromisoformat(month + "-01")
    return month


def dataset_path(settings, month=None):
    """Construit le préfixe S3 du dataset propre écrit par Spark.

    Parameters
    ----------
    settings : Settings
        Configuration du projet.
    month : str or None
        Mois demandé, ou mois par défaut.

    Returns
    -------
    str
        Chemin bucket/préfixe, sans schéma URI.
    """
    month = validate_month(month or settings.default_month)
    bucket = settings.bucket.strip("/")
    if "/" in bucket or ":" in bucket or not bucket:
        raise ValueError("CLEAN_BUCKET doit être un nom de bucket")
    return f"{bucket}/{settings.prefix}{month}.parquet"
