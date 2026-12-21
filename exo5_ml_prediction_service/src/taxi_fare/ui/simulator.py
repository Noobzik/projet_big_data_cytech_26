"""Page Simulateur tarifaire : estimation du prix d'une course."""

import datetime as dt
import math

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import nyc_ui as ui
from nyc_ui import theme as t
from taxi_fare.data import DataValidationError
from taxi_fare.predict import predict
from taxi_fare.ui.common import get_zones, model_or_stop, month_short

# Distance routière / distance à vol d'oiseau : médiane mesurée sur les
# 2,9 M courses de janvier 2025 (zones de départ et d'arrivée différentes).
DETOUR_FACTOR = 1.25
WINDOW_HOURS = 2
RATE_CODES = {
    1: "Tarif standard",
    2: "JFK (forfait)",
    3: "Newark",
    4: "Nassau / Westchester",
    5: "Prix négocié",
    6: "Course partagée",
}
PAYMENT_TYPES = {1: "Carte bancaire", 2: "Espèces", 0: "Flex Fare"}
VENDORS = {2: "Curb Mobility", 1: "Creative Mobile Technologies"}
DAYS_SHORT = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."]
MONTHS = [
    "janv.",
    "févr.",
    "mars",
    "avr.",
    "mai",
    "juin",
    "juil.",
    "août",
    "sept.",
    "oct.",
    "nov.",
    "déc.",
]

CSS = """
<style>
.sim-fh {display: flex; align-items: center; gap: .5rem; color: #171717;
  font-family: 'Space Grotesk', Inter, sans-serif; font-weight: 600;
  font-size: .78rem; letter-spacing: .12em; text-transform: uppercase;
  margin: .35rem 0 -.2rem;}
.sim-fh .ny-icon {color: #8A877F;}
.sim-price {padding: .3rem .2rem .2rem;}
.sim-price .lbl {color: #A8A59D; font-size: .68rem; font-weight: 600;
  letter-spacing: .16em; text-transform: uppercase;}
.sim-price .v {font-family: 'Space Grotesk', Inter, sans-serif;
  font-weight: 700; font-size: 5.2rem; line-height: .95;
  letter-spacing: -.06em; color: #FFC72C; margin: .55rem 0 .5rem;}
.sim-price .v small {font-size: 2.2rem; letter-spacing: -.02em;
  margin-left: .25rem; color: #F7F6F2;}
.sim-price .rng {color: #CFCCC4; font-size: .86rem;}
.sim-price .trip {display: flex; flex-wrap: wrap; gap: .4rem;
  margin-top: .9rem;}
.sim-warn {display: flex; gap: .55rem; align-items: flex-start;
  color: #A8A59D; font-size: .76rem; line-height: 1.45;
  border-top: 1px solid #2E2E2E; padding-top: .75rem; margin-top: .2rem;}
.sim-best {display: grid; gap: .1rem;}
.sim-best .k {color: #8A877F; font-size: .66rem; font-weight: 600;
  letter-spacing: .14em; text-transform: uppercase; margin-top: .85rem;}
.sim-best .k:first-child {margin-top: 0;}
.sim-best .big {font-family: 'Space Grotesk', Inter, sans-serif;
  font-weight: 700; font-size: 2.3rem; letter-spacing: -.04em;
  color: #171717; line-height: 1.05;}
.sim-best .big span {font-size: 1rem; color: #5C5A55; font-weight: 500;
  letter-spacing: 0; margin-left: .35rem;}
.sim-best .mid {font-family: 'Space Grotesk', Inter, sans-serif;
  font-weight: 600; font-size: 1.2rem; color: #171717;}
.sim-best .save {display: inline-block; background: #FFC72C;
  color: #171717; border-radius: 6px; padding: .15rem .5rem;
  font-weight: 700; font-family: 'Space Grotesk', Inter, sans-serif;}
.sim-best .d {color: #5C5A55; font-size: .8rem;}
</style>
"""


def haversine_miles(lat1, lon1, lat2, lon2):
    """Distance à vol d'oiseau entre deux points, en miles.

    Parameters
    ----------
    lat1, lon1, lat2, lon2 : float
        Coordonnées en degrés.

    Returns
    -------
    float
        Distance en miles.
    """
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = (
        math.sin(dp / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    )
    return 2 * 3958.8 * math.asin(math.sqrt(a))


def estimate_distance(zones, pu, do):
    """Distance routière estimée entre deux zones (pour pré-remplir).

    Parameters
    ----------
    zones : pandas.DataFrame
        Sortie de ``get_zones``.
    pu, do : int
        Zones de départ et d'arrivée.

    Returns
    -------
    float
        Distance en miles (1 mile minimum, arrondie au dixième).
    """
    a, b = zones.loc[pu], zones.loc[do]
    if pd.isna(a.lat) or pd.isna(b.lat):
        return 2.0
    crow = haversine_miles(a.lat, a.lon, b.lat, b.lon)
    return round(max(1.0, crow * DETOUR_FACTOR), 1)


def form_heading(name, text):
    """Intertitre du formulaire.

    Parameters
    ----------
    name : str
        Icône.
    text : str
        Libellé.
    """
    ui.raw(f'<div class="sim-fh">{ui.icon(name, 15)}{text}</div>')


def trip_form(zones):
    """Paramètres de la course.

    Parameters
    ----------
    zones : pandas.DataFrame
        Sortie de ``get_zones``.

    Returns
    -------
    pandas.DataFrame
        Une ligne au format attendu par ``predict``.
    """
    ids = list(zones.index)
    labels = zones["label"].to_dict()
    form_heading("route", "Trajet")
    pu = st.selectbox(
        "Départ", ids, index=ids.index(132), format_func=labels.get
    )
    do = st.selectbox(
        "Arrivée", ids, index=ids.index(236), format_func=labels.get
    )
    distance = st.number_input(
        "Distance (miles)",
        0.1,
        200.0,
        estimate_distance(zones, pu, do),
        0.1,
        format="%.1f",
        key=f"dist_{pu}_{do}",  # se recalcule quand le trajet change
        help="Pré-remplie : distance à vol d'oiseau × "
        f"{DETOUR_FACTOR} (rapport médian observé sur les courses "
        "réelles de janvier 2025). Modifiable.",
    )

    form_heading("clock", "Départ")
    c1, c2 = st.columns(2)
    day = c1.date_input("Date", dt.date(2025, 3, 14), format="DD/MM/YYYY")
    time = c2.time_input("Heure", dt.time(18, 30), step=900)
    passengers = st.slider("Passagers", 0, 6, 1)

    form_heading("card", "Tarif et paiement")
    airport = 2 if 132 in (pu, do) else 3 if 1 in (pu, do) else 1
    rate = st.selectbox(
        "Tarif",
        list(RATE_CODES),
        index=list(RATE_CODES).index(airport),
        format_func=RATE_CODES.get,
        key=f"rate_{pu}_{do}",
        help="Proposé automatiquement : forfait JFK ou Newark quand le "
        "trajet touche l'aéroport.",
    )
    c1, c2 = st.columns(2)
    payment = c1.selectbox(
        "Paiement", list(PAYMENT_TYPES), format_func=PAYMENT_TYPES.get
    )
    vendor = c2.selectbox(
        "Compagnie", list(VENDORS), format_func=VENDORS.get
    )

    pickup = pd.Timestamp(dt.datetime.combine(day, time))
    return pd.DataFrame(
        [
            {
                "vendor_id": vendor,
                "pickup_datetime": pickup,
                "passenger_count": passengers,
                "trip_distance": distance,
                "rate_code_id": rate,
                "pu_location_id": pu,
                "do_location_id": do,
                "payment_type": payment,
            }
        ]
    )


def route_map(zones, pu, do):
    """Carte sombre du trajet.

    Parameters
    ----------
    zones : pandas.DataFrame
        Sortie de ``get_zones``.
    pu, do : int
        Zones de départ et d'arrivée.

    Returns
    -------
    plotly.graph_objects.Figure
        Carte MapLibre (fond Carto, sans clé d'API).
    """
    a, b = zones.loc[pu], zones.loc[do]
    fig = go.Figure()
    fig.add_trace(
        go.Scattermap(
            lat=[a.lat, b.lat],
            lon=[a.lon, b.lon],
            mode="lines",
            line=dict(width=4, color=t.TAXI),
            hoverinfo="skip",
        )
    )
    fig.add_trace(
        go.Scattermap(
            lat=[a.lat, b.lat],
            lon=[a.lon, b.lon],
            mode="markers",
            marker=dict(size=[20, 20], color=[t.PAPER, t.TAXI]),
            hovertext=[f"Départ · {a.Zone}", f"Arrivée · {b.Zone}"],
            hoverinfo="text",
        )
    )
    fig.add_trace(
        go.Scattermap(
            lat=[a.lat, b.lat],
            lon=[a.lon, b.lon],
            mode="markers+text",
            marker=dict(size=[8, 8], color=[t.INK, t.INK]),
            text=[f"  {a.Zone}", f"  {b.Zone}"],
            textposition="middle right",
            textfont=dict(size=13, color=t.PAPER, family=t.FONT),
            hoverinfo="skip",
        )
    )
    span = max(abs(a.lat - b.lat), abs(a.lon - b.lon))
    zoom = next(
        (z for z, s in ((12.5, 0.02), (11.5, 0.05), (10.6, 0.12)) if span < s),
        9.8,
    )
    fig.update_layout(
        map=dict(
            style="carto-darkmatter",
            center=dict(lat=(a.lat + b.lat) / 2, lon=(a.lon + b.lon) / 2),
            zoom=zoom,
        ),
        height=470,
        margin=dict(l=0, r=0, t=0, b=0),
        showlegend=False,
    )
    return fig


@st.cache_data(show_spinner=False, max_entries=64)
def hourly_prices(trip_records):
    """Prix estimé de la même course pour chaque heure de la journée.

    Parameters
    ----------
    trip_records : tuple
        Course saisie, sous forme de paires (colonne, valeur) hashables.

    Returns
    -------
    pandas.DataFrame
        Colonnes ``hour`` et ``price``.
    """
    trip = pd.DataFrame([dict(trip_records)])
    day = trip["pickup_datetime"].iloc[0].normalize()
    trips = pd.concat([trip] * 24, ignore_index=True)
    trips["pickup_datetime"] = [
        day + pd.Timedelta(hours=h) for h in range(24)
    ]
    return pd.DataFrame(
        {"hour": range(24), "price": predict(model_or_stop(), trips)}
    )


def fig_hours(curve, hour, best):
    """Courbe du prix estimé selon l'heure de départ.

    Parameters
    ----------
    curve : pandas.DataFrame
        Sortie de :func:`hourly_prices`.
    hour : int
        Heure choisie.
    best : int
        Heure la moins chère.

    Returns
    -------
    plotly.graph_objects.Figure
        Courbe annotée.
    """
    fig = go.Figure()
    fig.add_scatter(
        x=curve.hour,
        y=curve.price,
        mode="lines+markers",
        line=dict(color=t.G300, width=2, shape="spline", smoothing=0.6),
        marker=dict(size=7, color=t.PAPER, line=dict(color=t.G500, width=1.5)),
        hovertemplate="Départ à %{x} h<br><b>%{y:.2f} $</b><extra></extra>",
        showlegend=False,
    )
    marks = [(best, t.TAXI, "Moins cher")]
    if hour != best:
        marks.insert(0, (hour, t.INK, "Votre départ"))
    for h, color, label in marks:
        price = float(curve.loc[curve.hour == h, "price"].iloc[0])
        fig.add_scatter(
            x=[h],
            y=[price],
            mode="markers",
            marker=dict(
                size=15, color=color, line=dict(color=t.INK, width=1.5)
            ),
            hoverinfo="skip",
            showlegend=False,
        )
        fig.add_annotation(
            x=h,
            y=price,
            text=f"<b>{label}</b> · {ui.num(price, 2)} $",
            showarrow=False,
            yshift=24,
            bgcolor=t.INK if color == t.INK else t.TAXI,
            font=dict(size=11, color=t.PAPER if color == t.INK else t.INK),
            borderpad=4,
        )
    lo, hi = curve.price.min(), curve.price.max()
    pad = max(1.5, (hi - lo) * 0.25)
    fig.update_layout(height=270, separators=", ")
    fig.update_xaxes(
        tickvals=list(range(0, 24, 2)), ticksuffix=" h", range=[-0.6, 23.6]
    )
    fig.update_yaxes(range=[lo - pad, hi + pad * 1.4], ticksuffix=" $")
    return fig


def page():
    """Page Simulateur tarifaire."""
    bundle = model_or_stop()
    zones = get_zones()
    m = bundle["metrics"]
    mae = m["model"]["mae"]
    ui.raw(CSS)
    ui.page_header(
        "Machine Learning · Simulateur",
        "Simulateur tarifaire",
        "Estimez le prix total d'une course de taxi jaune (tarif, taxes, "
        "péages et pourboire) avant de la commander, et trouvez l'heure de "
        "départ la plus avantageuse.",
        [
            ("Modèle", "HistGradientBoosting"),
            ("Entraîné sur", month_short(m["train_months"][0])),
            ("Erreur moyenne", f"± {ui.money(mae)}"),
        ],
    )

    left, right = st.columns([1, 1.62], gap="medium")
    with left, ui.card("sim-form"):
        trip = trip_form(zones)

    try:
        price = float(predict(bundle, trip)[0])
    except DataValidationError as exc:
        st.error(f"Paramètres invalides : {exc}")
        st.stop()
    r = trip.iloc[0]
    when = r.pickup_datetime
    when_txt = (
        f"{DAYS_SHORT[when.dayofweek]} {when.day} {MONTHS[when.month - 1]}"
        f" · {when:%H} h {when:%M}"
    )
    a, b = zones.loc[r.pu_location_id], zones.loc[r.do_location_id]
    whole, cents = f"{price:.2f}".split(".")

    with right, ui.card("sim-result", dark=True):
        ui.raw(
            '<div class="sim-price"><div class="lbl">Prix total estimé</div>'
            f'<div class="v">{ui.num(int(whole))}<small>,{cents} $</small>'
            "</div>"
            f'<div class="rng">Fourchette indicative : {ui.money(price - mae)}'
            f" – {ui.money(price + mae)} (± erreur absolue moyenne du "
            "modèle)</div>"
            '<div class="trip">'
            f'<span class="ny-pill dark">{ui.icon("pin", 12)}'
            f"{ui.esc(a.Zone)} → {ui.esc(b.Zone)}</span>"
            f'<span class="ny-pill dark">{ui.num(r.trip_distance, 1)} mi'
            "</span>"
            f'<span class="ny-pill dark">{ui.icon("calendar", 12)}'
            f"{when_txt}</span></div></div>"
        )
        ui.chart(route_map(zones, r.pu_location_id, r.do_location_id))
        ui.raw(
            f'<div class="sim-warn">{ui.icon("info", 15)}<div>Estimation '
            "statistique, pas un tarif garanti : le prix réel est fixé par "
            "le taximètre (trafic, attente, péages, pourboire choisi). "
            f"Sur {month_short(m['test_months'][0])}, le modèle se trompe en "
            f"moyenne de {ui.money(mae)}.</div></div>"
        )

    curve = hourly_prices(tuple(r.items()))
    hour = int(when.hour)
    best = int(curve.price.idxmin())
    chosen = float(curve.price[hour])
    lo_w, hi_w = max(0, hour - WINDOW_HOURS), min(23, hour + WINDOW_HOURS)
    window = curve.iloc[lo_w : hi_w + 1]  # noqa: E203
    best_w = int(window.price.idxmin())

    with ui.card("sim-hours"):
        ui.card_title(
            "Quand partir ?",
            "Même trajet, même jour : seule l'heure de départ change. "
            "Point jaune : le créneau le moins cher ; point noir : le vôtre.",
            "aide à la décision",
        )
        c1, c2 = st.columns([2.2, 1], gap="large")
        with c1:
            ui.chart(fig_hours(curve, hour, best))
        with c2:
            save = chosen - curve.price[best]
            save_w = chosen - curve.price[best_w]
            if best == hour:
                verdict = (
                    '<div class="d">Vous partez déjà sur le créneau le moins '
                    "cher de la journée.</div>"
                )
            else:
                verdict = (
                    '<div class="k">Économie potentielle</div>'
                    f'<div><span class="save">− {ui.money(save)}</span> '
                    f'<span class="d">soit {ui.pct(save / chosen)} '
                    "du prix estimé</span></div>"
                )
            window_txt = (
                f"{best_w} h · {ui.money(curve.price[best_w])}"
                + (f" (− {ui.money(save_w)})" if save_w > 0.005 else "")
                if best_w != hour
                else "votre heure est déjà la meilleure"
            )
            ui.raw(
                '<div class="sim-best">'
                '<div class="k">Meilleur tarif estimé</div>'
                f'<div class="big">{ui.money(curve.price[best])}'
                f"<span>à {best} h</span></div>"
                '<div class="k">Votre départ</div>'
                f'<div class="mid">{ui.money(chosen)} · {hour} h</div>'
                f"{verdict}"
                f'<div class="k">À ± {WINDOW_HOURS} h de votre départ</div>'
                f'<div class="d">{window_txt}</div></div>'
            )
        ui.data_table(
            curve.rename(
                columns={"hour": "Heure", "price": "Prix estimé ($)"}
            ),
            "Prix estimé heure par heure",
        )
