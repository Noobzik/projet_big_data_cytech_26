"""Lecture des Parquets Spark dans RustFS et comptage des lignes."""

import argparse

from config import dataset_path, endpoint_parts, load_settings

# Colonnes nécessaires à la baseline puis à l'entraînement.
FEATURE_COLUMNS = (
    "tpep_pickup_datetime", "trip_distance", "passenger_count",
    "PULocationID", "DOLocationID",
)
TARGET = "total_amount"
TRAIN_COLUMNS = (*FEATURE_COLUMNS, TARGET)


def open_dataset(settings, month=None):
    """Ouvre un dataset Parquet distant, sans charger toutes les lignes.

    Parameters
    ----------
    settings : config.Settings
        Connexion RustFS et paramètres de nommage.
    month : str or None
        Mois AAAA-MM.

    Returns
    -------
    pyarrow.dataset.Dataset
        Dataset comprenant les parties Parquet du mois.
    """
    from pyarrow import dataset as ds
    from pyarrow import fs

    scheme, host = endpoint_parts(settings.endpoint)
    filesystem = fs.S3FileSystem(
        access_key=settings.access_key,
        secret_key=settings.secret_key,
        region=settings.region,
        scheme=scheme,
        endpoint_override=host,
        force_virtual_addressing=False,
        connect_timeout=10,
    )
    return ds.dataset(
        dataset_path(settings, month), filesystem=filesystem,
        format="parquet", ignore_prefixes=[".", "_"],
        exclude_invalid_files=False,
    )


def check_columns(dataset, columns=TRAIN_COLUMNS):
    """Vérifie la présence des colonnes attendues.

    Parameters
    ----------
    dataset : pyarrow.dataset.Dataset
        Dataset à contrôler.
    columns : iterable of str
        Colonnes requises.

    Raises
    ------
    ValueError
        Si une colonne requise est absente.
    """
    missing = set(columns) - set(dataset.schema.names)
    if missing:
        raise ValueError("Colonnes manquantes : " + ", ".join(sorted(missing)))


def read_training_frame(dataset):
    """Charge uniquement les features et la cible en mémoire.

    Parameters
    ----------
    dataset : pyarrow.dataset.Dataset
        Dataset propre, ouvert avec open_dataset.

    Returns
    -------
    pandas.DataFrame
        Données projetées sur les six colonnes nécessaires.
    """
    check_columns(dataset)
    return dataset.to_table(columns=list(TRAIN_COLUMNS)).to_pandas()


def main():
    """Vérifie l'accès au Data Lake et le nombre de lignes."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--month", help="Mois AAAA-MM (défaut : .env)")
    parser.add_argument("--endpoint", help="Surcharge de l'URL S3")
    parser.add_argument("--expect-count", type=int)
    args = parser.parse_args()
    settings = load_settings(endpoint=args.endpoint)
    dataset = open_dataset(settings, args.month)
    check_columns(dataset)
    count = dataset.count_rows()
    print(f"Dataset : {dataset_path(settings, args.month)}")
    print(f"Endpoint : {settings.endpoint}")
    print(f"Fichiers Parquet : {len(dataset.files)}")
    print(f"Lignes propres : {count}")
    print(dataset.schema)
    if count <= 0:
        raise SystemExit("Le dataset est vide.")
    if args.expect_count is not None and count != args.expect_count:
        raise SystemExit(f"Comptage inattendu : {args.expect_count} attendu")
    print("OK : dataset RustFS accessible et colonnes ML présentes.")


if __name__ == "__main__":
    main()
