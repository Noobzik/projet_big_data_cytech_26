"""Lecture des données propres dans RustFS et construction des variables."""

from urllib.parse import urlparse

import pandas as pd
import pyarrow.dataset as ds
from pyarrow import fs

from taxi_ml import config


def rustfs_filesystem():
    """Crée un accès S3 au Data Lake RustFS.

    Returns
    -------
    pyarrow.fs.S3FileSystem
        Système de fichiers configuré avec l'URL et les identifiants de
        ``config`` (modifiables par variables d'environnement).
    """
    url = urlparse(config.RUSTFS_ENDPOINT)
    return fs.S3FileSystem(
        access_key=config.RUSTFS_ACCESS_KEY,
        secret_key=config.RUSTFS_SECRET_KEY,
        endpoint_override=url.netloc,
        scheme=url.scheme or "http",
        region="us-east-1",
    )


def clean_paths(months):
    """Donne le chemin du parquet propre de chaque mois.

    Parameters
    ----------
    months : iterable of str
        Mois au format ``AAAA-MM``.

    Returns
    -------
    list of str
        Chemins ``datalake/nyc_clean/yellow_tripdata_AAAA-MM.parquet``.
    """
    return [
        "{}/yellow_tripdata_{}.parquet".format(config.CLEAN_PREFIX, m)
        for m in months
    ]


def parquet_files(filesystem, folders):
    """Liste les fichiers de données des dossiers écrits par Spark.

    Spark écrit chaque mois sous la forme d'un dossier contenant des
    fichiers ``part-*.parquet`` et un marqueur ``_SUCCESS``.

    Parameters
    ----------
    filesystem : pyarrow.fs.FileSystem
        Système de fichiers où se trouvent les dossiers.
    folders : iterable of str
        Dossiers parquet à parcourir.

    Returns
    -------
    list of str
        Chemins des fichiers ``.parquet``, triés.

    Raises
    ------
    FileNotFoundError
        Si un dossier ne contient aucun fichier parquet (mois absent).
    """
    files = []
    for folder in folders:
        infos = filesystem.get_file_info(fs.FileSelector(folder,
                                                         allow_not_found=True))
        found = sorted(
            i.path for i in infos
            if i.type == fs.FileType.File and i.path.endswith(".parquet")
            and not i.base_name.startswith(("_", "."))
        )
        if not found:
            raise FileNotFoundError(
                "aucun fichier parquet dans {} : lancer l'ex. 2 pour ce "
                "mois".format(folder)
            )
        files.extend(found)
    return files


def load_clean_data(months=config.DEFAULT_MONTHS,
                    target=config.DEFAULT_TARGET,
                    sample=None,
                    random_state=config.RANDOM_STATE):
    """Lit les courses nettoyées par la branche 1 de l'exercice 2.

    Parameters
    ----------
    months : iterable of str, optional
        Mois à charger, au format ``AAAA-MM``.
    target : str, optional
        Colonne cible à lire en plus des variables d'entrée.
    sample : int or None, optional
        Nombre de courses tirées au hasard ; ``None`` ou 0 pour tout lire.
    random_state : int, optional
        Graine du tirage, pour des résultats reproductibles.

    Returns
    -------
    pandas.DataFrame
        Une ligne par course, avec les colonnes d'entrée et la cible.
    """
    s3 = rustfs_filesystem()
    dataset = ds.dataset(
        parquet_files(s3, clean_paths(months)), filesystem=s3,
        format="parquet",
    )
    columns = list(config.INPUT_COLUMNS) + [target]
    df = dataset.to_table(columns=columns).to_pandas()
    if sample and sample < len(df):
        df = df.sample(n=sample, random_state=random_state)
    return df.reset_index(drop=True)


def build_features(df):
    """Transforme les colonnes brutes en variables pour le modèle.

    Parameters
    ----------
    df : pandas.DataFrame
        Données contenant au moins les colonnes de ``config.INPUT_COLUMNS``.

    Returns
    -------
    pandas.DataFrame
        Variables numériques et catégorielles, dans l'ordre attendu par
        le pipeline de ``taxi_ml.model``.
    """
    pickup = pd.to_datetime(df["tpep_pickup_datetime"])
    features = pd.DataFrame(index=df.index)
    for col in config.HIGH_CARDINALITY_FEATURES:
        features[col] = df[col].astype("int64")
    features["VendorID"] = df["VendorID"].astype("int64")
    features["RatecodeID"] = df["RatecodeID"].astype("int64")
    features["payment_type"] = df["payment_type"].astype("int64")
    features["pickup_hour"] = pickup.dt.hour.astype("int64")
    features["pickup_dayofweek"] = pickup.dt.day_of_week.astype("int64")
    features["trip_distance"] = df["trip_distance"].astype("float64")
    # Vide = nombre de passagers inconnu, géré nativement par le modèle
    features["passenger_count"] = pd.to_numeric(
        df["passenger_count"], errors="coerce"
    ).astype("float64")
    features["is_weekend"] = (pickup.dt.day_of_week >= 5).astype("int64")
    order = (config.HIGH_CARDINALITY_FEATURES
             + config.LOW_CARDINALITY_FEATURES
             + config.NUMERIC_FEATURES)
    return features[list(order)]
