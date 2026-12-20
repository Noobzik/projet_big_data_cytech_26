"""Graphiques Altair du tableau de bord.

Tous les graphiques suivent les mêmes règles.

- une seule couleur pour une seule série (le bleu de la palette), deux
  séries au plus, avec une légende et une étiquette en bout de courbe ;
- des traits fins, courbes de 2 px, barres de 20 px au coin arrondi de
  4 px côté valeur, grille gris clair ;
- jamais deux axes verticaux sur un même graphique ;
- une seule teinte, du bleu clair au bleu foncé, pour les cartes de
  chaleur ;
- une info-bulle au survol, et la table des données sous chaque graphique
  dans l'application.
"""
import altair as alt

from dashboard.formatting import DAY_ABBREVIATIONS, month_label

BLUE = "#257de0"
"""Couleur 1 de la palette catégorielle (série unique)."""
ORANGE = "#f47230"
"""Couleur 2 de la palette catégorielle."""
SEQUENTIAL = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced",
              "#2370cd", "#1757ac", "#0e3d7e"]
"""Rampe bleue, du plus faible au plus fort."""
SURFACE = "#ffffff"
INK_SECONDARY = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
FONT = "system-ui, -apple-system, 'Segoe UI', sans-serif"
BAR_SIZE = 20
ROW_HEIGHT = 28

FRENCH_LOCALE = {
    "number": {
        "decimal": ",",
        "thousands": " ",
        "grouping": [3],
        "currency": ["", " $"],
        "percent": " %",
    },
    "time": {
        "dateTime": "%A %e %B %Y à %X",
        "date": "%d/%m/%Y",
        "time": "%H:%M:%S",
        "periods": ["AM", "PM"],
        "days": ["dimanche", "lundi", "mardi", "mercredi", "jeudi",
                 "vendredi", "samedi"],
        "shortDays": ["dim.", "lun.", "mar.", "mer.", "jeu.", "ven.",
                      "sam."],
        "months": ["janvier", "février", "mars", "avril", "mai", "juin",
                   "juillet", "août", "septembre", "octobre", "novembre",
                   "décembre"],
        "shortMonths": ["janv.", "févr.", "mars", "avr.", "mai", "juin",
                        "juil.", "août", "sept.", "oct.", "nov.", "déc."],
    },
}
"""Nombres et dates à la française dans les axes et les info-bulles."""

TWO_LINE_MONTH = "split(datum.label, ' ')"
"""Étiquette d'axe « nov. 2025 » écrite sur deux lignes."""


def _compact_axis(**options):
    """Axe en nombres abrégés (20k, 1,5M), avec « 0 » et non « 0k » en bas.

    Parameters
    ----------
    **options
        Autres réglages de l'axe (titre, orientation...).

    Returns
    -------
    altair.Axis
        L'axe.
    """
    return alt.Axis(format="~s",
                    labelExpr="datum.value == 0 ? '0' : datum.label",
                    **options)


def finish(chart):
    """Applique le style commun (police, couleurs des axes, format français).

    Parameters
    ----------
    chart : altair.TopLevelMixin
        Graphique construit par une fonction de ce module.

    Returns
    -------
    altair.TopLevelMixin
        Le même graphique, configuré.
    """
    # La largeur suit la page. La hauteur donnée est celle de la zone de tracé,
    # les axes et les légendes s'y ajoutent pour ne pas l'écraser.
    autosize = alt.AutoSizeParams(type="fit-x", contains="padding")
    return (
        chart.properties(autosize=autosize)
        .configure(locale=FRENCH_LOCALE, font=FONT)
        .configure_axis(
            gridColor=GRID, domainColor=AXIS, tickColor=AXIS,
            labelColor=INK_SECONDARY, titleColor=INK_SECONDARY,
            labelFontSize=12, titleFontSize=12, titleFontWeight="normal",
        )
        .configure_axisTemporal(grid=False)
        .configure_legend(
            labelColor=INK_SECONDARY, titleColor=INK_SECONDARY,
            labelFontSize=12, titleFontSize=12, titleFontWeight="normal",
        )
        .configure_view(strokeWidth=0)
    )


def _with_months(data):
    """Ajoute le libellé du mois et renvoie aussi l'ordre chronologique.

    Parameters
    ----------
    data : pandas.DataFrame
        Données avec une colonne ``month_id`` (AAAAMM).

    Returns
    -------
    tuple of (pandas.DataFrame, list of str)
        Les données avec une colonne ``month``, et les mois dans l'ordre.
    """
    data = data.sort_values("month_id").assign(
        month=lambda frame: frame["month_id"].map(month_label))
    return data, data["month"].drop_duplicates().tolist()


def _crosshair(lines, data, x, x_field, tooltip, color=None, pivot=None):
    """Ajoute à des courbes un réticule et une info-bulle au survol.

    Une ligne verticale suit le pointeur et se cale sur l'abscisse la plus
    proche ; l'info-bulle donne la valeur de chaque série à cet endroit.

    Parameters
    ----------
    lines : altair.Chart
        Les courbes.
    data : pandas.DataFrame
        Les données des courbes.
    x : altair.X
        L'encodage de l'axe horizontal des courbes.
    x_field : str
        La colonne de l'axe horizontal.
    tooltip : list
        Les champs de l'info-bulle.
    color : str, optional
        Couleur du point survolé, pour une courbe unique.
    pivot : tuple of (str, str), optional
        Colonne des séries et colonne des valeurs, pour plusieurs courbes.
        L'info-bulle les met côte à côte.

    Returns
    -------
    altair.LayerChart
        Les courbes, le réticule et le point survolé.
    """
    nearest = alt.selection_point(
        nearest=True, on="pointerover", fields=[x_field], empty=False,
        clear="pointerout")
    rules = alt.Chart(data)
    if pivot is not None:
        rules = rules.transform_pivot(pivot[0], value=pivot[1],
                                      groupby=[x_field])
    rules = rules.mark_rule(color=AXIS, strokeWidth=1).encode(
        x=x,
        opacity=alt.condition(nearest, alt.value(1), alt.value(0)),
        tooltip=tooltip,
    ).add_params(nearest)
    dot_style = {"size": 80, "stroke": SURFACE, "strokeWidth": 2,
                 "opacity": 1}
    if color is not None:
        dot_style["color"] = color
    dots = lines.mark_circle(**dot_style).transform_filter(nearest)
    return alt.layer(lines, rules, dots)


def daily_trips(data):
    """Courbe du nombre de courses par jour.

    Parameters
    ----------
    data : pandas.DataFrame
        Colonnes ``full_date``, ``trips`` et ``total_amount``.

    Returns
    -------
    altair.LayerChart
        La courbe avec son réticule.
    """
    span = data["full_date"].max() - data["full_date"].min()
    if len(data) and span.days > 62:
        # Un repère au début de chaque mois (sinon Vega en met toutes les
        # quatre semaines, et un même mois revient deux fois)
        axis = alt.Axis(format="%b %Y", labelAngle=0,
                        tickCount={"interval": "month", "step": 1})
    else:
        axis = alt.Axis(format="%-d %b", labelAngle=0)
    x = alt.X("full_date:T", title=None, axis=axis)
    lines = alt.Chart(data).mark_line(
        color=BLUE, strokeWidth=2, strokeCap="round", strokeJoin="round",
    ).encode(
        x=x,
        y=alt.Y("trips:Q", title="Courses par jour",
                axis=_compact_axis()),
    )
    tooltip = [
        alt.Tooltip("full_date:T", title="Jour", format="%A %-d %B %Y"),
        alt.Tooltip("trips:Q", title="Courses", format=",d"),
        alt.Tooltip("total_amount:Q", title="Chiffre d'affaires",
                    format="$,.0f"),
    ]
    return _crosshair(lines, data, x, "full_date", tooltip,
                      color=BLUE).properties(height=300)


def monthly_columns(data, field, title, value_format):
    """Une colonne par mois.

    Parameters
    ----------
    data : pandas.DataFrame
        Colonnes ``month_id`` (AAAAMM) et ``field``.
    field : str
        La mesure à afficher.
    title : str
        Le titre de l'axe vertical, qui nomme la mesure.
    value_format : str
        Format d3 de la valeur dans l'info-bulle.

    Returns
    -------
    altair.Chart
        Les colonnes.
    """
    data, months = _with_months(data)
    return alt.Chart(data).mark_bar(
        color=BLUE, size=BAR_SIZE, cornerRadiusEnd=4,
    ).encode(
        x=alt.X("month:N", sort=months, title=None,
                axis=alt.Axis(labelAngle=0, labelExpr=TWO_LINE_MONTH)),
        y=alt.Y(f"{field}:Q", title=title, axis=_compact_axis()),
        tooltip=[
            alt.Tooltip("month:N", title="Mois"),
            alt.Tooltip(f"{field}:Q", title=title, format=value_format),
        ],
    ).properties(height=280)


def monthly_line(data, field, title, value_format):
    """Courbe mensuelle d'une moyenne, avec un point par mois.

    L'axe vertical ne part pas de zéro, car la courbe montre les variations
    d'une moyenne et non une quantité.

    Parameters
    ----------
    data : pandas.DataFrame
        Colonnes ``month_id`` (AAAAMM) et ``field``.
    field : str
        La mesure à afficher.
    title : str
        Le titre de l'axe vertical, qui nomme la mesure.
    value_format : str
        Format d3 de la valeur (axe et info-bulle).

    Returns
    -------
    altair.Chart
        La courbe.
    """
    data, months = _with_months(data)
    return alt.Chart(data).mark_line(
        color=BLUE, strokeWidth=2, strokeCap="round", strokeJoin="round",
        point=alt.OverlayMarkDef(filled=True, size=64, color=BLUE,
                                 stroke=SURFACE, strokeWidth=2),
    ).encode(
        x=alt.X("month:N", sort=months, title=None,
                axis=alt.Axis(labelAngle=0, labelExpr=TWO_LINE_MONTH)),
        y=alt.Y(f"{field}:Q", title=title, scale=alt.Scale(zero=False),
                axis=alt.Axis(format=value_format)),
        tooltip=[
            alt.Tooltip("month:N", title="Mois"),
            alt.Tooltip(f"{field}:Q", title=title, format=value_format),
        ],
    ).properties(height=280)


def week_hour_heatmap(data):
    """Carte de chaleur jour de la semaine × heure de prise en charge.

    Parameters
    ----------
    data : pandas.DataFrame
        Colonnes ``day`` (jour abrégé), ``hour`` et ``trips_per_hour``
        (nombre moyen de courses sur une heure de ce jour-là).

    Returns
    -------
    altair.Chart
        La carte de chaleur.
    """
    return alt.Chart(data).mark_rect(cornerRadius=2).encode(
        x=alt.X("hour:O", title="Heure de prise en charge",
                scale=alt.Scale(paddingInner=0.08),
                axis=alt.Axis(labelAngle=0)),
        y=alt.Y("day:O", sort=list(DAY_ABBREVIATIONS), title=None,
                scale=alt.Scale(paddingInner=0.08)),
        color=alt.Color(
            "trips_per_hour:Q",
            title="Courses sur une heure, en moyenne",
            scale=alt.Scale(range=SEQUENTIAL),
            legend=alt.Legend(orient="top", format="~s", gradientLength=280),
        ),
        tooltip=[
            alt.Tooltip("day:O", title="Jour"),
            alt.Tooltip("hour:O", title="Heure"),
            alt.Tooltip("trips_per_hour:Q", title="Courses (moyenne)",
                        format=",.0f"),
        ],
    ).properties(height=7 * 34)


def speed_by_hour(data):
    """Vitesse moyenne selon l'heure, en semaine et le week-end.

    Parameters
    ----------
    data : pandas.DataFrame
        Colonnes ``hour``, ``day_type`` (« Semaine » ou « Week-end ») et
        ``speed_mph``.

    Returns
    -------
    altair.LayerChart
        Deux courbes, leur légende, leurs étiquettes et le réticule.

    Notes
    -----
    Chaque courbe porte son nom à une heure où les deux courbes sont à la
    fois écartées et plates (en bout de courbe, les deux noms se
    chevaucheraient ; sur une pente, le nom toucherait sa courbe).
    """
    series = ["Semaine", "Week-end"]
    x = alt.X("hour:Q", title="Heure de prise en charge",
              scale=alt.Scale(domain=[0, 23], nice=False),
              axis=alt.Axis(values=list(range(0, 24, 2)), format="d"))
    y = alt.Y("speed_mph:Q", title="Vitesse moyenne (mph)",
              scale=alt.Scale(zero=False))
    color = alt.Color(
        "day_type:N", title=None,
        scale=alt.Scale(domain=series, range=[BLUE, ORANGE]),
        legend=alt.Legend(orient="top", symbolType="stroke",
                          symbolStrokeWidth=2),
    )
    lines = alt.Chart(data).mark_line(
        strokeWidth=2, strokeCap="round", strokeJoin="round",
    ).encode(x=x, y=y, color=color)
    tooltip = [
        alt.Tooltip("hour:Q", title="Heure", format="d"),
        alt.Tooltip("Semaine:Q", title="Semaine (mph)", format=".1f"),
        alt.Tooltip("Week-end:Q", title="Week-end (mph)", format=".1f"),
    ]
    layers = [_crosshair(lines, data, x, "hour", tooltip,
                         pivot=("day_type", "speed_mph"))]
    wide = data.pivot(index="hour", columns="day_type", values="speed_mph")
    if set(series) <= set(wide.columns) and len(wide) > 2:
        # Écart entre les courbes moins leur pente (moyenne des variations avec
        # l'heure d'avant et celle d'après), jamais aux extrémités
        slopes = (wide.diff().abs() + wide.diff(-1).abs()) / 2
        score = ((wide["Semaine"] - wide["Week-end"]).abs()
                 - 2 * slopes[series].sum(axis=1, skipna=False))
        hour = int(score.dropna().idxmax())
        upper = max(series, key=lambda name: wide.loc[hour, name])
        for name in series:
            layers.append(alt.Chart(data).transform_filter(
                (alt.datum.hour == hour) & (alt.datum.day_type == name),
            ).mark_text(
                dy=-12 if name == upper else 18, fontSize=12,
                color=INK_SECONDARY,
            ).encode(x=x, y=y, text="day_type:N"))
    return alt.layer(*layers).properties(height=280)


def ranked_bars(data, category, value, title, value_format):
    """Barres horizontales classées, de la plus grande à la plus petite.

    La valeur est écrite au bout de chaque barre.

    Parameters
    ----------
    data : pandas.DataFrame
        Une ligne par catégorie.
    category : str
        La colonne des catégories (libellés uniques).
    value : str
        La colonne des valeurs.
    title : str
        Le titre de l'axe horizontal, qui nomme la mesure.
    value_format : str
        Format d3 de la valeur (étiquettes et info-bulle).

    Returns
    -------
    altair.LayerChart
        Les barres et leurs étiquettes.
    """
    # Place à droite de la plus grande barre pour son étiquette
    domain_max = float(data[value].max()) * 1.2 if len(data) else 1.0
    base = alt.Chart(data).encode(
        y=alt.Y(f"{category}:N", sort="-x", title=None,
                axis=alt.Axis(labelLimit=320)),
        x=alt.X(f"{value}:Q", title=title,
                scale=alt.Scale(domain=[0, domain_max], nice=False),
                axis=_compact_axis()),
    )
    bars = base.mark_bar(color=BLUE, size=BAR_SIZE - 4,
                         cornerRadiusEnd=4).encode(
        tooltip=[
            alt.Tooltip(f"{category}:N", title=" "),
            alt.Tooltip(f"{value}:Q", title=title, format=value_format),
        ])
    labels = base.mark_text(
        align="left", baseline="middle", dx=4, fontSize=12,
        color=INK_SECONDARY,
    ).encode(text=alt.Text(f"{value}:Q", format=value_format))
    return alt.layer(bars, labels).properties(
        height=max(ROW_HEIGHT * len(data), ROW_HEIGHT * 3))


def rejection_heatmap(data):
    """Carte de chaleur des rejets, par règle de validation et par mois.

    L'échelle de couleur est logarithmique, car les rejets vont de quelques
    lignes à plusieurs centaines de milliers selon la règle.

    Parameters
    ----------
    data : pandas.DataFrame
        Colonnes ``month_id`` (AAAAMM), ``rule`` (libellé de la règle) et
        ``rows_rejected``.

    Returns
    -------
    altair.Chart
        La carte de chaleur.
    """
    data, months = _with_months(data)
    rules = (data.groupby("rule")["rows_rejected"].sum()
             .sort_values(ascending=False).index.tolist())
    return alt.Chart(data).mark_rect(cornerRadius=2).encode(
        x=alt.X("month:N", sort=months, title=None,
                scale=alt.Scale(paddingInner=0.08),
                axis=alt.Axis(labelAngle=0, labelExpr=TWO_LINE_MONTH)),
        y=alt.Y("rule:N", sort=rules, title=None,
                scale=alt.Scale(paddingInner=0.08),
                axis=alt.Axis(labelLimit=320)),
        color=alt.Color(
            "rows_rejected:Q",
            title="Lignes rejetées (échelle logarithmique)",
            scale=alt.Scale(type="log", range=SEQUENTIAL),
            legend=alt.Legend(orient="top", format="~s",
                              gradientLength=280, titleLimit=400),
        ),
        tooltip=[
            alt.Tooltip("rule:N", title="Règle"),
            alt.Tooltip("month:N", title="Mois"),
            alt.Tooltip("rows_rejected:Q", title="Lignes rejetées",
                        format=",d"),
        ],
    ).properties(height=ROW_HEIGHT * max(len(rules), 3))
