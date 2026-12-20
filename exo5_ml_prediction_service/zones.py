"""Libellés TLC issus du référentiel SQL de l'exercice 3."""

import re
from pathlib import Path

ZONE_SQL = (Path(__file__).resolve().parents[1]
            / "exo3_sql_olap" / "insertion.sql")
SQL_TEXT = r"'((?:[^']|'')*)'"
ZONE_ROW = re.compile(
    rf"^\s*\((\d+),\s*{SQL_TEXT},\s*{SQL_TEXT},\s*{SQL_TEXT}\)\s*,?\s*$",
    re.MULTILINE,
)


def load_zones(path=ZONE_SQL):
    """Lit les identifiants et libellés de zones sans connexion à Postgres.

    Parameters
    ----------
    path : pathlib.Path or str
        Script d'insertion du référentiel SQL.

    Returns
    -------
    dict of int to str
        Libellés de sélection, indexés par identifiant TLC.

    Raises
    ------
    ValueError
        Si les 265 identifiants ne sont pas présents une seule fois.
    """
    content = Path(path).read_text(encoding="utf-8-sig")
    rows = ZONE_ROW.findall(content)
    zones = {}
    for code, borough, name, _ in rows:
        code = int(code)
        if code in zones:
            raise ValueError(f"Zone TLC en double : {code}")
        borough = borough.replace("''", "'")
        name = name.replace("''", "'")
        zones[code] = f"{name} — {borough} (ID {code})"
    if set(zones) != set(range(1, 266)):
        raise ValueError("Référentiel incomplet : 265 zones TLC attendues")
    return zones
