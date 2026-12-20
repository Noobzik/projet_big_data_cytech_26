"""Charge les requêtes communes à psql et à Psycopg."""

import re
from datetime import date
from pathlib import Path

SQL_PATH = Path(__file__).with_name("queries.sql")
PARAMETER = re.compile(r"(?<!:):(date_debut|date_fin|arrondissement_id)\b")


def load_queries(path=SQL_PATH):
    """Associe chaque section SQL nommée à une requête paramétrée."""
    sections = re.split(
        r"^-- name: ([a-z_]+)\s*$", path.read_text(encoding="utf-8"),
        flags=re.MULTILINE,
    )
    result = {}
    for name, sql in zip(sections[1::2], sections[2::2]):
        if name in result:
            raise ValueError(f"Requête SQL en double : {name}")
        result[name] = PARAMETER.sub(r"%(\1)s", sql.strip())
    return result


def filter_params(start: date, end: date, borough_id: int = 0):
    """Construit les clés date_id inclusives utilisées par le flocon."""
    if start > end:
        raise ValueError("La date de début doit précéder la date de fin.")
    if not isinstance(borough_id, int) or borough_id < 0:
        raise ValueError("Identifiant d'arrondissement invalide.")
    return {
        "date_debut": start.year * 10000 + start.month * 100 + start.day,
        "date_fin": end.year * 10000 + end.month * 100 + end.day,
        "arrondissement_id": borough_id,
    }


QUERIES = load_queries()
