"""Palette, feuille de style et gabarit Plotly communs aux interfaces."""

from pathlib import Path

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

ASSETS = Path(__file__).resolve().parent / "assets"

TAXI = "#FFC72C"  # accent : réservé aux éléments importants
INK = "#171717"  # noir anthracite
PAPER = "#F7F6F2"  # blanc cassé
WHITE = "#FFFFFF"
G50 = "#EFEDE7"
G100 = "#E3E0D8"
G200 = "#D3D0C7"
G300 = "#B9B6AD"
G500 = "#8A877F"
G600 = "#5C5A55"
G700 = "#3A3936"
GREEN = "#1F7A4D"
RED = "#B42318"

# Du clair au foncé (crème, jaune, ambre, anthracite).
SEQUENTIAL = [
    [0.0, "#F7F6F2"],
    [0.18, "#FBE6A2"],
    [0.38, "#FFC72C"],
    [0.6, "#C98F0E"],
    [0.8, "#6B4A12"],
    [1.0, "#171717"],
]
# Pour fond sombre.
SEQUENTIAL_DARK = [
    [0.0, "#4A4740"],
    [0.45, "#B88A1C"],
    [0.75, "#FFC72C"],
    [1.0, "#FFF1C4"],
]

FONT = "Inter, system-ui, sans-serif"
DISPLAY = "'Space Grotesk', Inter, sans-serif"

CSS = """
<style>
/* ---------- structure ---------- */
.block-container {max-width: 1400px; padding: 2.2rem 2.8rem 4rem;}
header[data-testid="stHeader"] {background: transparent;}
[data-testid="stMainBlockContainer"] {padding-top: 2.2rem;}
.stApp [data-testid="stVerticalBlock"] {gap: 1rem;}
.ny-icon {display: inline-block; vertical-align: middle; flex: none;}

/* ---------- en-tête éditorial ---------- */
.ny-header {
  display: flex; justify-content: space-between; align-items: flex-end;
  gap: 2.5rem; padding-bottom: 1.25rem; margin-bottom: .35rem;
  border-bottom: 1px solid #171717;
}
.ny-eyebrow {
  display: flex; align-items: center; gap: .55rem; color: #8A877F;
  font: 600 .7rem/1 Inter, sans-serif; letter-spacing: .16em;
  text-transform: uppercase;
}
.ny-eyebrow .sq {width: 8px; height: 8px; background: #FFC72C;
  border-radius: 2px;}
.ny-title {
  font-family: 'Space Grotesk', Inter, sans-serif; font-weight: 700;
  font-size: 2.9rem; line-height: 1.02; letter-spacing: -.04em;
  color: #171717; margin: .55rem 0 .55rem;
}
.ny-lede {color: #5C5A55; font-size: 1rem; line-height: 1.55;
  max-width: 680px; margin: 0;}
.ny-meta {display: flex; gap: 1.75rem; flex-wrap: wrap;
  justify-content: flex-end;}
.ny-meta div {text-align: right; white-space: nowrap;}
.ny-meta span {display: block; color: #8A877F; font-size: .66rem;
  letter-spacing: .13em; text-transform: uppercase; font-weight: 600;
  margin-bottom: .3rem;}
.ny-meta b {font-family: 'Space Grotesk', Inter, sans-serif;
  font-weight: 600; font-size: .98rem; color: #171717;}

/* ---------- bandeau d'indicateurs ---------- */
.ny-kpis {
  margin-bottom: 1rem;
  display: grid; grid-template-columns: var(--cols);
  background: #FFFFFF; border: 1px solid #E3E0D8; border-radius: 16px;
  overflow: hidden;
}
.ny-kpi {padding: 1.15rem 1.35rem 1.2rem; border-left: 1px solid #EFEDE7;
  min-width: 0;}
.ny-kpi:first-child {border-left: none;}
.ny-kpi .lbl {display: flex; align-items: center; gap: .4rem;
  color: #8A877F; font-size: .68rem; font-weight: 600;
  letter-spacing: .12em; text-transform: uppercase;}
.ny-kpi .val {font-family: 'Space Grotesk', Inter, sans-serif;
  font-weight: 700; font-size: 1.85rem; letter-spacing: -.035em;
  color: #171717; margin-top: .5rem; line-height: 1.05;
  white-space: nowrap;}
.ny-kpi .val small {font-size: .9rem; font-weight: 500; color: #5C5A55;
  letter-spacing: 0; margin-left: .2rem;}
.ny-kpi .sub {font-size: .78rem; color: #8A877F; margin-top: .45rem;
  display: flex; align-items: center; gap: .3rem;}
.ny-kpi .sub.up {color: #1F7A4D;} .ny-kpi .sub.down {color: #B42318;}
.ny-kpi.hero {background: #171717;}
.ny-kpi.hero .lbl {color: #A8A59D;}
.ny-kpi.hero .val {color: #FFC72C; font-size: 2.5rem;}
.ny-kpi.hero .val small {color: #D3D0C7;}
.ny-kpi.hero .sub {color: #A8A59D;}
.ny-kpi.hero .sub.up {color: #7BD3A4;} .ny-kpi.hero .sub.down {color: #F3A39B;}

/* ---------- cartes ---------- */
[class*="st-key-card-"] {
  background: #FFFFFF; border: 1px solid #E3E0D8; border-radius: 16px;
  padding: 1.25rem 1.35rem 1.35rem;
}
[class*="st-key-card-dark"] {background: #171717; border-color: #171717;}
[class*="st-key-card-"] [data-testid="stVerticalBlock"] {gap: .75rem;}
.ny-ct {display: flex; justify-content: space-between; align-items: baseline;
  gap: 1rem;}
.ny-ct .t {font-family: 'Space Grotesk', Inter, sans-serif; font-weight: 600;
  font-size: 1.08rem; letter-spacing: -.015em; color: #171717;}
.ny-ct .s {color: #8A877F; font-size: .8rem; margin-top: .2rem;}
.ny-ct .tag {color: #8A877F; font-size: .66rem; font-weight: 600;
  letter-spacing: .12em; text-transform: uppercase; white-space: nowrap;}
.dark .ny-ct .t, [class*="st-key-card-dark"] .ny-ct .t {color: #F7F6F2;}
.ny-take,
[data-testid="stMarkdownContainer"] p.ny-take {color: #3A3936;
  font-size: .88rem; line-height: 1.55;
  margin: 0;}
.ny-take b {color: #171717;}
.ny-take mark, .ny-ins mark {background: linear-gradient(
  transparent 58%, #FFC72C 58%); color: inherit; padding: 0 .1em;}
.ny-sec {display: flex; align-items: center; gap: .6rem; margin: 1rem 0 .1rem;
  color: #171717; font-family: 'Space Grotesk', Inter, sans-serif;
  font-weight: 600; font-size: .8rem; letter-spacing: .14em;
  text-transform: uppercase;}
.ny-sec::after {content: ""; flex: 1; height: 1px; background: #D3D0C7;}

/* ---------- constats ---------- */
.ny-ins {padding: .95rem 0; border-top: 1px solid #EFEDE7;}
.ny-ins:first-of-type {border-top: none; padding-top: .2rem;}
.ny-ins .n {font-family: 'Space Grotesk', Inter, sans-serif; color: #8A877F;
  font-size: .75rem; font-weight: 600; letter-spacing: .08em;}
.ny-ins .h {font-family: 'Space Grotesk', Inter, sans-serif; font-weight: 700;
  font-size: 1.45rem; letter-spacing: -.03em; color: #171717;
  margin: .25rem 0 .2rem; line-height: 1.15;}
.ny-ins .b {color: #5C5A55; font-size: .85rem; line-height: 1.5;}

/* ---------- listes classées ---------- */
.ny-rank {display: grid; grid-template-columns: 1.6rem 1fr auto;
  align-items: center; column-gap: .6rem; row-gap: .15rem;
  padding: .5rem 0; border-top: 1px solid #EFEDE7; font-size: .86rem;}
.ny-rank:first-of-type {border-top: none;}
.ny-rank .i {font-family: 'Space Grotesk', Inter, sans-serif; color: #8A877F;
  font-size: .78rem;}
.ny-rank .z {color: #171717; font-weight: 500; overflow: hidden;
  text-overflow: ellipsis; white-space: nowrap;}
.ny-rank .z em {font-style: normal; color: #8A877F; font-weight: 400;}
.ny-rank .v {font-family: 'Space Grotesk', Inter, sans-serif;
  font-weight: 600; color: #171717; text-align: right;}
.ny-rank .bar {grid-column: 2 / 4; height: 4px; background: #EFEDE7;
  border-radius: 2px; overflow: hidden;}
.ny-rank .bar i {display: block; height: 100%; background: #171717;
  border-radius: 2px;}
.ny-rank.top .bar i {background: #FFC72C;}

/* ---------- pastilles et notes ---------- */
.ny-pill {display: inline-flex; align-items: center; gap: .35rem;
  border: 1px solid #D3D0C7; border-radius: 999px; padding: .2rem .65rem;
  font-size: .75rem; color: #3A3936; background: #FFFFFF;}
.ny-pill.dark {background: #262626; border-color: #3A3936; color: #E3E0D8;}
.ny-pill.ok {border-color: #B7DEC8; color: #1F7A4D; background: #F1FAF4;}
.ny-note {display: flex; gap: .6rem; align-items: flex-start;
  background: #FFFFFF; border: 1px solid #E3E0D8; border-radius: 12px;
  padding: .75rem .9rem; color: #3A3936; font-size: .84rem;
  line-height: 1.5;}

/* ---------- widgets ---------- */
[data-testid="stExpander"] details {border: none; border-top: 1px solid
  #EFEDE7; border-radius: 0; background: transparent;}
[data-testid="stExpander"] summary {padding: .55rem 0 .1rem; font-size: .8rem;
  color: #5C5A55;}
[data-testid="stExpander"] summary:hover {color: #171717;}
[data-testid="stWidgetLabel"] p {font-size: .78rem; font-weight: 600;
  color: #3A3936;}

/* ---------- barre latérale ---------- */
section[data-testid="stSidebar"] [data-testid="stNavSectionHeader"] {
  color: #8A877F; font-size: .64rem; font-weight: 600;
  letter-spacing: .16em; text-transform: uppercase;
}
section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"] {
  border-radius: 8px; margin: 1px 0;
}
section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"] span {
  color: #CFCCC4; font-size: .9rem;
}
section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"]:hover {
  background: #232323;
}
section[data-testid="stSidebar"]
  [data-testid="stSidebarNavLink"][aria-current="page"] {
  background: rgba(255, 199, 44, .1);
}
section[data-testid="stSidebar"]
  [data-testid="stSidebarNavLink"][aria-current="page"] span {
  color: #FFC72C; font-weight: 600;
}
section[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p {
  color: #9C998F; font-size: .74rem; font-weight: 500;}
section[data-testid="stSidebar"] [data-testid="stButtonGroup"] > div {
  flex-wrap: nowrap; width: 100%;}
section[data-testid="stSidebar"] [data-testid="stButtonGroup"] button {
  flex: 1 1 0; min-width: 0; white-space: nowrap;
  padding-left: .3rem; padding-right: .3rem;}
section[data-testid="stSidebar"] [data-testid="stButtonGroup"] button p {
  font-size: .82rem; overflow: visible;}
.ny-side-h {color: #8A877F; font-size: .64rem; font-weight: 600;
  letter-spacing: .16em; text-transform: uppercase; margin: .4rem 0 .2rem;
  display: flex; align-items: center; gap: .45rem;}
.ny-side-foot {color: #75726B; font-size: .74rem; line-height: 1.5;}
.ny-side-foot code {color: #CFCCC4; background: #232323;}
</style>
"""


def _template():
    """Gabarit Plotly de l'identité visuelle.

    Returns
    -------
    plotly.graph_objects.layout.Template
        Gabarit nommé ``nyc``.
    """
    axis = dict(
        showgrid=False,
        zeroline=False,
        ticks="",
        automargin=True,
        title=None,
        linecolor=G200,
        tickfont=dict(size=11, color=G600),
    )
    return go.layout.Template(
        layout=go.Layout(
            font=dict(family=FONT, size=12, color=G600),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            colorway=[INK, TAXI, G500, G300, G700],
            xaxis=axis,
            yaxis=dict(axis, showgrid=True, gridcolor=G50, showline=False),
            hoverlabel=dict(
                bgcolor=INK,
                bordercolor=INK,
                font=dict(family=FONT, size=12, color=PAPER),
            ),
            legend=dict(
                orientation="h",
                x=0,
                y=1.12,
                title=None,
                font=dict(size=11, color=G600),
            ),
            margin=dict(l=4, r=4, t=8, b=4),
            bargap=0.32,
            coloraxis=dict(
                colorbar=dict(
                    thickness=8,
                    outlinewidth=0,
                    tickfont=dict(size=10, color=G600),
                    title=dict(font=dict(size=11, color=G600)),
                )
            ),
        )
    )


def setup(page_title, layout="wide"):
    """Configure la page, injecte le style et active le gabarit Plotly.

    Parameters
    ----------
    page_title : str
        Titre de l'onglet du navigateur.
    layout : str, optional
        Mise en page Streamlit.
    """
    st.set_page_config(
        page_title=page_title,
        page_icon=str(ASSETS / "mark.svg"),
        layout=layout,
        initial_sidebar_state="expanded",
    )
    pio.templates["nyc"] = _template()
    pio.templates.default = "nyc"
    st.markdown(CSS, unsafe_allow_html=True)
    st.logo(
        str(ASSETS / "logo.svg"),
        size="large",
        icon_image=str(ASSETS / "mark.svg"),
    )
