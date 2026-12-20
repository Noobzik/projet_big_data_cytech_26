"""Lecture de la zone propre du Data Lake, produite par la branche 1 de l'Ex 2.

On lit un mois à la fois et seulement les colonnes utiles. L'échantillon est
tiré avant le passage en pandas, pour ne pas saturer la mémoire.
"""
from urllib.parse import urlparse

import numpy as np
import pyarrow.dataset as ds
from pyarrow import fs

from taxi_fare.validation import INPUT_COLUMNS, TARGET


def s3_filesystem(config):
    """Connexion à RustFS par l'API S3 de pyarrow.

    Parameters
    ----------
    config : taxi_fare.config.Config
        Endpoint et identifiants S3.

    Returns
    -------
    pyarrow.fs.S3FileSystem
        Accès au Data Lake.
    """
    endpoint = urlparse(config.s3_endpoint)
    return fs.S3FileSystem(
        access_key=config.s3_access_key,
        secret_key=config.s3_secret_key,
        endpoint_override=endpoint.netloc,
        scheme=endpoint.scheme or "http",
        region="us-east-1",
        connect_timeout=5,
    )


def clean_dataset(config, filesystem=None):
    """Ouvre la zone propre comme un jeu de données Parquet.

    Parameters
    ----------
    config : taxi_fare.config.Config
        Emplacement de la zone propre.
    filesystem : pyarrow.fs.FileSystem, optional
        RustFS par défaut, les tests passent un dossier local.

    Returns
    -------
    pyarrow.dataset.Dataset
        Partitionné par ``year`` et ``month``.
    """
    return ds.dataset(config.clean_dataset_path,
                      filesystem=filesystem or s3_filesystem(config),
                      format="parquet", partitioning="hive")


def available_months(dataset):
    """Liste les mois présents, du plus ancien au plus récent.

    Parameters
    ----------
    dataset : pyarrow.dataset.Dataset
        La zone propre.

    Returns
    -------
    list of tuple of int
        Les mois ``(année, mois)``.
    """
    months = set()
    for fragment in dataset.get_fragments():
        keys = ds.get_partition_keys(fragment.partition_expression)
        if "year" in keys and "month" in keys:
            months.add((int(keys["year"]), int(keys["month"])))
    return sorted(months)


def parse_month(text):
    """Lit un mois écrit AAAA-MM.

    Parameters
    ----------
    text : str
        Le mois, par exemple ``2026-10``.

    Returns
    -------
    tuple of int
        ``(année, mois)``.

    Raises
    ------
    ValueError
        Si le texte n'est pas un mois AAAA-MM.
    """
    year, month = text.split("-")
    if not (len(year) == 4 and 1 <= int(month) <= 12):
        raise ValueError(f"mois invalide : « {text} » (attendu AAAA-MM)")
    return int(year), int(month)


def format_month(month):
    """Écrit ``(année, mois)`` sous la forme AAAA-MM.

    Parameters
    ----------
    month : tuple of int
        ``(année, mois)``.

    Returns
    -------
    str
        Le mois, par exemple ``2026-10``.
    """
    return f"{month[0]}-{month[1]:02d}"


def load_month(dataset, month, sample_size=None, seed=0):
    """Charge un mois de courses, en entier ou en échantillon.

    Seul le dossier du mois est lu, avec les colonnes utiles et la cible.

    Parameters
    ----------
    dataset : pyarrow.dataset.Dataset
        La zone propre.
    month : tuple of int
        Le mois ``(année, mois)``.
    sample_size : int, optional
        Nombre de courses tirées au hasard, tout le mois par défaut.
    seed : int, default 0
        Graine du tirage, pour retrouver le même échantillon.

    Returns
    -------
    pandas.DataFrame
        Les colonnes ``INPUT_COLUMNS`` et la cible.
    """
    year, number = month
    in_month = (ds.field("year") == year) & (ds.field("month") == number)
    table = dataset.to_table(columns=INPUT_COLUMNS + [TARGET],
                             filter=in_month)
    if sample_size is not None and table.num_rows > sample_size:
        rng = np.random.default_rng(seed)
        rows = rng.choice(table.num_rows, size=sample_size, replace=False)
        table = table.take(np.sort(rows))
    return table.to_pandas()
