"""Contrôles de cohérence entre nyc_raw, nyc_clean et fact_trip."""

# janvier et février 2025 gardent 93,6 % et 92,4 % des courses :
# en dessous de 85 %, les données ou les règles ont changé
MIN_KEPT = 0.85
# Branche 1 et branche 2 doivent produire le même nombre de courses
MIN_FACT = 1.0


def kept_ratio(counts):
    """Part des courses brutes gardées par le nettoyage."""
    if counts["raw_rows"] <= 0:
        return 0.0
    return counts["clean_rows"] / counts["raw_rows"]


def check_month(counts):
    """Liste des problèmes trouvés pour un mois (vide si tout va bien)."""
    month = counts["month"]
    raw, clean, fact = (counts["raw_rows"], counts["clean_rows"],
                        counts["fact_rows"])

    empty = [name for name, n in [("nyc_raw", raw), ("nyc_clean", clean),
                                  ("fact_trip", fact)] if n <= 0]
    if empty:
        return [f"{month} : aucune ligne dans {name}" for name in empty]

    problems = []
    if clean > raw:
        problems.append(f"{month} : nyc_clean a plus de lignes que nyc_raw")
    elif clean / raw < MIN_KEPT:
        problems.append(f"{month} : seulement {clean / raw:.1%} des courses "
                        "gardées")
    if fact > clean:
        problems.append(f"{month} : fact_trip a plus de lignes que "
                        "nyc_clean (doublons ?)")
    elif fact / clean < MIN_FACT:
        problems.append(f"{month} : fact_trip incomplet ({fact} sur {clean})")
    return problems
