"""Choix des mois à traiter (fonctions sans Airflow, faciles à tester)."""
import re

MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
TLC_URL = "https://d37ci6vzurychx.cloudfront.net/trip-data"


def validate_month(month):
    """Renvoie le mois s'il est au format AAAA-MM, sinon ValueError."""
    if not isinstance(month, str) or not MONTH_RE.match(month):
        raise ValueError(f"Mois invalide : {month!r} (attendu AAAA-MM)")
    return month


def shift_month(day, months_back):
    """Mois (AAAA-MM) situé months_back mois avant la date day."""
    if months_back < 0:
        raise ValueError("months_back doit être >= 0")
    n = day.year * 12 + day.month - 1 - months_back
    return f"{n // 12:04d}-{n % 12 + 1:02d}"


def resolve_months(requested, day, lag_months):
    """Mois demandés à la main, sinon le mois publié lag_months avant day.

    La TLC publie le fichier d'un mois environ deux mois plus tard.
    """
    if requested:
        return sorted({validate_month(m.strip()) for m in requested})
    return [shift_month(day, lag_months)]


def source_url(month):
    """URL du parquet du mois sur le site TLC (comme dans l'exercice 1)."""
    return f"{TLC_URL}/yellow_tripdata_{validate_month(month)}.parquet"


def month_bounds(month):
    """Bornes de pickup_date_id pour un mois, comme Branch2.monthBounds."""
    base = int(validate_month(month).replace("-", "")) * 100
    return base + 1, base + 31
