"""Configuration de l'Ex 5, lue dans les variables d'environnement.

Les noms et les valeurs par défaut sont ceux de ``.env.example``, à la
racine du dépôt.
"""
import os
from dataclasses import dataclass
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parent.parent
"""Dossier exo5_ml_prediction_service/."""

DEFAULTS = {
    "S3_ENDPOINT": "http://localhost:9000",
    "S3_ACCESS_KEY": "rustfsadmin",
    "S3_SECRET_KEY": "rustfsadmin",
    "S3_BUCKET": "nyc-datalake",
    "S3_CLEAN_PREFIX": "nyc_clean",
    "MODEL_PATH": str(SERVICE_DIR / "models" / "taxi_fare_model.joblib"),
    "ZONE_LOOKUP_PATH": str(SERVICE_DIR.parent / "references"
                            / "taxi_zone_lookup.csv"),
}
"""Valeurs de la stack locale (``docker-compose.yml``, ``.env.example``)."""


@dataclass(frozen=True)
class Config:
    """Réglages du service (Data Lake, modèle, table des zones).

    Attributes
    ----------
    s3_endpoint : str
        URL de l'API S3 de RustFS, par exemple ``http://localhost:9000``.
    s3_access_key : str
        Identifiant S3.
    s3_secret_key : str
        Secret S3, jamais écrit dans les logs.
    bucket : str
        Bucket du Data Lake.
    clean_prefix : str
        Dossier des Parquet validés par la branche 1 de l'Ex 2.
    model_path : pathlib.Path
        Fichier joblib du modèle entraîné.
    zone_lookup_path : pathlib.Path
        Table des zones de la TLC (``taxi_zone_lookup.csv``).
    """

    s3_endpoint: str
    s3_access_key: str
    s3_secret_key: str
    bucket: str
    clean_prefix: str
    model_path: Path
    zone_lookup_path: Path

    @property
    def clean_dataset_path(self):
        """Chemin de la zone propre du Data Lake, sans le schéma s3://.

        Returns
        -------
        str
            ``<bucket>/<dossier>``, la forme attendue par pyarrow.
        """
        return f"{self.bucket}/{self.clean_prefix}"

    @classmethod
    def from_env(cls, env=None):
        """Lit la configuration dans l'environnement.

        Une variable absente ou vide prend sa valeur de ``DEFAULTS``.

        Parameters
        ----------
        env : mapping of str to str, optional
            Les variables à lire ; par défaut ``os.environ``.

        Returns
        -------
        Config
            La configuration lue.
        """
        env = os.environ if env is None else env

        def value(name):
            """Valeur d'une variable, ou sa valeur par défaut si vide.

            Parameters
            ----------
            name : str
                Nom de la variable d'environnement.

            Returns
            -------
            str
                La valeur, sans espaces autour.
            """
            return env.get(name, "").strip() or DEFAULTS[name]

        return cls(
            s3_endpoint=value("S3_ENDPOINT"),
            s3_access_key=value("S3_ACCESS_KEY"),
            s3_secret_key=value("S3_SECRET_KEY"),
            bucket=value("S3_BUCKET"),
            clean_prefix=value("S3_CLEAN_PREFIX").strip("/"),
            model_path=Path(value("MODEL_PATH")),
            zone_lookup_path=Path(value("ZONE_LOOKUP_PATH")),
        )

    def describe(self):
        """Décrit la configuration pour les logs, sans le secret.

        Returns
        -------
        str
            L'endpoint, le chemin des données et celui du modèle.
        """
        return (f"endpoint={self.s3_endpoint}, données=s3://"
                f"{self.clean_dataset_path}, modèle={self.model_path}")
