"""Configuration de l'exo 5, lue depuis les variables d'environnement.

Les valeurs viennent du fichier ``.env`` à la racine du dépôt (voir
``.env.example``), jamais du code.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_BUCKET = "datalake"
CLEAN_PREFIX = "nyc_clean"
REQUIRED_S3_VARIABLES = ("S3_ENDPOINT", "S3_ACCESS_KEY", "S3_SECRET_KEY")


@dataclass(frozen=True)
class S3Settings:
    """Paramètres d'accès au Data Lake RustFS (compatible S3).

    Attributes
    ----------
    endpoint : str
        URL de l'API S3, par exemple ``http://localhost:9000``.
    access_key : str
        Identifiant d'accès.
    secret_key : str
        Clé secrète.
    bucket : str
        Nom du bucket qui contient les préfixes du Data Lake.
    """

    endpoint: str
    access_key: str
    secret_key: str
    bucket: str = DEFAULT_BUCKET

    @property
    def clean_uri(self):
        """Chemin du parquet propre écrit par la branche 1.

        Returns
        -------
        str
            Chemin ``bucket/nyc_clean`` au format attendu par pyarrow.
        """
        return f"{self.bucket}/{CLEAN_PREFIX}"


def load_env_file(path=None):
    """Charge le fichier ``.env`` sans écraser les variables déjà définies.

    Parameters
    ----------
    path : pathlib.Path, optional
        Fichier à charger. Par défaut, ``.env`` à la racine du dépôt.

    Returns
    -------
    bool
        ``True`` si un fichier a été trouvé et chargé.
    """
    return load_dotenv(path or REPO_ROOT / ".env", override=False)


def load_s3_settings(env: Mapping[str, str] | None = None) -> S3Settings:
    """Construit les paramètres S3 à partir des variables d'environnement.

    Parameters
    ----------
    env : Mapping[str, str], optional
        Variables à utiliser. Par défaut, ``os.environ``.

    Returns
    -------
    S3Settings
        Paramètres d'accès au Data Lake.

    Raises
    ------
    KeyError
        Si une variable obligatoire est absente ou vide.
    """
    env = os.environ if env is None else env
    missing = [name for name in REQUIRED_S3_VARIABLES if not env.get(name)]
    if missing:
        raise KeyError(
            "Variables manquantes : " + ", ".join(missing)
            + " (copier .env.example en .env à la racine du dépôt)"
        )
    return S3Settings(
        endpoint=env["S3_ENDPOINT"],
        access_key=env["S3_ACCESS_KEY"],
        secret_key=env["S3_SECRET_KEY"],
        bucket=env.get("S3_BUCKET") or DEFAULT_BUCKET,
    )
