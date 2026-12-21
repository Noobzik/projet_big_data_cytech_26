"""Pages Business Intelligence (exercice 4), connectées au Data Warehouse."""

from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import nyc_ui as ui
from filters import load
from nyc_ui import theme as t

ROOT = Path(__file__).resolve().parents[3]
CENTROIDS_CSV = ROOT / "references" / "taxi_zone_centroids.csv"
MPH_TO_KMH = 1.609344
DAYS = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"]
DAYS_LONG = [
    "lundi",
    "mardi",
    "mercredi",
    "jeudi",
    "vendredi",
    "samedi",
    "dimanche",
]
PAYMENTS_FR = {
    "Credit card": "Carte bancaire",
    "Cash": "Espèces",
    "Flex Fare trip": "Flex Fare",
    "Dispute": "Litige",
    "No charge": "Gratuit",
    "Unknown": "Inconnu",
    "Voided trip": "Annulée",
}


def flt():
    """Filtres globaux choisis dans la barre latérale.

    Returns
    -------
    filters.Filters
        Sélection courante.
    """
    return st.session_state["filters"]


def q(name):
    """Requête analytique avec les filtres globaux.

    Parameters
    ----------
    name : str
        Clé de ``queries.QUERIES``.

    Returns
    -------
    pandas.DataFrame
        Résultat.
    """
    return load(name, *flt().args)


@st.cache_data
def centroids():
    """Point intérieur de chaque zone de taxi (lat, lon).

    Calculé une fois pour toutes à partir du shapefile officiel NYC TLC.

    Returns
    -------
    pandas.DataFrame
        Colonnes ``LocationID``, ``lat`` et ``lon``.
    """
    return pd.read_csv(CENTROIDS_CSV)


def evolution(cur, prev, label, good_up=True):
    """Texte et sens d'une évolution par rapport au mois précédent.

    Parameters
    ----------
    cur, prev : float
        Valeur courante et valeur de référence.
    label : str
        Nom du mois de référence.
    good_up : bool or None, optional
        True si une hausse est favorable, None pour un indicateur neutre.

    Returns
    -------
    tuple
        ``(texte, tendance)`` ; tendance ``"up"``, ``"down"`` ou None.
    """
    if prev is None or pd.isna(prev) or not prev:
        return None, None
    rel = cur / prev - 1
    text = f"{ui.pct(rel, 1, sign=True)} vs {label.split()[0].lower()}"
    if good_up is None:
        return text, None
    return text, ("up" if (rel >= 0) == good_up else "down")


def bar_colors(values, highlight):
    """Couleurs de barres : anthracite, avec une seule barre en jaune.

    Parameters
    ----------
    values : sequence
        Valeurs des barres.
    highlight : int
        Position de la barre mise en avant.

    Returns
    -------
    list of str
        Couleurs.
    """
    return [t.TAXI if i == highlight else t.INK for i in range(len(values))]


def header(title, lede, eyebrow="Business Intelligence"):
    """En-tête des pages BI avec rappel des filtres.

    Parameters
    ----------
    title : str
        Titre de la page.
    lede : str
        Introduction.
    eyebrow : str, optional
        Surtitre.
    """
    ui.page_header(eyebrow, title, lede, flt().meta())


def empty_guard():
    """Arrête la page si les filtres ne renvoient aucune course."""
    if not q("kpis").iloc[0].trips:
        ui.note("Aucune course ne correspond à ces filtres.", "alert")
        st.stop()


def fig_daily(daily, height=300):
    """Courses par jour et moyenne mobile sur 7 jours.

    Parameters
    ----------
    daily : pandas.DataFrame
        Sortie de la requête ``daily``.
    height : int, optional
        Hauteur en pixels.

    Returns
    -------
    plotly.graph_objects.Figure
        Courbes.
    """
    ma = daily.trips.rolling(7, center=True).mean()
    jours = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."]
    days = pd.to_datetime(daily.day)
    labels = [f"{jours[d.weekday()]} {d:%d/%m/%Y}" for d in days]
    fig = go.Figure()
    fig.add_scatter(
        x=daily.day,
        y=daily.trips,
        name="Courses par jour",
        mode="lines",
        line=dict(color=t.G300, width=1.4),
        customdata=labels,
        hovertemplate="%{customdata}<br><b>%{y:,.0f} courses</b>"
        "<extra></extra>",
    )
    fig.add_scatter(
        x=daily.day,
        y=ma,
        name="Moyenne mobile 7 jours",
        mode="lines",
        line=dict(color=t.INK, width=2.6),
        hovertemplate="Moyenne 7 j : <b>%{y:,.0f}</b><extra></extra>",
    )
    fig.update_layout(
        height=height, hovermode="x unified", separators=", "
    )
    fig.update_yaxes(tickformat="~s")
    fig.update_xaxes(tickformat="%d/%m", hoverformat="%d/%m/%Y")
    return fig


def fig_heat(grid, scale, title, fmt, reverse=False, height=300):
    """Heatmap jour × heure.

    Parameters
    ----------
    grid : pandas.DataFrame
        7 lignes (jours) × 24 colonnes (heures).
    scale : list
        Échelle de couleurs.
    title : str
        Titre de la légende.
    fmt : str
        Format d3 de la valeur dans l'infobulle.
    reverse : bool, optional
        Inverse l'échelle (valeur faible = couleur intense).
    height : int, optional
        Hauteur en pixels.

    Returns
    -------
    plotly.graph_objects.Figure
        Heatmap.
    """
    fig = go.Figure(
        go.Heatmap(
            z=grid.values,
            x=[f"{h} h" for h in range(24)],
            y=DAYS,
            colorscale=scale,
            reversescale=reverse,
            xgap=2,
            ygap=2,
            hovertemplate="%{y} · %{x}<br><b>%{z:" + fmt + "}</b>"
            "<extra></extra>",
            colorbar=dict(title=dict(text=title, side="top"), len=0.9),
        )
    )
    fig.update_layout(height=height, separators=", ")
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(tickvals=[f"{h} h" for h in range(0, 24, 3)])
    return fig


def fig_bars(x, y, highlight, hover, height=260, horizontal=False):
    """Barres anthracite avec une barre mise en avant.

    Parameters
    ----------
    x, y : sequence
        Catégories et valeurs (ou l'inverse si ``horizontal``).
    highlight : int
        Position de la barre en jaune.
    hover : str
        Gabarit d'infobulle.
    height : int, optional
        Hauteur en pixels.
    horizontal : bool, optional
        Barres horizontales.

    Returns
    -------
    plotly.graph_objects.Figure
        Barres.
    """
    values = x if horizontal else y
    fig = go.Figure(
        go.Bar(
            x=x,
            y=y,
            orientation="h" if horizontal else "v",
            marker=dict(
                color=bar_colors(values, highlight), cornerradius=3
            ),
            hovertemplate=hover,
        )
    )
    fig.update_layout(height=height, separators=", ")
    if horizontal:
        fig.update_yaxes(autorange="reversed", showgrid=False)
        fig.update_xaxes(showgrid=True, gridcolor=t.G50)
    return fig


def speed_grid():
    """Vitesse moyenne (km/h) par jour de la semaine et heure.

    Returns
    -------
    pandas.DataFrame
        7 × 24.
    """
    sh = q("speed_heat")
    sh["kmh"] = sh.avg_speed_mph * MPH_TO_KMH
    grid = sh.pivot(index="dow", columns="hour", values="kmh")
    return grid.reindex(index=range(1, 8), columns=range(24))


def trips_grid():
    """Nombre de courses par jour de la semaine et heure.

    Returns
    -------
    pandas.DataFrame
        7 × 24.
    """
    hd = q("hour_dow")
    grid = hd.pivot(index="dow", columns="hour", values="trips")
    return grid.reindex(index=range(1, 8), columns=range(24)).fillna(0)


def overview():
    """Page Vue d'ensemble : indicateurs clés et constats."""
    f = flt()
    empty_guard()
    k = q("kpis").iloc[0]
    p = load("kpis", *f.prev, f.borough, f.day_type).iloc[0] if f.prev else {}

    header(
        "Vue d'ensemble",
        f"{ui.num(k.trips)} courses de taxis jaunes, validées par le "
        "pipeline Spark et chargées dans le Data Warehouse. L'essentiel de "
        "l'activité new-yorkaise, en un coup d'œil.",
    )

    def ev(col, good_up=True):
        """Évolution d'un indicateur par rapport au mois précédent.

        Parameters
        ----------
        col : str
            Colonne de l'indicateur.
        good_up : bool or None, optional
            Sens favorable de la variation.

        Returns
        -------
        dict
            Texte et tendance pour :func:`nyc_ui.kpi_strip`.
        """
        if not f.prev:
            return {"sub": None}
        text, trend = evolution(k[col], p[col], f.prev_label, good_up)
        return {"sub": text, "trend": trend}

    ui.kpi_strip(
        [
            dict(
                label="Courses",
                value=ui.num(k.trips),
                hero=True,
                icon="route",
                **(ev("trips") if f.prev else {"sub": "courses validées"}),
            ),
            dict(
                label="Chiffre d'affaires",
                value=ui.num(k.revenue / 1e6, 1),
                unit="M$",
                **ev("revenue"),
            ),
            dict(
                label="Prix moyen",
                value=ui.num(k.avg_amount, 2),
                unit="$",
                **ev("avg_amount", None),
            ),
            dict(
                label="Distance moyenne",
                value=ui.num(k.avg_distance, 2),
                unit="mi",
                **ev("avg_distance", None),
            ),
            dict(
                label="Pourboire · carte",
                value=ui.pct(k.tip_rate),
                **(
                    ev("tip_rate", None)
                    if f.prev
                    else {"sub": "pourboire / prix de la course"}
                ),
            ),
        ],
        cols="1.35fr repeat(4, minmax(0, 1fr))",
    )

    left, right = st.columns([2.05, 1], gap="medium")
    with left, ui.card("ov-daily"):
        daily = q("daily")
        ui.card_title(
            "Activité quotidienne",
            "Nombre de courses par jour de prise en charge",
            "dim_date",
        )
        ui.chart(fig_daily(daily, 318))
        ui.data_table(
            daily.rename(
                columns={
                    "day": "Jour",
                    "trips": "Courses",
                    "avg_amount": "Prix moyen ($)",
                }
            ).round(2)
        )

    with right, ui.card("ov-insights"):
        ui.card_title("Constats clés", "Calculés sur la sélection courante")
        grid = trips_grid()
        dow, hour = divmod(int(grid.values.argmax()), 24)
        items = [
            (
                "Heure de pointe",
                f"<mark>{DAYS_LONG[dow].capitalize()}, {hour} h</mark>",
                f"Le créneau le plus chargé : {ui.num(grid.values.max())} "
                "courses cumulées sur la période.",
            )
        ]
        bb = q("by_borough").set_index("borough")
        if {"Queens", "Manhattan"} <= set(bb.index) and f.borough is None:
            ratio = bb.avg_amount["Queens"] / bb.avg_amount["Manhattan"]
            items.append(
                (
                    "Effet aéroport",
                    f"× {ui.num(ratio, 1)}",
                    "Prix moyen d'un départ du Queens (JFK, LaGuardia) "
                    "comparé à Manhattan : "
                    f"{ui.money(bb.avg_amount['Queens'])} contre "
                    f"{ui.money(bb.avg_amount['Manhattan'])}.",
                )
            )
        else:
            top = q("top_zones").iloc[0]
            share = top.trips / k.trips
            items.append(
                (
                    "Zone n° 1",
                    ui.esc(top.zone),
                    f"{ui.pct(share)} des départs de la sélection, "
                    f"pour un prix moyen de {ui.money(top.avg_amount)}.",
                )
            )
        bh = q("by_hour")
        bh["kmh"] = bh.avg_speed_mph * MPH_TO_KMH
        fast, slow = bh.loc[bh.kmh.idxmax()], bh.loc[bh.kmh.idxmin()]
        items.append(
            (
                "Congestion",
                f"{ui.num(fast.kmh)} → {ui.num(slow.kmh)} km/h",
                f"Vitesse moyenne à {int(fast.hour)} h contre "
                f"{int(slow.hour)} h : le trafic divise la vitesse par "
                f"{ui.num(fast.kmh / slow.kmh, 1)}.",
            )
        )
        ui.insights(items)

    c1, c2, c3 = st.columns(3, gap="medium")
    with c1, ui.card("ov-zones"):
        ui.card_title("Zones de départ", "Top 5 en nombre de courses")
        top = q("top_zones").head(5)
        ui.ranking(
            [
                (f"{ui.esc(r.zone)} <em>· {ui.esc(r.borough)}</em>", r.trips)
                for r in top.itertuples()
            ],
            ui.num,
        )
    with c2, ui.card("ov-pay"):
        ui.card_title("Moyens de paiement", "Part des courses")
        pay = q("payment")
        pay = pay[pay.trips > 0]
        total = pay.trips.sum()
        ui.ranking(
            [
                (PAYMENTS_FR.get(r.payment, r.payment), r.trips / total)
                for r in pay.head(5).itertuples()
            ],
            ui.pct,
        )
    with c3, ui.card("ov-hours"):
        ui.card_title("Rythme horaire", "Courses par heure de départ")
        bh = q("by_hour")
        fig = fig_bars(
            bh.hour,
            bh.trips,
            int(bh.trips.idxmax()),
            "%{x} h<br><b>%{y:,.0f} courses</b><extra></extra>",
            height=218,
        )
        fig.update_xaxes(tickvals=list(range(0, 24, 6)), ticksuffix=" h")
        fig.update_yaxes(tickformat="~s")
        ui.chart(fig)


def activity():
    """Page Activité : évolution quotidienne et rythmes."""
    empty_guard()
    header(
        "Activité",
        "Quand les New-Yorkais prennent-ils le taxi ? Tendance quotidienne, "
        "semaine type et rythme heure par heure.",
    )
    daily = q("daily")
    daily["dow"] = pd.to_datetime(daily.day).dt.dayofweek
    week = daily.groupby("dow").trips.mean().reindex(range(7))

    left, right = st.columns([2.05, 1], gap="medium")
    with left, ui.card("ac-daily"):
        ui.card_title(
            "Courses par jour",
            "Valeurs quotidiennes et moyenne mobile centrée sur 7 jours",
            "dim_date",
        )
        ui.chart(fig_daily(daily, 300))
        ui.data_table(
            daily.drop(columns="dow")
            .rename(
                columns={
                    "day": "Jour",
                    "trips": "Courses",
                    "avg_amount": "Prix moyen ($)",
                }
            )
            .round(2)
        )
    with right, ui.card("ac-week"):
        ui.card_title("Semaine type", "Moyenne de courses par jour")
        best = int(week.values.argmax())
        fig = fig_bars(
            DAYS,
            week.values,
            best,
            "%{x}<br><b>%{y:,.0f} courses</b> en moyenne<extra></extra>",
            height=244,
        )
        fig.update_yaxes(tickformat="~s")
        ui.chart(fig)
        low = int(week.values.argmin())
        ui.takeaway(
            f"Le <b>{DAYS_LONG[best]}</b> compte en moyenne "
            f"<mark>{ui.pct(week.values[best] / week.values[low] - 1, 0)}"
            f"</mark> de courses de plus que le {DAYS_LONG[low]}."
        )

    left, right = st.columns([2.05, 1], gap="medium")
    with left, ui.card("ac-heat"):
        ui.card_title(
            "Intensité jour × heure",
            "Courses cumulées par jour de la semaine et heure de départ",
            "dim_date × dim_time",
        )
        grid = trips_grid()
        ui.chart(fig_heat(grid, t.SEQUENTIAL, "Courses", ",.0f", height=290))
        ui.data_table(
            grid.set_axis(DAYS)
            .set_axis([f"{h} h" for h in range(24)], axis=1)
            .rename_axis("Jour")
            .reset_index()
        )
    with right, ui.card("ac-read"):
        ui.card_title("Lecture", "Ce que montre la heatmap")
        dow, hour = divmod(int(grid.values.argmax()), 24)
        night = grid.iloc[:, 0:4].sum(axis=1).set_axis(range(7))
        n_hi, n_lo = int(night.idxmax()), int(night.idxmin())
        ui.insights(
            [
                (
                    "Pic",
                    f"{DAYS_LONG[dow].capitalize()} {hour} h",
                    f"Le créneau le plus chargé : {ui.num(grid.values.max())}"
                    " courses cumulées sur la période.",
                ),
                (
                    "Nuit (0 h – 4 h)",
                    f"{DAYS_LONG[n_hi].capitalize()} en tête",
                    f"{ui.num(night[n_hi])} courses de nuit le "
                    f"{DAYS_LONG[n_hi]}, contre {ui.num(night[n_lo])} le "
                    f"{DAYS_LONG[n_lo]}.",
                ),
                (
                    "Creux",
                    f"{int(grid.sum().values.argmin())} h",
                    "L'heure la moins demandée, tous jours confondus.",
                ),
            ]
        )


def geography():
    """Page Géographie : carte, zones, trajets et arrondissements."""
    f = flt()
    empty_guard()
    header(
        "Géographie",
        "Où commencent les courses et combien elles coûtent : 263 zones "
        "officielles NYC TLC, de Manhattan aux aéroports.",
    )
    left, right = st.columns([1.7, 1], gap="medium")
    with left, ui.card("geo-map", dark=True):
        ui.card_title(
            "Carte des départs",
            "<span style='color:#A8A59D'>Taille : nombre de courses · "
            "couleur : prix moyen</span>",
        )
        zm = q("zones_map").merge(
            centroids(), left_on="location_id", right_on="LocationID"
        )
        fig = px.scatter_map(
            zm,
            lat="lat",
            lon="lon",
            size="trips",
            color="avg_amount",
            hover_name="zone",
            custom_data=["borough", "trips", "avg_amount"],
            color_continuous_scale=t.SEQUENTIAL_DARK,
            range_color=(15, 75),
            size_max=26,
            opacity=0.88,
            zoom=10.3 if f.borough else 9.85,
            center=dict(
                lat=zm.lat.mean() if f.borough else 40.73,
                lon=zm.lon.mean() if f.borough else -73.9,
            ),
            map_style="carto-darkmatter",
        )
        fig.update_traces(
            hovertemplate="<b>%{hovertext}</b> · %{customdata[0]}<br>"
            "%{customdata[1]:,.0f} courses<br>"
            "Prix moyen : %{customdata[2]:.2f} $<extra></extra>",
        )
        fig.update_layout(
            height=560,
            separators=", ",
            margin=dict(l=0, r=0, t=0, b=0),
            coloraxis_colorbar=dict(
                title=dict(text="Prix moyen ($)", font=dict(color=t.G200)),
                tickfont=dict(color=t.G200),
                orientation="h",
                x=0.02,
                xanchor="left",
                y=0.03,
                yanchor="bottom",
                len=0.36,
                thickness=8,
                xpad=12,
                ypad=10,
                bgcolor="rgba(23,23,23,.85)",
            ),
        )
        ui.chart(fig)
    with right, ui.card("geo-zones"):
        ui.card_title("Top 10 des zones", "Départs, sur la sélection")
        top = q("top_zones")
        ui.ranking(
            [
                (f"{ui.esc(r.zone)} <em>· {ui.esc(r.borough)}</em>", r.trips)
                for r in top.itertuples()
            ],
            ui.num,
        )
        ui.data_table(
            top.rename(
                columns={
                    "zone": "Zone",
                    "borough": "Arrondissement",
                    "trips": "Courses",
                    "avg_amount": "Prix moyen ($)",
                }
            ).round(2)
        )

    left, right = st.columns(2, gap="medium")
    with left, ui.card("geo-routes"):
        ui.card_title(
            "Trajets les plus fréquents",
            "Zone de départ → zone d'arrivée (hors trajets intra-zone)",
        )
        routes = q("top_routes")
        ui.ranking(
            [
                (
                    f"{ui.esc(r.pickup)} <em>→</em> {ui.esc(r.dropoff)}",
                    r.trips,
                )
                for r in routes.itertuples()
            ],
            ui.num,
        )
        ui.data_table(
            routes.rename(
                columns={
                    "pickup": "Départ",
                    "dropoff": "Arrivée",
                    "trips": "Courses",
                    "avg_amount": "Prix moyen ($)",
                    "avg_distance": "Distance moyenne (mi)",
                }
            ).round(2)
        )
    with right, ui.card("geo-boro"):
        ui.card_title(
            "Arrondissements",
            "Part des départs · prix moyen · distance moyenne",
            "dim_location → dim_borough",
        )
        bb = q("by_borough").sort_values("trips", ascending=False)
        total = bb.trips.sum()
        ui.ranking(
            [
                (
                    f"{ui.esc(r.borough)} <em>· {ui.money(r.avg_amount)} · "
                    f"{ui.num(r.avg_distance, 1)} mi</em>",
                    r.trips / total,
                )
                for r in bb.itertuples()
            ],
            ui.pct,
        )
        ui.takeaway(
            "Cette vue suit la branche « flocon » du modèle : chaque zone "
            "est rattachée à son arrondissement par une dimension dédiée."
        )


def prices():
    """Page Prix et paiements."""
    empty_guard()
    header(
        "Prix et paiements",
        "Combien coûte une course, comment elle est réglée et ce qui fait "
        "varier son prix.",
    )
    k = q("kpis").iloc[0]
    s = q("fare_stats").iloc[0]
    pay = q("payment")
    pay = pay[pay.trips > 0]
    card_share = pay.set_index("payment").trips.get("Credit card", 0)
    ui.kpi_strip(
        [
            dict(label="Prix moyen", value=ui.num(k.avg_amount, 2), unit="$",
                 sub="total payé, taxes et pourboire inclus"),
            dict(label="Prix médian", value=ui.num(s.median_amount, 2),
                 unit="$", sub="la moitié des courses coûte moins"),
            dict(label="9e décile", value=ui.num(s.p90_amount, 2), unit="$",
                 sub="90 % des courses coûtent moins"),
            dict(label="Prix au mile", value=ui.num(s.per_mile, 2),
                 unit="$/mi", sub="courses d'au moins 0,5 mile"),
            dict(label="Paiement par carte",
                 value=ui.pct(card_share / pay.trips.sum()),
                 sub=f"pourboire moyen {ui.pct(k.tip_rate)}"),
        ]
    )

    left, right = st.columns([2.05, 1], gap="medium")
    with left, ui.card("pr-hist"):
        ui.card_title(
            "Distribution des prix",
            "Nombre de courses par tranche de 5 $ (dernière tranche : "
            "150 $ et plus)",
        )
        hist = q("fare_hist")
        labels = [
            "150 $ +" if b >= 150 else f"{int(b)}–{int(b) + 5} $"
            for b in hist.bucket
        ]
        fig = fig_bars(
            labels,
            hist.trips,
            int(hist.trips.idxmax()),
            "%{x}<br><b>%{y:,.0f} courses</b><extra></extra>",
            height=290,
        )
        fig.update_layout(bargap=0.12)
        fig.update_xaxes(tickangle=0, nticks=10)
        fig.update_yaxes(tickformat="~s")
        ui.chart(fig)
        mode = labels[int(hist.trips.idxmax())]
        ui.takeaway(
            f"La tranche la plus fréquente est <mark>{mode}</mark>. La "
            "distribution est très asymétrique : les longues courses vers "
            "les aéroports tirent la moyenne au-dessus de la médiane."
        )
    with right, ui.card("pr-pay"):
        ui.card_title(
            "Moyens de paiement", "Part des courses, dim_payment_type"
        )
        total = pay.trips.sum()
        ui.ranking(
            [
                (PAYMENTS_FR.get(r.payment, r.payment), r.trips / total)
                for r in pay.itertuples()
            ],
            lambda v: ui.pct(v, 2 if v < 0.01 else 1),
        )
        ui.data_table(
            pay.assign(
                payment=pay.payment.map(PAYMENTS_FR).fillna(pay.payment),
                part=(pay.trips / total).round(4),
            ).rename(
                columns={
                    "payment": "Paiement",
                    "trips": "Courses",
                    "part": "Part",
                }
            )
        )

    left, right = st.columns(2, gap="medium")
    with left, ui.card("pr-hour"):
        ui.card_title(
            "Prix moyen selon l'heure de départ", "En dollars", "dim_time"
        )
        bh = q("by_hour")
        fig = fig_bars(
            bh.hour,
            bh.avg_amount,
            int(bh.avg_amount.idxmax()),
            "%{x} h<br><b>%{y:.2f} $</b> en moyenne<extra></extra>",
            height=250,
        )
        fig.update_xaxes(tickvals=list(range(0, 24, 3)), ticksuffix=" h")
        ui.chart(fig)
        peak = bh.loc[bh.avg_amount.idxmax()]
        ui.takeaway(
            f"Les courses de <b>{int(peak.hour)} h</b> sont les plus chères "
            f"(<mark>{ui.money(peak.avg_amount)}</mark>) : peu de trajets "
            "urbains, beaucoup de départs vers les aéroports."
        )
    with right, ui.card("pr-boro"):
        ui.card_title(
            "Prix moyen par arrondissement de départ",
            "En dollars",
            "dim_borough",
        )
        bb = q("by_borough")
        fig = fig_bars(
            bb.avg_amount,
            bb.borough,
            0,
            "%{y}<br><b>%{x:.2f} $</b> en moyenne<extra></extra>",
            height=250,
            horizontal=True,
        )
        ui.chart(fig)
        ui.data_table(
            bb.rename(
                columns={
                    "borough": "Arrondissement",
                    "trips": "Courses",
                    "avg_amount": "Prix moyen ($)",
                    "avg_distance": "Distance moyenne (mi)",
                }
            ).round(2)
        )


def traffic():
    """Page Trafic : vitesse et congestion."""
    empty_guard()
    header(
        "Trafic",
        "La vitesse moyenne des courses (distance / durée) révèle la "
        "congestion de la ville, heure par heure.",
    )
    k = q("kpis").iloc[0]
    s = q("fare_stats").iloc[0]
    bh = q("by_hour")
    bh["kmh"] = bh.avg_speed_mph * MPH_TO_KMH
    fast, slow = bh.loc[bh.kmh.idxmax()], bh.loc[bh.kmh.idxmin()]
    ui.kpi_strip(
        [
            dict(label="Vitesse moyenne",
                 value=ui.num(s.avg_speed_mph * MPH_TO_KMH, 1),
                 unit="km/h", sub="courses d'au moins 1 minute"),
            dict(label="Durée moyenne", value=ui.num(k.avg_duration, 1),
                 unit="min", sub="de la prise en charge à la dépose"),
            dict(label="Heure la plus fluide", value=f"{int(fast.hour)} h",
                 sub=f"{ui.num(fast.kmh, 1)} km/h en moyenne"),
            dict(label="Heure la plus lente", value=f"{int(slow.hour)} h",
                 sub=f"{ui.num(slow.kmh, 1)} km/h en moyenne"),
        ]
    )

    left, right = st.columns([2.05, 1], gap="medium")
    with left, ui.card("tr-hour"):
        ui.card_title(
            "Vitesse moyenne heure par heure", "En km/h", "dim_time"
        )
        fig = go.Figure(
            go.Scatter(
                x=bh.hour,
                y=bh.kmh,
                mode="lines",
                line=dict(color=t.INK, width=2.6, shape="spline"),
                fill="tozeroy",
                fillcolor="rgba(23,23,23,.06)",
                hovertemplate="%{x} h<br><b>%{y:.1f} km/h</b>"
                "<extra></extra>",
            )
        )
        fig.add_scatter(
            x=[slow.hour],
            y=[slow.kmh],
            mode="markers+text",
            marker=dict(size=12, color=t.TAXI, line=dict(color=t.INK,
                                                         width=1.5)),
            text=[f"{ui.num(slow.kmh, 1)} km/h"],
            textposition="bottom center",
            textfont=dict(color=t.INK, size=11),
            hoverinfo="skip",
        )
        fig.update_layout(height=290, showlegend=False, separators=", ")
        fig.update_xaxes(tickvals=list(range(0, 24, 2)), ticksuffix=" h")
        fig.update_yaxes(rangemode="tozero")
        ui.chart(fig)
        ui.takeaway(
            f"De <b>{ui.num(fast.kmh)} km/h</b> à {int(fast.hour)} h à "
            f"<b>{ui.num(slow.kmh)} km/h</b> à {int(slow.hour)} h : "
            "la congestion divise la vitesse par "
            f"<mark>{ui.num(fast.kmh / slow.kmh, 1)}</mark>."
        )
    with right, ui.card("tr-period"):
        ui.card_title(
            "Moments de la journée", "Vitesse moyenne, en km/h", "dim_time"
        )
        per = q("by_period")
        per["kmh"] = per.avg_speed_mph * MPH_TO_KMH
        ranked = per.sort_values("kmh", ascending=False)
        ui.ranking(
            [(ui.esc(r.period), r.kmh) for r in ranked.itertuples()],
            lambda v: f"{ui.num(v, 1)} km/h",
        )
        ui.data_table(
            per[["period", "trips", "kmh"]]
            .rename(
                columns={
                    "period": "Période",
                    "trips": "Courses",
                    "kmh": "km/h",
                }
            )
            .round(1)
        )

    with ui.card("tr-heat"):
        ui.card_title(
            "Carte de la congestion",
            "Vitesse moyenne par jour et heure : plus la case est sombre, "
            "plus le trafic est lent",
            "dim_date × dim_time",
        )
        grid = speed_grid()
        ui.chart(
            fig_heat(
                grid, t.SEQUENTIAL, "km/h", ".1f", reverse=True, height=270
            )
        )
        ui.data_table(
            grid.round(1)
            .set_axis(DAYS)
            .set_axis([f"{h} h" for h in range(24)], axis=1)
            .rename_axis("Jour")
            .reset_index()
        )
