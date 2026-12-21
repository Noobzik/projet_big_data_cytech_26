"""Crée le bucket datalake dans RustFS s'il n'existe pas encore.

Usage :
    python3 scripts/create_bucket.py

Prérequis : docker compose up -d, et boto3 (pip install boto3).
On peut aussi créer le bucket à la main sur http://localhost:9001
(identifiants rustfsadmin / rustfsadmin123).
"""

import os
import sys

try:
    import boto3
    from botocore.exceptions import ClientError
except ImportError:
    sys.exit("boto3 manquant : pip install boto3")

ENDPOINT = os.getenv("RUSTFS_ENDPOINT", "http://localhost:9000")
ACCESS_KEY = os.getenv("RUSTFS_ACCESS_KEY", "rustfsadmin")
SECRET_KEY = os.getenv("RUSTFS_SECRET_KEY", "rustfsadmin123")
BUCKET = "datalake"


def main():
    s3 = boto3.client(
        "s3",
        endpoint_url=ENDPOINT,
        aws_access_key_id=ACCESS_KEY,
        aws_secret_access_key=SECRET_KEY,
        region_name="us-east-1",
    )
    try:
        s3.head_bucket(Bucket=BUCKET)
        print(f"Bucket {BUCKET} déjà présent")
        return 0
    except ClientError:
        s3.create_bucket(Bucket=BUCKET)
        print(f"Bucket {BUCKET} créé")
        return 0


if __name__ == "__main__":
    sys.exit(main())
