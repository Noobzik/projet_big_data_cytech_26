"""Pages Data Engineering : architecture du pipeline et qualité des données.

Tous les chiffres sont lus en direct : métadonnées des parquets dans RustFS
(``nyc_raw/`` et ``nyc_clean/``) et catalogue PostgreSQL (``nyc_dwh``).
"""

import os

import pandas as pd
import plotly.graph_objects as go
import pyarrow.dataset as ds
import pyarrow.fs as pafs
import pyarrow.parquet as pq
import streamlit as st

import nyc_ui as ui
from filters import month_label, quality
from nyc_ui import theme as t
from taxi_fare.config import Settings
from taxi_fare.data import s3_filesystem

RAW_PREFIX = os.getenv("S3_RAW_PREFIX", "nyc_raw")

# Règles de Transformations.validate (exercice 2).
CONTRACT = [
    ("vendor_id", "∈ {1, 2, 6, 7}", "Fournisseurs du dictionnaire NYC TLC"),
    ("pickup_datetime", "dans le mois du fichier",
     "Rejette les courses datées hors du mois traité"),
    ("durée", "> 0 et ≤ 24 h", "Dépose postérieure à la prise en charge"),
    ("passenger_count", "0 à 9 (null accepté)", "Nombre de passagers"),
    ("trip_distance", "0 à 200 miles", "Distances aberrantes rejetées"),
    ("rate_code_id", "∈ {1…6, 99}", "Null complété par 99 (inconnu)"),
    ("store_and_fwd_flag", "Y ou N (null accepté)", "Normalisé en majuscules"),
    ("PU / DOLocationID", "1 à 265", "Zones officielles NYC TLC"),
    ("payment_type", "∈ {0…6}", "Moyens de paiement du dictionnaire"),
    ("montants", "fare, tip, tolls, total ≥ 0",
     "Surcharges absentes complétées par 0"),
]


@st.cache_data(ttl=600, show_spinner="Lecture des métadonnées RustFS…")
def lake_inventory():
    """Inventaire du Data Lake : lignes et tailles des parquets par mois.

    Seules les métadonnées des fichiers parquet sont lues (pas les données).

    Returns
    -------
    pandas.DataFrame or None
        Une ligne par fichier de ``nyc_raw/`` : ``source_file``,
        ``raw_rows``, ``raw_bytes``, ``clean_rows`` et ``clean_bytes``.
        None si RustFS est injoignable.
    """
    settings = Settings()
    try:
        fs = s3_filesystem(settings)
        infos = fs.get_file_info(
            pafs.FileSelector(f"{settings.bucket}/{RAW_PREFIX}")
        )
    except OSError:
        return None
    rows = []
    for info in sorted(infos, key=lambda i: i.path):
        if not info.path.endswith(".parquet"):
            continue
        name = info.path.rsplit("/", 1)[-1]
        with fs.open_input_file(info.path) as fh:
            raw_rows = pq.ParquetFile(fh).metadata.num_rows
        clean_path = f"{settings.bucket}/{settings.clean_prefix}/{name}"
        clean_rows = clean_bytes = None
        try:
            parts = fs.get_file_info(pafs.FileSelector(clean_path))
            files = [p.path for p in parts if p.path.endswith(".parquet")]
            clean_rows = ds.dataset(
                files, filesystem=fs, format="parquet"
            ).count_rows()
            clean_bytes = sum(p.size for p in parts if p.size)
        except (OSError, ValueError):
            pass
        rows.append(
            dict(
                source_file=name,
                raw_rows=raw_rows,
                raw_bytes=info.size,
                clean_rows=clean_rows,
                clean_bytes=clean_bytes,
            )
        )
    return pd.DataFrame(rows)


def month_of(source_file):
    """Mois ``AAAA-MM`` d'un nom de fichier NYC TLC.

    Parameters
    ----------
    source_file : str
        Ex. ``yellow_tripdata_2025-01.parquet``.

    Returns
    -------
    str
        Ex. ``2025-01``.
    """
    return source_file.removeprefix("yellow_tripdata_").split(".")[0]


def mb(n):
    """Taille lisible en Mo.

    Parameters
    ----------
    n : float
        Taille en octets.

    Returns
    -------
    str
        Ex. ``59,2 Mo``.
    """
    return f"{ui.num(n / 1e6, 1)} Mo"


def pipeline_html(stats):
    """Schéma horizontal du pipeline, avec chiffres réels.

    Parameters
    ----------
    stats : dict
        Libellés chiffrés par étape.

    Returns
    -------
    str
        HTML.
    """
    stages = [
        ("globe", "Source", "NYC TLC",
         "Parquet mensuels Yellow Taxi, publiés sur le CDN officiel.",
         stats["source"]),
        ("database", "Data Lake", "RustFS",
         "Stockage objet S3. <code>nyc_raw/</code> brut, "
         "<code>nyc_clean/</code> validé.", stats["lake"]),
        ("cpu", "Traitement", "Spark 4.2 · Scala",
         "Normalisation, contrat de données, puis deux branches.",
         stats["spark"]),
        ("layers", "Data Warehouse", "PostgreSQL 17",
         "Modèle en flocon : <code>fact_trip</code> + 8 dimensions.",
         stats["dwh"]),
        ("monitor", "Restitution", "Streamlit",
         "BI en SQL sur le DWH, modèle ML sur <code>nyc_clean/</code>.",
         stats["app"]),
    ]
    cells = []
    for i, (ico, role, name, desc, stat) in enumerate(stages):
        accent = " accent" if i == 2 else ""
        cells.append(
            f'<div class="pl-node{accent}"><div class="pl-top">'
            f'<span class="pl-ico">{ui.icon(ico, 18)}</span>'
            f'<span class="pl-role">{role}</span></div>'
            f'<div class="pl-name">{name}</div>'
            f'<div class="pl-desc">{desc}</div>'
            f'<div class="pl-stat">{stat}</div></div>'
        )
        if i < len(stages) - 1:
            cells.append(
                f'<div class="pl-arrow">{ui.icon("arrow-right", 18)}</div>'
            )
    css = """
<style>
.pl {display: grid; grid-template-columns: 1fr 24px 1fr 24px 1fr 24px 1fr
  24px 1fr; align-items: stretch; gap: .5rem;}
.pl-node {background: #fff; border: 1px solid #E3E0D8; border-radius: 14px;
  padding: 1rem 1rem .9rem; display: flex; flex-direction: column;}
.pl-node.accent {background: #171717; border-color: #171717;}
.pl-top {display: flex; align-items: center; gap: .5rem;}
.pl-ico {width: 32px; height: 32px; border-radius: 9px; background: #F7F6F2;
  display: grid; place-items: center; color: #171717;}
.accent .pl-ico {background: #FFC72C;}
.pl-role {color: #8A877F; font-size: .64rem; font-weight: 600;
  letter-spacing: .14em; text-transform: uppercase;}
.pl-name {font-family: 'Space Grotesk', Inter, sans-serif; font-weight: 700;
  font-size: 1.15rem; letter-spacing: -.02em; margin: .7rem 0 .3rem;
  color: #171717;}
.accent .pl-name {color: #F7F6F2;}
.pl-desc {color: #5C5A55; font-size: .8rem; line-height: 1.45; flex: 1;}
.accent .pl-desc {color: #B9B6AD;}
.pl-desc code, .pl-stat code {font-size: .72rem;}
.pl-stat {margin-top: .8rem; padding-top: .6rem; border-top: 1px solid
  #EFEDE7; font-family: 'Space Grotesk', Inter, sans-serif; font-weight: 600;
  font-size: .82rem; color: #171717;}
.accent .pl-stat {border-color: #2E2E2E; color: #FFC72C;}
.pl-arrow {display: grid; place-items: center; color: #8A877F;}
</style>"""
    return css + f'<div class="pl">{"".join(cells)}</div>'


def snowflake_svg(counts):
    """Schéma du modèle en flocon (SVG), avec le nombre de lignes réel.

    Parameters
    ----------
    counts : dict
        ``{table: nombre de lignes}``.

    Returns
    -------
    str
        SVG.
    """
    w, h = 212, 58
    boxes = {
        "dim_date": (30, 30),
        "dim_time": (30, 151),
        "dim_vendor": (30, 272),
        "fact_trip": (365, 106),
        "dim_rate_code": (700, 30),
        "dim_payment_type": (700, 151),
        "dim_location": (700, 272),
        "dim_borough": (968, 211),
        "dim_service_zone": (968, 333),
    }
    roles = {
        "dim_date": "pickup / dropoff_date_id",
        "dim_time": "pickup / dropoff_hour_id",
        "dim_vendor": "vendor_id",
        "dim_rate_code": "rate_code_id",
        "dim_payment_type": "payment_type_id",
        "dim_location": "pu / do_location_id",
        "dim_borough": "borough_id",
        "dim_service_zone": "service_zone_id",
    }
    fx, fy = boxes["fact_trip"]
    fh = 150
    lines = []
    for name, (x, y) in boxes.items():
        if name in ("fact_trip", "dim_borough", "dim_service_zone"):
            continue
        cy = y + h / 2
        if x < fx:
            x1, x2 = x + w, fx
        else:
            x1, x2 = fx + w, x
        fact_x = x2 if x < fx else x1
        dim_x = x1 if x < fx else x2
        lines.append(
            f'<line x1="{dim_x}" y1="{cy}" x2="{fact_x}" '
            f'y2="{fy + fh / 2}" stroke="#C9C6BD" stroke-width="1.2"/>'
        )
    lx, ly = boxes["dim_location"]
    for snow in ("dim_borough", "dim_service_zone"):
        sx, sy = boxes[snow]
        lines.append(
            f'<line x1="{lx + w}" y1="{ly + h / 2}" x2="{sx}" '
            f'y2="{sy + h / 2}" stroke="#FFC72C" stroke-width="2.4"/>'
        )
    shapes = []
    for name, (x, y) in boxes.items():
        n = counts.get(name)
        n_txt = f"{ui.num(n)} lignes" if n is not None else ""
        if name == "fact_trip":
            shapes.append(
                f'<rect x="{x}" y="{y}" width="{w}" height="{fh}" rx="12" '
                'fill="#171717"/>'
                f'<text x="{x + 16}" y="{y + 30}" class="sf-t" '
                'fill="#FFC72C">fact_trip</text>'
                f'<text x="{x + 16}" y="{y + 52}" class="sf-s" '
                f'fill="#B9B6AD">{n_txt}</text>'
                f'<text x="{x + 16}" y="{y + 82}" class="sf-s" '
                'fill="#E3E0D8">Grain : une course</text>'
                f'<text x="{x + 16}" y="{y + 102}" class="sf-s" '
                'fill="#E3E0D8">Mesures : montants, distance,</text>'
                f'<text x="{x + 16}" y="{y + 120}" class="sf-s" '
                'fill="#E3E0D8">durée, passagers</text>'
            )
            continue
        snow = name in ("dim_borough", "dim_service_zone")
        stroke = "#FFC72C" if snow else "#D3D0C7"
        shapes.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" '
            f'fill="#FFFFFF" stroke="{stroke}" stroke-width="1.4"/>'
            f'<text x="{x + 14}" y="{y + 24}" class="sf-t" '
            f'fill="#171717">{name}</text>'
            f'<text x="{x + 14}" y="{y + 44}" class="sf-s" fill="#8A877F">'
            f"{roles[name]} · {n_txt}</text>"
        )
    style = (
        "<style>.sf-t{font:600 14px 'Space Grotesk',Inter,sans-serif}"
        ".sf-s{font:400 11px Inter,sans-serif}</style>"
    )
    return (
        '<svg viewBox="0 0 1200 420" width="100%" role="img" '
        'aria-label="Modèle en flocon du Data Warehouse">'
        f'{style}{"".join(lines)}{"".join(shapes)}'
        '<text x="968" y="196" class="sf-s" fill="#8A877F">Branche flocon '
        ": hiérarchie géographique</text></svg>"
    )


def architecture():
    """Page Architecture du pipeline."""
    inv = lake_inventory()
    by_file = quality("by_file")
    tables = quality("tables").set_index("table_name").n_rows.to_dict()
    size = quality("size").iloc[0]

    ui.page_header(
        "Data Engineering · Architecture",
        "Du fichier brut au tableau de bord",
        "Une architecture Data Lake → Data Warehouse de bout en bout, "
        "lancée en local avec Docker Compose. Chaque chiffre de cette page "
        "est lu en direct dans RustFS et PostgreSQL.",
        [
            ("Infrastructure", "Docker Compose"),
            ("Mois chargés", str(len(by_file))),
            ("Base", "nyc_dwh"),
        ],
    )
    n_raw = int(inv.raw_rows.sum()) if inv is not None else None
    stats = {
        "source": f"{len(by_file)} fichiers mensuels",
        "lake": (
            f"{len(inv)} fichiers · {mb(inv.raw_bytes.sum())} bruts"
            if inv is not None
            else "RustFS injoignable"
        ),
        "spark": (
            f"{ui.num(n_raw)} → {ui.num(by_file.dwh_rows.sum())} lignes"
            if n_raw
            else f"{ui.num(by_file.dwh_rows.sum())} lignes validées"
        ),
        "dwh": f"{mb(size.fact_bytes)} · fact_trip avec index",
        "app": "9 pages · cache SQL 10 min",
    }
    ui.raw(pipeline_html(stats))

    ui.section("Ce que fait chaque étape")
    c1, c2, c3 = st.columns(3, gap="medium")
    steps = [
        (
            c1,
            "Exercice 1",
            "Collecte vers le Data Lake",
            [
                "<b>download</b> : CDN NYC TLC → <code>data/raw/</code>",
                "<b>upload</b> : <code>data/raw/</code> → "
                "<code>s3a://datalake/nyc_raw/</code>",
                "<b>direct</b> : flux HTTP → RustFS, sans disque local",
                "Création du bucket via le SDK AWS S3, relecture Spark "
                "et comptage après chaque envoi",
            ],
        ),
        (
            c2,
            "Exercice 2",
            "Un job Spark, deux branches",
            [
                "<b>normalize</b> : schéma canonique (noms, types, colonnes "
                "absentes selon l'année)",
                "<b>validate</b> : contrat de données NYC TLC (10 règles)",
                "<b>Branche 1</b> : parquet Snappy → <code>nyc_clean/</code>",
                "<b>Branche 2</b> : <code>toFactTrip</code> puis JDBC par "
                "lots de 10 000, idempotent par fichier source",
            ],
        ),
        (
            c3,
            "Exercice 3",
            "Modélisation OLAP",
            [
                "<code>creation.sql</code> : tables, clés et contraintes "
                "CHECK",
                "<code>insertion.sql</code> : référentiels NYC TLC, "
                "265 zones, calendrier, heures",
                "Exécutés automatiquement au premier démarrage du conteneur",
                "Flocon sur la géographie : zone → arrondissement, "
                "zone → zone de service",
            ],
        ),
    ]
    for col, eyebrow, title, bullets in steps:
        with col, ui.card(f"arch-{eyebrow[-1]}"):
            ui.card_title(title, tag=eyebrow)
            ui.raw(
                '<ul style="margin:.2rem 0 0;padding-left:1.1rem;'
                'color:#3A3936;font-size:.84rem;line-height:1.6">'
                + "".join(f"<li>{b}</li>" for b in bullets)
                + "</ul>"
            )

    ui.section("Modèle en flocon")
    with ui.card("arch-snow"):
        ui.card_title(
            "Data Warehouse nyc_dwh",
            "Table de faits au centre, dimensions autour ; en jaune, la "
            "branche normalisée qui fait du modèle un flocon",
            "PostgreSQL 17",
        )
        ui.raw(snowflake_svg(tables))


def data_quality():
    """Page Qualité des données."""
    inv = lake_inventory()
    by_file = quality("by_file")
    cons = quality("constraints")

    ui.page_header(
        "Data Engineering · Qualité",
        "Qualité des données",
        "Ce que le contrat de données a retenu et rejeté, mois par mois, "
        "et les garde-fous appliqués à chaque étape du pipeline.",
        [("Contrat", "NYC TLC Yellow"), ("Contrôles", "Spark + PostgreSQL")],
    )
    if inv is None:
        ui.note(
            "RustFS est injoignable : les volumes bruts ne peuvent pas être "
            "lus. Lancer <code>docker compose up -d rustfs</code>.",
            "alert",
        )
        st.stop()

    df = inv.merge(by_file, on="source_file", how="outer").sort_values(
        "source_file"
    )
    df["month"] = df.source_file.map(month_of)
    df["rejected"] = df.raw_rows - df.dwh_rows
    df["reject_rate"] = df.rejected / df.raw_rows
    loaded = df.dropna(subset=["dwh_rows", "raw_rows"])
    raw_total = loaded.raw_rows.sum()
    dwh_total = loaded.dwh_rows.sum()
    same = (loaded.clean_rows == loaded.dwh_rows).all()
    n_check = int((cons.kind == "Contrôle (CHECK)").sum())
    n_fk = int((cons.kind == "Clé étrangère").sum())

    ui.kpi_strip(
        [
            dict(label="Courses brutes", value=ui.num(raw_total),
                 icon="download", sub=f"{len(loaded)} fichiers nyc_raw/"),
            dict(label="Courses validées", value=ui.num(dwh_total),
                 icon="check", sub="chargées dans fact_trip", hero=True),
            dict(label="Rejetées", value=ui.num(raw_total - dwh_total),
                 icon="x",
                 sub=f"{ui.pct((raw_total - dwh_total) / raw_total)} "
                 "des courses brutes"),
            dict(label="Branches 1 et 2",
                 value="Identiques" if same else "Écart",
                 icon="shield",
                 sub="lignes nyc_clean/ vs fact_trip",
                 trend="up" if same else "down"),
            dict(label="Contraintes en base", value=str(n_check + n_fk),
                 icon="database",
                 sub=f"{n_check} CHECK · {n_fk} clés étrangères"),
        ],
        cols="repeat(5, minmax(0, 1fr))",
    )

    left, right = st.columns([1.55, 1], gap="medium")
    with left, ui.card("q-files"):
        ui.card_title(
            "Bilan par fichier",
            "Courses validées et rejetées par le contrat de données",
            "nyc_raw → fact_trip",
        )
        fig = go.Figure()
        months = [month_label(*map(int, m.split("-"))) for m in loaded.month]
        fig.add_bar(
            x=months,
            y=loaded.dwh_rows,
            name="Validées",
            marker=dict(color=t.INK, cornerradius=3),
            hovertemplate="%{x}<br><b>%{y:,.0f}</b> validées<extra></extra>",
        )
        fig.add_bar(
            x=months,
            y=loaded.rejected,
            name="Rejetées",
            marker=dict(color=t.TAXI, cornerradius=3),
            customdata=loaded.reject_rate,
            hovertemplate="%{x}<br><b>%{y:,.0f}</b> rejetées "
            "(%{customdata:.1%})<extra></extra>",
        )
        fig.update_layout(
            barmode="stack", height=280, bargap=0.55, separators=", "
        )
        fig.update_yaxes(tickformat="~s")
        ui.chart(fig)
        ui.data_table(
            loaded[
                [
                    "month",
                    "raw_rows",
                    "clean_rows",
                    "dwh_rows",
                    "rejected",
                    "reject_rate",
                    "raw_bytes",
                    "clean_bytes",
                ]
            ]
            .assign(
                reject_rate=lambda d: (d.reject_rate * 100).round(2),
                raw_bytes=lambda d: (d.raw_bytes / 1e6).round(1),
                clean_bytes=lambda d: (d.clean_bytes / 1e6).round(1),
            )
            .rename(
                columns={
                    "month": "Mois",
                    "raw_rows": "Brutes (nyc_raw)",
                    "clean_rows": "Validées (nyc_clean)",
                    "dwh_rows": "Chargées (fact_trip)",
                    "rejected": "Rejetées",
                    "reject_rate": "Taux de rejet (%)",
                    "raw_bytes": "Brut (Mo)",
                    "clean_bytes": "Nettoyé (Mo)",
                }
            ),
            "Détail par fichier",
        )

    with right, ui.card("q-checks"):
        ui.card_title("Contrôles de cohérence", "Vérifiés à l'ouverture")
        checks = []
        for r in loaded.itertuples():
            ok = r.clean_rows == r.dwh_rows
            checks.append(
                (ok, f"{r.month} · branches 1 et 2 alignées",
                 f"{ui.num(r.clean_rows)} lignes dans nyc_clean/, "
                 f"{ui.num(r.dwh_rows)} dans fact_trip")
            )
            start = pd.Timestamp(f"{r.month}-01")
            end = start + pd.offsets.MonthBegin(1)
            inside = start <= r.first_trip and r.last_trip < end
            checks.append(
                (inside, f"{r.month} · dates dans le mois",
                 f"du {r.first_trip:%d/%m %H:%M} au {r.last_trip:%d/%m %H:%M}")
            )
        fill = loaded.rate_unknown.sum()
        nulls = loaded.passengers_null.sum()
        checks.append(
            (True, "Valeurs complétées",
             f"{ui.num(fill)} codes tarifaires absents → 99 ; "
             f"{ui.num(nulls)} nombres de passagers laissés à null")
        )
        out = []
        for ok, title, body in checks:
            color = t.GREEN if ok else t.RED
            ico = ui.icon("check" if ok else "x", 15, color, 2.2)
            out.append(
                '<div style="display:flex;gap:.65rem;padding:.55rem 0;'
                'border-top:1px solid #EFEDE7">'
                f'<span style="margin-top:2px">{ico}</span><div>'
                f'<div style="font-weight:600;font-size:.86rem">{title}</div>'
                f'<div style="color:#8A877F;font-size:.78rem">{body}</div>'
                "</div></div>"
            )
        ui.raw("".join(out))

    left, right = st.columns(2, gap="medium")
    with left, ui.card("q-contract"):
        ui.card_title(
            "Contrat de données appliqué par Spark",
            "Règles de Transformations.validate — une ligne qui en viole "
            "une est rejetée",
            "Exercice 2",
        )
        rows = "".join(
            '<tr><td style="padding:.45rem .6rem .45rem 0"><code>'
            f"{c}</code></td>"
            f'<td style="padding:.45rem .6rem;font-weight:600">{r}</td>'
            f'<td style="padding:.45rem 0;color:#8A877F">{d}</td></tr>'
            for c, r, d in CONTRACT
        )
        ui.raw(
            '<table style="width:100%;border-collapse:collapse;'
            'font-size:.8rem">' + rows + "</table>"
        )
    with right, ui.card("q-cons"):
        ui.card_title(
            "Contraintes PostgreSQL sur fact_trip",
            "Lues dans le catalogue pg_constraint : seconde barrière à "
            "l'insertion",
            "Exercice 3",
        )
        checks = cons[cons.kind == "Contrôle (CHECK)"]
        rows = "".join(
            '<div style="padding:.42rem 0;border-top:1px solid #EFEDE7">'
            f'<code style="font-size:.74rem">{ui.esc(r.definition)}</code>'
            "</div>"
            for r in checks.itertuples()
        )
        ui.raw(rows)
        ui.data_table(
            cons.rename(
                columns={
                    "name": "Contrainte",
                    "kind": "Type",
                    "definition": "Définition",
                }
            ),
            "Toutes les contraintes",
        )
