"""Chargement des courses validées (``nyc_clean``) en DataFrame pandas.

Deux sources possibles, avec la même arborescence
``year=AAAA/month=M/*.parquet`` produite par la branche 1 de l'exo 2 :

- le bucket RustFS (mode par défaut), via l'API S3 ;
- un dossier local, par exemple une copie dans ``data/processed/nyc_clean``.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.dataset as ds
from pyarrow import fs

from taxi_fare.config import S3Settings, load_env_file, load_s3_settings

CONTRACT_COLUMNS: tuple[str, ...] = (
    "vendor_id",
    "pickup_datetime",
    "dropoff_datetime",
    "passenger_count",
    "trip_distance",
    "ratecode_id",
    "store_and_fwd_flag",
    "pu_location_id",
    "do_location_id",
    "payment_type",
    "fare_amount",
    "extra",
    "mta_tax",
    "tip_amount",
    "tolls_amount",
    "improvement_surcharge",
    "total_amount",
    "congestion_surcharge",
    "airport_fee",
    "cbd_congestion_fee",
)
"""Colonnes du schéma de sortie du contrat de données, dans l'ordre."""

_MONTH_PATTERN = re.compile(r"^(\d{4})-(\d{2})$")

# Entiers pyarrow -> entiers pandas nullables : sans cela, une colonne
# entière contenant des null (passenger_count des Flex Fare) devient float64.
_NULLABLE_INTEGERS = {
    pa.int8(): pd.Int8Dtype(),
    pa.int16(): pd.Int16Dtype(),
    pa.int32(): pd.Int32Dtype(),
    pa.int64(): pd.Int64Dtype(),
}


def parse_month(month: str) -> tuple[int, int]:
    """Découpe un mois au format ``AAAA-MM``.

    Parameters
    ----------
    month : str
        Mois, par exemple ``"2025-01"``.

    Returns
    -------
    tuple of int
        L'année et le numéro du mois (1 à 12).

    Raises
    ------
    ValueError
        Si le format ou le numéro du mois est invalide.
    """
    match = _MONTH_PATTERN.match(month)
    if match is None or not 1 <= int(match.group(2)) <= 12:
        raise ValueError(
            f"Mois invalide : {month!r} (format attendu AAAA-MM)"
        )
    return int(match.group(1)), int(match.group(2))


def month_filter(months: Iterable[str]) -> ds.Expression | None:
    """Construit le filtre de partitions correspondant à des mois.

    Parameters
    ----------
    months : iterable of str
        Mois au format ``AAAA-MM``.

    Returns
    -------
    pyarrow.dataset.Expression or None
        Filtre sur les colonnes de partition ``year`` et ``month``, ou
        ``None`` si aucun mois n'est donné (tous les mois sont lus).
    """
    expression = None
    for year, month in (parse_month(m) for m in months):
        term = (ds.field("year") == year) & (ds.field("month") == month)
        expression = term if expression is None else expression | term
    return expression


def make_s3_filesystem(settings: S3Settings) -> fs.S3FileSystem:
    """Crée le client S3 pyarrow pointant vers RustFS.

    Parameters
    ----------
    settings : S3Settings
        Point d'accès et identifiants.

    Returns
    -------
    pyarrow.fs.S3FileSystem
        Système de fichiers S3 (adressage par chemin, sans TLS si
        l'endpoint est en ``http``).
    """
    scheme = "https" if settings.endpoint.startswith("https") else "http"
    endpoint = re.sub(r"^https?://", "", settings.endpoint)
    return fs.S3FileSystem(
        endpoint_override=endpoint,
        access_key=settings.access_key,
        secret_key=settings.secret_key,
        scheme=scheme,
        region="us-east-1",
    )


def open_clean_dataset(
    source: str | Path | None = None,
    settings: S3Settings | None = None,
) -> ds.Dataset:
    """Ouvre le jeu ``nyc_clean`` sans le lire.

    Parameters
    ----------
    source : str or pathlib.Path, optional
        Dossier local au format partitionné. Par défaut, le bucket RustFS
        décrit par ``settings`` (ou par le fichier ``.env``).
    settings : S3Settings, optional
        Configuration S3. Lue dans l'environnement si absente.

    Returns
    -------
    pyarrow.dataset.Dataset
        Jeu de données parquet avec les partitions ``year`` et ``month``.

    Raises
    ------
    FileNotFoundError
        Si le dossier local n'existe pas.
    """
    if source is not None:
        path = Path(source)
        if not path.is_dir():
            raise FileNotFoundError(f"Dossier introuvable : {path}")
        return ds.dataset(path, format="parquet", partitioning="hive")
    if settings is None:
        load_env_file()
        settings = load_s3_settings()
    return ds.dataset(
        settings.clean_uri,
        filesystem=make_s3_filesystem(settings),
        format="parquet",
        partitioning="hive",
    )


def to_pandas(table: pa.Table) -> pd.DataFrame:
    """Convertit une table pyarrow en gardant les entiers nullables.

    Parameters
    ----------
    table : pyarrow.Table
        Table à convertir.

    Returns
    -------
    pandas.DataFrame
        DataFrame où les entiers sont en ``Int32``/``Int64`` (null
        conservés) et les dates en ``datetime64``.
    """
    return table.to_pandas(types_mapper=_NULLABLE_INTEGERS.get)


def load_clean_trips(
    months: Iterable[str] | None = None,
    columns: Sequence[str] | None = CONTRACT_COLUMNS,
    sample_fraction: float | None = None,
    seed: int = 42,
    source: str | Path | None = None,
    settings: S3Settings | None = None,
) -> pd.DataFrame:
    """Charge des courses validées de ``nyc_clean``.

    Parameters
    ----------
    months : iterable of str, optional
        Mois à lire (``AAAA-MM``). Par défaut, tous les mois présents.
    columns : sequence of str, optional
        Colonnes à lire. Par défaut, celles du contrat de données ;
        ``None`` lit tout, y compris les colonnes techniques et les
        partitions.
    sample_fraction : float, optional
        Part des lignes à garder, tirée au hasard lot par lot pour ne
        jamais charger tout le mois en mémoire. ``None`` garde tout.
    seed : int, default 42
        Graine du tirage, pour un échantillon reproductible.
    source : str or pathlib.Path, optional
        Dossier local ; par défaut le bucket RustFS.
    settings : S3Settings, optional
        Configuration S3, lue dans l'environnement si absente.

    Returns
    -------
    pandas.DataFrame
        Les courses, triées par date de prise en charge.

    Raises
    ------
    ValueError
        Si ``sample_fraction`` n'est pas dans ]0, 1].
    """
    if sample_fraction is not None and not 0 < sample_fraction <= 1:
        raise ValueError("sample_fraction doit être dans ]0, 1]")
    dataset = open_clean_dataset(source, settings)
    scanner = dataset.scanner(
        columns=list(columns) if columns is not None else None,
        filter=month_filter(months or []),
    )
    if sample_fraction is None or sample_fraction == 1:
        table = scanner.to_table()
    else:
        rng = np.random.default_rng(seed)
        batches = [
            batch.filter(pa.array(rng.random(batch.num_rows)
                                  < sample_fraction))
            for batch in scanner.to_batches()
        ]
        table = pa.Table.from_batches(batches, schema=scanner.projected_schema)
    frame = to_pandas(table)
    if "pickup_datetime" in frame.columns:
        frame = frame.sort_values("pickup_datetime", kind="stable")
    return frame.reset_index(drop=True)
