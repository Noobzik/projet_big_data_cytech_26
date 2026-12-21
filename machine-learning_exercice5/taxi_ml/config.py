"""Paramètres partagés par l'entraînement et l'inférence."""

import os

# Connexion au Data Lake RustFS (mêmes valeurs par défaut que l'ex. 2)
RUSTFS_ENDPOINT = os.getenv("RUSTFS_ENDPOINT", "http://localhost:9000")
RUSTFS_ACCESS_KEY = os.getenv("RUSTFS_ACCESS_KEY", "rustfsadmin")
RUSTFS_SECRET_KEY = os.getenv("RUSTFS_SECRET_KEY", "rustfsadmin123")

# Sortie de la branche 1 de l'ex. 2 : un dossier parquet par mois
CLEAN_PREFIX = "datalake/nyc_clean"
DEFAULT_MONTHS = ("2025-01", "2025-02", "2026-10")

# Cibles possibles : le prix payé (par défaut) ou le tarif hors suppléments
TARGETS = ("total_amount", "fare_amount")
DEFAULT_TARGET = "total_amount"

# Colonnes brutes nécessaires pour prédire une course.
# Toutes sont connues au moment de commander le taxi : on exclut les
# montants (pourboire, péages, suppléments) et la durée réelle, qui ne
# sont connus qu'à l'arrivée et feraient fuiter la cible.
INPUT_COLUMNS = (
    "tpep_pickup_datetime",
    "VendorID",
    "RatecodeID",
    "payment_type",
    "PULocationID",
    "DOLocationID",
    "passenger_count",
    "trip_distance",
)

# Variables construites à partir des colonnes brutes
HIGH_CARDINALITY_FEATURES = ("PULocationID", "DOLocationID")
LOW_CARDINALITY_FEATURES = (
    "VendorID",
    "RatecodeID",
    "payment_type",
    "pickup_hour",
    "pickup_dayofweek",
)
NUMERIC_FEATURES = ("trip_distance", "passenger_count", "is_weekend")

# Valeurs autorisées, reprises du dictionnaire TLC et des règles de l'ex. 2
VALID_VENDORS = (1, 2, 6, 7)
VALID_RATE_CODES = (1, 2, 3, 4, 5, 6, 99)
VALID_PAYMENT_TYPES = (0, 1, 2, 3, 4, 5, 6)
ZONE_MIN, ZONE_MAX = 1, 265
MAX_DISTANCE_MILES = 100.0
MAX_PASSENGERS = 9
MAX_TOTAL_AMOUNT = 1000.0

# Objectif fixé par le sujet
RMSE_THRESHOLD = 10.0
RANDOM_STATE = 42
