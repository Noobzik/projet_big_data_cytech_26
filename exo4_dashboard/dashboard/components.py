"""HTML blocks of the page (top bar, KPI cards, card titles), styled by style.css."""

from __future__ import annotations

from dataclasses import dataclass
from html import escape

_MARK = '<span class="brand-icon">local_taxi</span>'    #Material Symbols icon (no SVG in st.html)


def compact(value: float | None, prefix: str = "") -> str:
    """12345678 -> '12.3 M'."""
    if value is None:
        return "–"
    for threshold, suffix in ((1e9, " B"), (1e6, " M"), (1e3, " k")):
        if abs(value) >= threshold:
            return f"{prefix}{value / threshold:.1f}{suffix}"
    return f"{prefix}{value:,.0f}"


@dataclass(frozen=True)
class Delta:
    text: str
    arrow: str
    tone: str       #"up", "down" or "flat"


def change(current: float | None, previous: float | None, points: bool = False,
           neutral: bool = False) -> Delta | None:
    """Change vs the previous period: in % (or points); neutral measures stay grey."""
    if current is None or not previous:
        return None
    value = current - previous if points else 100 * (current - previous) / previous
    unit = " pt" if points else "%"
    rounded = round(value, 1)
    if rounded == 0:
        return Delta(f"±0.0{unit}", "", "flat")
    arrow = "▲" if rounded > 0 else "▼"
    tone = "flat" if neutral else ("up" if rounded > 0 else "down")
    return Delta(f"{abs(rounded):.1f}{unit}", arrow, tone)


@dataclass(frozen=True)
class Kpi:
    label: str
    value: str
    delta: Delta | None = None
    help: str = ""


def brand(title: str, tagline: str, subtitle: str) -> str:
    return (f'<div class="brand"><div class="brand-mark">{_MARK}</div><div>'
            f'<div class="brand-title">{escape(title)} <span>· {escape(tagline)}</span></div>'
            f'<div class="brand-sub">{escape(subtitle)}</div></div></div>')


def source(text: str) -> str:
    return f'<div class="source"><span class="dot"></span>{escape(text)}</div>'


def kpi_cards(kpis: list[Kpi], note: str = "vs prev.", note_help: str = "",
              columns: int = 6) -> str:
    cards = []
    for kpi in kpis:
        delta = ""
        if kpi.delta is not None:
            delta = (f'<div class="kpi-delta {kpi.delta.tone}" title="{escape(note_help)}">'
                     f'{kpi.delta.arrow} {escape(kpi.delta.text)}'
                     f'<span class="note">{escape(note)}</span></div>')
        cards.append(f'<div class="kpi" title="{escape(kpi.help)}">'
                     f'<div class="kpi-label">{escape(kpi.label)}</div>'
                     f'<div class="kpi-value">{escape(kpi.value)}</div>{delta}</div>')
    return f'<div class="kpis" style="--kpi-columns: {columns}">{"".join(cards)}</div>'


def card_title(title: str, subtitle: str = "") -> str:
    """The subtitle may contain <b>: it is built by the app, never from user input."""
    sub = f'<div class="card-sub">{subtitle}</div>' if subtitle else ""
    return f'<div class="card-title">{escape(title)}</div>{sub}'


def fact_tiles(facts: list[tuple[str, str]], height: int) -> str:
    tiles = "".join(f'<div class="fact"><div class="fact-value"><span>{escape(value)}</span>'
                    f'</div><div class="fact-text">{escape(text)}</div></div>'
                    for value, text in facts)
    rows = (len(facts) + 1) // 2
    return (f'<div class="facts" style="height: {height}px; '
            f'grid-template-rows: repeat({rows}, 1fr)">{tiles}</div>')


def definitions(rows: list[tuple[str, str]]) -> str:
    body = "".join(f"<tr><td>{escape(name)}</td><td>{text}</td></tr>" for name, text in rows)
    return f'<table class="defs">{body}</table>'


def lineage(steps: list[str]) -> str:
    arrow = '<span class="arrow">→</span>'
    return ('<div class="lineage">'
            + arrow.join(f'<span class="step">{escape(step)}</span>' for step in steps)
            + "</div>")
