"""Composants HTML réutilisables et formatage à la française."""

import html

import streamlit as st

from nyc_ui.icons import icon

NNBSP = "\u202f"  # espace fine insécable (séparateur de milliers)


def num(x, digits=0):
    """Formate un nombre à la française.

    Parameters
    ----------
    x : float
        Valeur.
    digits : int, optional
        Nombre de décimales.

    Returns
    -------
    str
        Ex. ``6 717 780`` ou ``26,89``.
    """
    s = f"{x:,.{digits}f}"
    return s.replace(",", NNBSP).replace(".", ",")


def money(x, digits=2):
    """Montant en dollars, ex. ``26,89 $``.

    Parameters
    ----------
    x : float
        Montant.
    digits : int, optional
        Nombre de décimales.

    Returns
    -------
    str
        Montant formaté.
    """
    return f"{num(x, digits)}{NNBSP}$"


def pct(x, digits=1, sign=False):
    """Pourcentage, ex. ``22,8 %`` (``x`` est une proportion).

    Parameters
    ----------
    x : float
        Proportion (0.228 pour 22,8 %).
    digits : int, optional
        Nombre de décimales.
    sign : bool, optional
        Affiche le signe ``+`` pour les valeurs positives.

    Returns
    -------
    str
        Pourcentage formaté.
    """
    s = num(x * 100, digits)
    if sign and x > 0:
        s = "+" + s
    return s.replace("-", "−") + f"{NNBSP}%"


def esc(text):
    """Échappe un texte issu des données avant insertion en HTML.

    Parameters
    ----------
    text : object
        Texte à échapper.

    Returns
    -------
    str
        Texte sûr.
    """
    return html.escape(str(text))


def raw(markup):
    """Affiche un fragment HTML.

    Parameters
    ----------
    markup : str
        HTML à afficher.
    """
    st.markdown(markup, unsafe_allow_html=True)


def page_header(eyebrow, title, lede, meta=()):
    """En-tête éditorial d'une page.

    Parameters
    ----------
    eyebrow : str
        Surtitre (section du produit).
    title : str
        Titre de la page.
    lede : str
        Phrase d'introduction.
    meta : sequence of tuple, optional
        Paires ``(libellé, valeur)`` affichées à droite.
    """
    items = "".join(
        f"<div><span>{esc(k)}</span><b>{esc(v)}</b></div>" for k, v in meta
    )
    raw(
        '<div class="ny-header"><div>'
        f'<div class="ny-eyebrow"><i class="sq"></i>{esc(eyebrow)}</div>'
        f'<div class="ny-title">{esc(title)}</div>'
        f'<p class="ny-lede">{lede}</p></div>'
        f'<div class="ny-meta">{items}</div></div>'
    )


def kpi_strip(items, cols=None):
    """Bandeau d'indicateurs (le premier peut être mis en avant).

    Parameters
    ----------
    items : list of dict
        Clés : ``label``, ``value``, ``unit`` (optionnel), ``sub``
        (optionnel), ``trend`` (``"up"``, ``"down"`` ou None), ``hero``
        (bool, optionnel), ``icon`` (optionnel).
    cols : str, optional
        Valeur CSS ``grid-template-columns`` (par défaut colonnes égales).
    """
    cells = []
    for it in items:
        cls = "ny-kpi hero" if it.get("hero") else "ny-kpi"
        ico = icon(it["icon"], 13) if it.get("icon") else ""
        unit = f"<small>{esc(it['unit'])}</small>" if it.get("unit") else ""
        sub = ""
        if it.get("sub"):
            trend = it.get("trend") or ""
            arrow = ""
            if trend in ("up", "down"):
                arrow = icon("trend-" + trend, 13)
            sub = f'<div class="sub {trend}">{arrow}{it["sub"]}</div>'
        cells.append(
            f'<div class="{cls}"><div class="lbl">{ico}{esc(it["label"])}'
            f'</div><div class="val">{esc(it["value"])}{unit}</div>{sub}'
            "</div>"
        )
    grid = cols or f"repeat({len(items)}, minmax(0, 1fr))"
    raw(f'<div class="ny-kpis" style="--cols:{grid}">{"".join(cells)}</div>')


def card(key, dark=False):
    """Carte blanche (ou sombre) servant de conteneur.

    Parameters
    ----------
    key : str
        Identifiant unique dans la page.
    dark : bool, optional
        Carte anthracite.

    Returns
    -------
    streamlit.delta_generator.DeltaGenerator
        Conteneur à utiliser avec ``with``.
    """
    prefix = "card-dark-" if dark else "card-"
    return st.container(key=prefix + key)


def card_title(title, subtitle=None, tag=None):
    """Titre de carte, avec sous-titre et étiquette optionnels.

    Parameters
    ----------
    title : str
        Titre.
    subtitle : str, optional
        Précision sous le titre.
    tag : str, optional
        Étiquette alignée à droite (ex. source de la donnée).
    """
    sub = f'<div class="s">{subtitle}</div>' if subtitle else ""
    tag_html = f'<div class="tag">{esc(tag)}</div>' if tag else ""
    raw(
        f'<div class="ny-ct"><div><div class="t">{esc(title)}</div>{sub}'
        f"</div>{tag_html}</div>"
    )


def takeaway(text):
    """Conclusion analytique sous un graphique (HTML autorisé).

    Parameters
    ----------
    text : str
        Phrase de conclusion.
    """
    raw(f'<p class="ny-take">{text}</p>')


def section(title):
    """Intertitre de section avec filet.

    Parameters
    ----------
    title : str
        Libellé.
    """
    raw(f'<div class="ny-sec">{esc(title)}</div>')


def insights(items):
    """Liste de constats numérotés.

    Parameters
    ----------
    items : list of tuple
        Triplets ``(titre, chiffre, explication)`` ; HTML autorisé.
    """
    rows = "".join(
        f'<div class="ny-ins"><div class="n">{i:02d} · {t}</div>'
        f'<div class="h">{h}</div><div class="b">{b}</div></div>'
        for i, (t, h, b) in enumerate(items, 1)
    )
    raw(rows)


def ranking(rows, fmt, top=1):
    """Classement avec barres proportionnelles.

    Parameters
    ----------
    rows : list of tuple
        Paires ``(libellé HTML, valeur)`` triées par valeur décroissante.
    fmt : callable
        Formatage de la valeur.
    top : int, optional
        Nombre de premières lignes mises en avant (barre jaune).
    """
    vmax = max(v for _, v in rows) if rows else 1
    out = []
    for i, (label, v) in enumerate(rows, 1):
        cls = "ny-rank top" if i <= top else "ny-rank"
        out.append(
            f'<div class="{cls}"><span class="i">{i:02d}</span>'
            f'<span class="z">{label}</span><span class="v">{fmt(v)}</span>'
            f'<span class="bar"><i style="width:{100 * v / vmax:.1f}%"></i>'
            "</span></div>"
        )
    raw("".join(out))


def note(text, name="info"):
    """Encadré d'information discret.

    Parameters
    ----------
    text : str
        Texte (HTML autorisé).
    name : str, optional
        Icône.
    """
    raw(f'<div class="ny-note">{icon(name, 16)}<div>{text}</div></div>')


def chart(fig, height=None):
    """Affiche un graphique Plotly sans barre d'outils.

    Parameters
    ----------
    fig : plotly.graph_objects.Figure
        Graphique.
    height : int, optional
        Hauteur en pixels.
    """
    if height:
        fig.update_layout(height=height)
    st.plotly_chart(
        fig, width="stretch", theme=None,
        config={"displayModeBar": False},
    )


def data_table(df, label="Données détaillées"):
    """Tableau de données dans un bloc dépliable.

    Parameters
    ----------
    df : pandas.DataFrame
        Données affichées.
    label : str, optional
        Libellé du bloc.
    """
    with st.expander(label):
        st.dataframe(df, hide_index=True, width="stretch")
