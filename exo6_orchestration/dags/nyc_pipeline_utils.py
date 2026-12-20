"""Fonctions de l'orchestration NYC, testables sans Airflow ni Docker."""

import calendar
import logging
import os
import re
import subprocess
import time

LOG = logging.getLogger(__name__)
MONTH_PATTERN = r"[0-9]{4}-(0[1-9]|1[0-2])"


def validate_month(month):
    """Retourne un mois AAAA-MM valide, sans interpolation shell."""
    if not isinstance(month, str) or not re.fullmatch(MONTH_PATTERN, month):
        raise ValueError("Mois attendu au format AAAA-MM.")
    if int(month[:4]) < 2009:
        raise ValueError("Année antérieure au dataset TLC.")
    return month


def select_month(requested, scheduled_date, default_month):
    """Mois manuel prioritaire ; sinon retard de publication de trois mois."""
    if requested is not None:
        return validate_month(requested)
    if scheduled_date is None:
        return validate_month(default_month)
    year, month = divmod(scheduled_date.year * 12 + scheduled_date.month - 1 - 3, 12)
    return validate_month(f"{year:04d}-{month + 1:02d}")


def month_bounds(month):
    """Bornes date_id inclusives, et nombre de jours calendaires."""
    year, number = map(int, validate_month(month).split("-"))
    days = calendar.monthrange(year, number)[1]
    base = year * 10000 + number * 100
    return base + 1, base + days, days


def run_command(args):
    """Transmet stdout/stderr aux logs et propage le code retour non nul."""
    start = time.monotonic()
    lines = []
    with subprocess.Popen(
        args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", bufsize=1,
    ) as process:
        for line in process.stdout:
            line = line.rstrip("\r\n")
            lines.append(line)
            LOG.info("%s", line)
        status = process.wait()
    elapsed = round(time.monotonic() - start, 2)
    LOG.info("Code retour : %s ; durée : %.2f s", status, elapsed)
    if status:
        raise RuntimeError(f"Commande en échec (code {status}). Consulter les logs.")
    return "\n".join(lines), elapsed


def spark_command(exercise, month):
    """Réutilise le script de soumission existant dans spark-master."""
    if exercise not in ("exo1", "exo2"):
        raise ValueError("Exercice Spark inconnu.")
    root = os.environ["PROJECT_CONTAINER_ROOT"].rstrip("/")
    command = ["docker", "exec", "spark-master", "bash",
               f"{root}/scripts/submit-spark.sh", exercise, validate_month(month)]
    if exercise == "exo1":
        command.append("--direct")
    return command


def extract_count(log, pattern):
    """Exige un résultat unique (les répétitions identiques sont admises)."""
    values = {int(value) for value in re.findall(pattern, log, re.MULTILINE)}
    if len(values) != 1:
        raise ValueError(f"Compteur absent ou incohérent dans les logs : {pattern}")
    return values.pop()


def parse_collection(log):
    """Nombre brut confirmé par la relecture Spark de l'exercice 1."""
    raw = extract_count(log, r"^OK : [^\n]+ contient (\d+) courses\s*$")
    if raw <= 0:
        raise ValueError("Dataset brut vide.")
    return raw


def parse_ingestion(log, raw):
    """Vérifie les compteurs d'ingestion et des deux branches."""
    counts = {
        "raw": extract_count(log, r"^Lignes lues : (\d+)\s*$"),
        "valid": extract_count(log, r"^Lignes valides : (\d+)\s*$"),
        "rejected": extract_count(log, r"^Lignes rejetées : (\d+)\s*\("),
        "clean": extract_count(log, r"^Branche 1 OK : [^\n]+ contient (\d+) courses conformes"),
        "warehouse": extract_count(log, r"^Branche 2 OK : [^\n]+ contient (\d+) courses pour"),
    }
    if (counts["raw"] != raw or counts["valid"] <= 0
            or counts["valid"] + counts["rejected"] != raw
            or counts["clean"] != counts["valid"]
            or counts["warehouse"] != counts["valid"]):
        raise ValueError(f"Comptages incohérents : {counts}")
    return counts


def postgres_command(month):
    """Contrôle SQL indépendant ; seules des bornes numériques sont injectées."""
    start, end, _ = month_bounds(month)
    query = (
        "SELECT count(*), count(DISTINCT date_id) FROM fait_course "
        f"WHERE date_id BETWEEN {start} AND {end};"
    )
    # Les identifiants sont lus dans le conteneur PostgreSQL existant.
    return ["docker", "exec", "postgres", "sh", "-c",
            'exec psql -X -A -t -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" '
            '-d "$POSTGRES_DB" -c "$1"', "sh", query]


def verify_postgres(log, month, expected):
    """Valide le résultat SQL et retourne le nombre de faits et jours actifs."""
    lines = re.findall(r"^(\d+)\|(\d+)\s*$", log, re.MULTILINE)
    if len(lines) != 1:
        raise ValueError("Résultat SQL de contrôle absent ou ambigu.")
    facts, dates = map(int, lines[0])
    _, _, days = month_bounds(month)
    if facts != expected or not 1 <= dates <= days:
        raise ValueError(f"PostgreSQL incohérent : {facts} faits, {dates} jours.")
    return {"postgres_facts": facts, "active_days": dates}
