"""Configuration : accès RustFS et chemins des artefacts."""

import os
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    """Paramètres d'accès au Data Lake et emplacement des artefacts.

    Attributes
    ----------
    s3_endpoint : str
        Adresse ``hôte:port`` de l'API S3 de RustFS.
    s3_access_key : str
        Clé d'accès RustFS.
    s3_secret_key : str
        Clé secrète RustFS.
    bucket : str
        Bucket du Data Lake.
    clean_prefix : str
        Dossier des parquets nettoyés (branche 1 de l'exercice 2).
    model_path : Path
        Fichier où le modèle entraîné est sauvegardé.
    """

    s3_endpoint: str = field(
        default_factory=lambda: os.getenv("S3_ENDPOINT", "localhost:9000")
    )
    s3_access_key: str = field(
        default_factory=lambda: os.getenv("S3_ACCESS_KEY", "rustfsadmin")
    )
    s3_secret_key: str = field(
        default_factory=lambda: os.getenv("S3_SECRET_KEY", "rustfsadmin")
    )
    bucket: str = field(
        default_factory=lambda: os.getenv("S3_BUCKET", "datalake")
    )
    clean_prefix: str = field(
        default_factory=lambda: os.getenv("S3_CLEAN_PREFIX", "nyc_clean")
    )
    model_path: Path = field(
        default_factory=lambda: Path(
            os.getenv(
                "MODEL_PATH", PROJECT_DIR / "models" / "taxi_fare_model.joblib"
            )
        )
    )

    def clean_path(self, month):
        """Chemin S3 du parquet nettoyé d'un mois.

        Parameters
        ----------
        month : str
            Mois au format ``yyyy-MM``.

        Returns
        -------
        str
            Chemin ``bucket/prefixe/fichier`` pour ``pyarrow.fs``.
        """
        file_name = f"yellow_tripdata_{month}.parquet"
        return f"{self.bucket}/{self.clean_prefix}/{file_name}"
