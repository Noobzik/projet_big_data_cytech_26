# Serveur MLflow partagé (wow MLOps), même version que le client de l'exo 5 (uv.lock).
# L'image officielle n'embarque ni le driver PostgreSQL (métadonnées) ni boto3 (artefacts dans RustFS).
FROM ghcr.io/mlflow/mlflow:v3.18.1

RUN pip install --no-cache-dir "psycopg[binary]==3.3.9" "boto3==1.44.23"
