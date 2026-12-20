"""Chargement des données depuis RustFS et création des features."""

from __future__ import annotations

import logging
import os

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import s3fs
from dotenv import load_dotenv

from machine_learning_exercice5.config import ROOT, ConfigController

config = ConfigController.get_config(ROOT / "config.yaml")
rustfs_config = config.get("rustfs", {})
ml_config = config.get("machine_learning", {})

EXCLUDED_COLUMNS = set(ml_config["default_drop_columns"]) | set(
    ml_config["target_component_columns"]
)

logger = logging.getLogger(__name__)


def create_rustfs_filesystem() -> s3fs.S3FileSystem:
    """
    Créer une connexion à RustFS.

    Returns
    -------
    s3fs.S3FileSystem
        Système de fichiers connecté à RustFS.

    Raises
    ------
    ValueError
        Si la clé d'accès ou la clé secrète est absente du fichier .env.
    """
    load_dotenv()
    access_key = os.getenv("S3_ACCESS_KEY")
    secret_key = os.getenv("S3_SECRET_KEY")
    if not access_key or not secret_key:
        raise ValueError("S3_ACCESS_KEY et S3_SECRET_KEY doivent être définies dans .env")

    return s3fs.S3FileSystem(
        key=access_key,
        secret=secret_key,
        client_kwargs={"endpoint_url": rustfs_config["endpoint"]},
        config_kwargs={
            "signature_version": "s3v4",
            "s3": {"addressing_style": "path"},
        },
    )


def load_data_from_rustfs() -> pd.DataFrame:
    """
    Charger les seules colonnes utiles des fichiers Parquet de RustFS.

    Returns
    -------
    pandas.DataFrame
        Données concaténées.

    Raises
    ------
    FileNotFoundError
        Si aucun fichier Parquet n'est trouvé.
    """
    filesystem = create_rustfs_filesystem()
    prefix = f"{rustfs_config['bucket_name']}/{rustfs_config['processed_dir']}".strip("/")
    paths = sorted(p for p in filesystem.find(prefix) if p.lower().endswith(".parquet"))
    if not paths:
        raise FileNotFoundError(f"Aucun fichier Parquet dans : {prefix}")
    logger.info("%d fichier(s) Parquet trouvé(s)", len(paths))

    tables = []
    for path in paths:
        names = pq.read_schema(path, filesystem=filesystem).names
        columns = [
            name
            for name in names
            if name not in EXCLUDED_COLUMNS and not name.startswith("__index_level_")
        ]
        table = pq.read_table(path, columns=columns, filesystem=filesystem, partitioning=None)
        tables.append(table.replace_schema_metadata(None))
        logger.info("Lu : %s (%d lignes)", path, table.num_rows)

    # concaténation Arrow sans copie, puis mémoire libérée pendant la conversion
    table = pa.concat_tables(tables, promote_options="permissive")
    del tables
    dataframe = table.to_pandas(split_blocks=True, self_destruct=True)
    del table

    logger.info("Chargé : %d lignes, %d colonnes", *dataframe.shape)
    return dataframe


def preprocess_data(dataframe: pd.DataFrame) -> pd.DataFrame:
    """
    Remplacer les colonnes temporelles par des features, sans copie.

    Parameters
    ----------
    dataframe : pandas.DataFrame
        Données brutes, modifiées sur place.

    Returns
    -------
    pandas.DataFrame
        Le même DataFrame, avec les features temporelles.

    Raises
    ------
    KeyError
        Si une colonne requise est absente.
    """
    required = {"tpep_pickup_datetime", "tpep_dropoff_datetime", "trip_distance"}
    missing = required.difference(dataframe.columns)
    if missing:
        raise KeyError(f"Colonnes manquantes : {sorted(missing)}")

    pickup = pd.to_datetime(dataframe.pop("tpep_pickup_datetime"))
    dropoff = pd.to_datetime(dataframe.pop("tpep_dropoff_datetime"))

    dataframe["year"] = pickup.dt.year.astype("int16")
    for part in ("month", "day", "weekday", "hour", "minute"):
        dataframe[part] = getattr(pickup.dt, part).astype("int8")

    # durée en minutes, vitesse en miles par minute
    dataframe["duration"] = (dropoff - pickup).dt.total_seconds() / 60
    dataframe["mean_speed"] = (
        dataframe["trip_distance"] / dataframe["duration"]
    ).replace([np.inf, -np.inf], np.nan)

    logger.info("Features temporelles créées")
    return dataframe


def compute_feature_defaults(x_train: pd.DataFrame) -> pd.Series:
    """
    Définir la valeur de remplacement (moyenne ou mode) de chaque feature.

    Parameters
    ----------
    x_train : pandas.DataFrame
        Features d'entraînement.

    Returns
    -------
    pandas.Series
        Valeur par défaut de chaque feature.
    """
    defaults = {}
    for column in x_train.columns:
        if column in ml_config["mean_features"]:
            method, value = "moyenne", x_train[column].mean()
        else:
            method, value = "mode", x_train[column].mode().get(0, 0.0)
        defaults[column] = value
        logger.info("Valeur par défaut %s : %.6g (%s)", column, value, method)
    return pd.Series(defaults, dtype=np.float64)
