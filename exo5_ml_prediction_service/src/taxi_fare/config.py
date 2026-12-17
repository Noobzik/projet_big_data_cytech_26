"""Shared settings of the exercise 5 pipeline: paths, data lake access, columns and codes."""

from pathlib import Path

# ---------------------------------------------------------------- paths
PROJECT_DIR = Path(__file__).resolve().parents[2]
REPO_DIR = PROJECT_DIR.parent
CACHE_DIR = REPO_DIR / "data" / "processed" / "exo5"
MODELS_DIR = PROJECT_DIR / "models"
RESULTS_DIR = PROJECT_DIR / "results"

# ---------------------------------------------------------------- data lake (RustFS, S3 API)
S3_ENDPOINT = "localhost:9000"
S3_SCHEME = "http"
S3_ACCESS_KEY = "rustfsadmin"
S3_SECRET_KEY = "rustfsadmin"
CLEAN_BUCKET = "nyc-clean"
CLEAN_PREFIX = "yellow"

# ---------------------------------------------------------------- columns
# Columns read from nyc-clean (written by exercise 2, branch 1).
SOURCE_COLUMNS = [
    "vendor_id",
    "pickup_datetime",
    "dropoff_datetime",
    "trip_distance",
    "rate_code_id",
    "pickup_location_id",
    "dropoff_location_id",
    "payment_type_id",
    "tip_amount",
    "total_amount",
]

# What the customer gives when getting in the cab: the only inputs of a prediction.
REQUEST_COLUMNS = [
    "pickup_location_id",
    "dropoff_location_id",
    "pickup_datetime",
    "rate_code_id",
    "vendor_id",
]

# Target: price before tip (tips are discretionary and not recorded for cash payments).
TARGET = "price"

# Trip duration in minutes: never a feature, only used to learn typical route durations.
DURATION = "duration_min"

# ---------------------------------------------------------------- TLC codes (same as exo 2)
VENDOR_IDS = {1, 2, 6, 7}
RATE_CODE_IDS = {1, 2, 3, 4, 5, 6, 99}
PAYMENT_TYPE_IDS = set(range(0, 7))
MIN_LOCATION_ID = 1
MAX_LOCATION_ID = 265
# Dropoff zones that do not say where the ride goes: 264 unknown, 265 anywhere outside NYC.
UNKNOWN_ZONES = {264, 265}

# ---------------------------------------------------------------- defaults
DEFAULT_PAYMENT_TYPES = (1, 2)
DEFAULT_MAX_PRICE = 500.0
DEFAULT_MIN_PAIR_COUNT = 20
DEFAULT_SEED = 42
DEFAULT_MONTHS = tuple(f"2024-{month:02d}" for month in range(1, 13))
DEFAULT_SAMPLE_FRAC = 0.2

# Share of each month given to each split (random split, see data.split_month).
SPLIT_SHARES = {"train": 0.70, "validation": 0.15, "test": 0.15}
