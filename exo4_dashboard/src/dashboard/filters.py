"""Accès au Data Warehouse (avec cache) et filtres globaux des pages BI."""

from dataclasses import dataclass

import streamlit as st

import queries
from nyc_ui import raw
from nyc_ui.icons import icon

MONTHS_FR = [
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
]
DAY_TYPES = {"Tous": None, "Semaine": "semaine", "Week-end": "week-end"}
ALL_PERIOD = "Toute la période"


@st.cache_resource
def engine():
    """Connexion partagée au Data Warehouse.

    Returns
    -------
    sqlalchemy.engine.Engine
        Moteur SQLAlchemy.
    """
    return queries.get_engine()


@st.cache_data(ttl=600, show_spinner=False)
def load(name, d_from, d_to, borough=None, day_type=None):
    """Exécute une requête analytique, mise en cache 10 minutes.

    Parameters
    ----------
    name : str
        Clé de ``queries.QUERIES``.
    d_from, d_to : int
        Période (clés AAAAMMJJ).
    borough : str, optional
        Arrondissement de départ.
    day_type : str, optional
        ``"semaine"``, ``"week-end"`` ou None.

    Returns
    -------
    pandas.DataFrame
        Résultat de la requête.
    """
    return queries.run(engine(), name, d_from, d_to, borough, day_type)


@st.cache_data(ttl=600, show_spinner=False)
def quality(name):
    """Requête de contrôle du Data Warehouse, mise en cache 10 minutes.

    Parameters
    ----------
    name : str
        Clé de ``queries.QUALITY_SQL``.

    Returns
    -------
    pandas.DataFrame
        Résultat de la requête.
    """
    return queries.quality(engine(), name)


@st.cache_data(ttl=600, show_spinner=False)
def months():
    """Mois présents dans la table de faits.

    Returns
    -------
    pandas.DataFrame
        Colonnes ``year``, ``month``, ``d_from`` et ``d_to``.
    """
    return queries.months(engine())


@st.cache_data(ttl=600, show_spinner=False)
def boroughs():
    """Arrondissements proposés dans les filtres.

    Returns
    -------
    list of str
        Noms des arrondissements.
    """
    return queries.boroughs(engine())


def month_label(year, month):
    """Libellé français d'un mois.

    Parameters
    ----------
    year, month : int
        Année et mois.

    Returns
    -------
    str
        Ex. ``Février 2025``.
    """
    return f"{MONTHS_FR[month - 1].capitalize()} {year}"


@dataclass(frozen=True)
class Filters:
    """Filtres globaux sélectionnés dans la barre latérale."""

    d_from: int
    d_to: int
    borough: str | None
    day_type: str | None
    period: str
    prev: tuple | None
    prev_label: str | None

    @property
    def args(self):
        """Arguments communs des requêtes analytiques.

        Returns
        -------
        tuple
            ``(d_from, d_to, borough, day_type)``.
        """
        return (self.d_from, self.d_to, self.borough, self.day_type)

    def meta(self):
        """Rappel des filtres pour l'en-tête des pages.

        Returns
        -------
        list of tuple
            Paires ``(libellé, valeur)``.
        """
        days = {None: "Tous", "semaine": "Semaine", "week-end": "Week-end"}
        return [
            ("Période", self.period),
            ("Départ", self.borough or "Tous arrondissements"),
            ("Jours", days[self.day_type]),
        ]


def sidebar_filters():
    """Affiche les filtres globaux et mémorise la sélection.

    Returns
    -------
    Filters
        La sélection courante.
    """
    m = months()
    labels = {ALL_PERIOD: (int(m.d_from.min()), int(m.d_to.max()))}
    previous = {ALL_PERIOD: (None, None)}
    last = (None, None)
    for r in m.itertuples():
        name = month_label(r.year, r.month)
        labels[name] = (int(r.d_from), int(r.d_to))
        previous[name] = last
        last = ((int(r.d_from), int(r.d_to)), name)

    with st.sidebar:
        raw(f'<div class="ny-side-h">{icon("filter", 12)}Filtres</div>')
        period = st.selectbox("Période", list(labels), key="flt_period")
        borough = st.selectbox(
            "Arrondissement de départ",
            ["Tous"] + boroughs(),
            key="flt_borough",
        )
        days = st.selectbox(
            "Jours",
            list(DAY_TYPES),
            key="flt_days",
        )
        raw(
            '<div class="ny-side-foot">Source : Data Warehouse '
            "<code>nyc_dwh</code>, table <code>fact_trip</code> et ses "
            "8 dimensions. Requêtes mises en cache 10 min.</div>"
        )

    prev, prev_label = previous[period]
    d_from, d_to = labels[period]
    return Filters(
        d_from=d_from,
        d_to=d_to,
        borough=None if borough == "Tous" else borough,
        day_type=DAY_TYPES.get(days or "Tous"),
        period=period,
        prev=prev,
        prev_label=prev_label,
    )
