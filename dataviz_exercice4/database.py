"""
Module dont le but est de centraliser le chargement et la préparation des données de courses NYC Taxi.
Il interroge en priorité le Data Warehouse PostgreSQL (table de faits fact_trip et tables de dimensions
dim_location et dim_payment_type issues de l'exercice 3) afin de fournir un DataFrame propre et uniforme
au dashboard Streamlit et au notebook Marimo, avec un basculement automatique sur les fichiers Parquets
locaux si la base de données n'est pas disponible.
"""

import os
from pathlib import Path
import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv()

DEFAULT_QUERY = """
SELECT
    f.fare_amount,
    f.total_amount,
    f.tip_amount,
    f.tolls_amount,
    f.trip_distance,
    f.passenger_count,
    f.tpep_pickup_datetime,
    f.tpep_dropoff_datetime,
    f.payment_type,
    f.pulocationid AS "PULocationID",
    f.dolocationid AS "DOLocationID"
FROM fact_trip f;
"""


def get_db_url() -> str:
    """
    Récupère les identifiants de connexion dans le fichier .env afin de construire l'URL SQLAlchemy vers PostgreSQL.
    Prend en charge POSTGRES_USERNAME (défini dans .env.example et Dotenv.scala) ainsi que POSTGRES_USER par compatibilité.

    :return: Chaîne de connexion PostgreSQL complète au format postgresql+psycopg2
    """
    user = os.getenv("POSTGRES_USERNAME") or os.getenv("POSTGRES_USER", "postgres")
    password = os.getenv("POSTGRES_PASSWORD", "postgres")
    host = os.getenv("POSTGRES_HOST", "localhost")
    port = os.getenv("POSTGRES_PORT", "5432")
    db = os.getenv("POSTGRES_DB", "nyc_taxi")
    return f"postgresql+psycopg2://{user}:{password}@{host}:{port}/{db}"


def prepare_dataframe(
    df: pd.DataFrame,
    zone_names: dict[int, str] | None = None,
    payment_labels: dict[int, str] | None = None,
) -> pd.DataFrame:
    """
    Prépare et enrichit le DataFrame des courses pour l'analyse et la visualisation :
    - Convertit les dates de prise en charge et de dépose en datetime et les montants PostgreSQL (Decimal) en flottants.
    - Calcule la durée des trajets en minutes ainsi que l'heure et le jour de prise en charge.
    - Associe les identifiants numériques de zones TLC et de modes de paiement aux libellés issus des tables de dimensions.

    :param df: DataFrame issu de la table fact_trip ou d'un fichier Parquet local
    :param zone_names: Dictionnaire associant chaque identifiant de zone TLC à son nom officiel (issu de dim_location)
    :param payment_labels: Dictionnaire associant chaque code de paiement à son libellé (issu de dim_payment_type)
    :return: DataFrame typé et enrichi prêt pour la visualisation
    """
    df = df.copy()
    df["tpep_pickup_datetime"] = pd.to_datetime(df["tpep_pickup_datetime"])
    df["tpep_dropoff_datetime"] = pd.to_datetime(df["tpep_dropoff_datetime"])

    for col in [
        "fare_amount",
        "total_amount",
        "tip_amount",
        "tolls_amount",
        "trip_distance",
        "passenger_count",
    ]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    df["duration_min"] = (
        df["tpep_dropoff_datetime"] - df["tpep_pickup_datetime"]
    ).dt.total_seconds() / 60.0
    df["pickup_hour"] = df["tpep_pickup_datetime"].dt.hour
    df["pickup_day"] = df["tpep_pickup_datetime"].dt.day_name()

    if "payment_type" in df.columns:
        df["payment_label"] = df["payment_type"].map(payment_labels or {})

    if "PULocationID" in df.columns:
        df["pickup_zone"] = df["PULocationID"].map(zone_names or {})

    if "DOLocationID" in df.columns:
        df["dropoff_zone"] = df["DOLocationID"].map(zone_names or {})

    return df


def load_trips_data(query: str = DEFAULT_QUERY) -> tuple[pd.DataFrame, str]:
    """
    Charge les données de courses depuis le Data Warehouse PostgreSQL en récupérant également les référentiels
    des dimensions dim_location et dim_payment_type. Si PostgreSQL est éteint ou que la table fact_trip est vide,
    bascule automatiquement sur les fichiers Parquets locaux du dossier data/.

    :param query: Requête SQL exécutée sur la table de faits PostgreSQL (par défaut DEFAULT_QUERY)
    :return: Tuple contenant le DataFrame préparé et le libellé de la source de données utilisée
    """
    try:
        engine = create_engine(get_db_url(), connect_args={"connect_timeout": 3})
        with engine.connect() as conn:
            df = pd.read_sql(text(query), conn)

            loc_df = pd.read_sql(text("SELECT * FROM dim_location"), conn)
            loc_name_col = loc_df.select_dtypes(include=["object", "string"]).columns[0]
            zone_names = dict(zip(loc_df.iloc[:, 0], loc_df[loc_name_col]))

            pay_df = pd.read_sql(text("SELECT * FROM dim_payment_type"), conn)
            pay_name_col = pay_df.select_dtypes(include=["object", "string"]).columns[0]
            payment_labels = dict(zip(pay_df.iloc[:, 0], pay_df[pay_name_col]))

        if not df.empty:
            return (
                prepare_dataframe(df, zone_names=zone_names, payment_labels=payment_labels),
                "PostgreSQL (Data Warehouse)",
            )
    except Exception:
        pass

    # Fallback local si Docker/PostgreSQL n'est pas démarré
    root_dir = Path(__file__).resolve().parents[1]
    parquet_files = list((root_dir / "data").rglob("*.parquet"))
    if parquet_files:
        df = pd.read_parquet(parquet_files[0]).head(100000)
        return prepare_dataframe(df), f"Fichier local ({parquet_files[0].name})"

    raise FileNotFoundError(
        "Aucune source disponible : démarrez PostgreSQL ou placez un fichier .parquet dans data/raw/."
    )