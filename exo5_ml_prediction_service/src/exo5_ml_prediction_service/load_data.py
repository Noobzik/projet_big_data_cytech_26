import pandas as pd
import os




def load_parquet_file_rustfs(bucket_name: str, file_name: str):
    """
    Parameters
    ----------
    bucket_name: str : Nom du bucket S3
    file_name: str : Nom du fichier Parquet

    Returns : 
    -------
    df : pd.DataFrame : DataFrame contenant les données du fichier Parquet
    """
    endpoint_url = os.getenv("RUSTFS_ENDPOINT_URL", "http://localhost:9000")
    access_key = os.getenv("RUSTFS_ACCESS_KEY", "rustfsadmin")
    secret_key = os.getenv("RUSTFS_SECRET_KEY", "rustfsadmin")

    storage_options = {
        "key": access_key,
        "secret": secret_key,
        "client_kwargs": {
            "endpoint_url": endpoint_url,
            "region_name": "us-east-1",  # Valeur factice requise par boto3/botocore
        },
    }

    s3_uri = f"s3://{bucket_name}/{file_name}"
    df = pd.read_parquet(s3_uri, storage_options=storage_options)
    return df


if __name__ == "__main__":
    BUCKET = "nyc-raw"
    FILE_KEY_1 = "yellow_tripdata_2026-10.parquet"
    FILE_KEY_2 = "yellow_tripdata_2026-09.parquet"
    FILE_KEY_3 = "yellow_tripdata_2026-08.parquet"

    df_trips_1 = load_parquet_file_rustfs(BUCKET, FILE_KEY_1)
    df_trips_2 = load_parquet_file_rustfs(BUCKET, FILE_KEY_2)
    df_trips_3 = load_parquet_file_rustfs(BUCKET, FILE_KEY_3)
    df_trips = pd.concat([df_trips_3, df_trips_2, df_trips_1], ignore_index=True)
    print(f"Données chargées : {df_trips.shape[0]} lignes, \
        {df_trips.shape[1]} colonnes")
    print(df_trips.head(3))
