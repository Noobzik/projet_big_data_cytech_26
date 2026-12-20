"""Génère l'INSERT de dim_zone à partir de la table officielle des zones TLC.

Ce script Python a été généré par Claude Code, afin de ne pas recopier
l'entièreté des zones à la main.

Usage : python3 generate_zones.py > zones.sql
puis copier le contenu de zones.sql dans insertion.sql.
"""
import csv
import io
import urllib.request

URL = "https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv"


def sql_text(value):
    """Met une chaîne entre apostrophes SQL (une apostrophe s'écrit '')."""
    return "'" + value.replace("'", "''") + "'"


def main():
    with urllib.request.urlopen(URL) as response:
        text = io.TextIOWrapper(response, encoding="utf-8")
        rows = list(csv.DictReader(text))

    values = [
        f"    ({row['LocationID']}, {sql_text(row['Zone'])}, "
        f"{sql_text(row['Borough'])}, {sql_text(row['service_zone'])})"
        for row in rows
    ]

    print("INSERT INTO dim_zone "
          "(location_id, zone_name, borough_id, service_zone_id)")
    print("SELECT v.location_id, v.zone_name, b.borough_id, s.service_zone_id")
    print("FROM (VALUES")
    print(",\n".join(values))
    print(") AS v (location_id, zone_name, borough_name, service_zone_name)")
    print("JOIN dim_borough      b ON b.borough_name      = v.borough_name")
    print("JOIN dim_service_zone s "
          "ON s.service_zone_name = v.service_zone_name;")


if __name__ == "__main__":
    main()
