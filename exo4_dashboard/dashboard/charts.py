"""Plotly figures of the dashboard (dark theme, turquoise for the data)."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from dashboard.theme import CARD, FONT, LINE, MUTED, RAISED, SEQUENTIAL, TEXT, TURQUOISE

TRANSPARENT = "rgba(0,0,0,0)"
AREA = "rgba(19,181,166,0.12)"          #turquoise at 12 %, under the daily trend
COLORSCALE = [[i / (len(SEQUENTIAL) - 1), color] for i, color in enumerate(SEQUENTIAL)]
MAX_LABEL = 30

CONFIG = {"displaylogo": False,
          "modeBarButtonsToRemove": ["select2d", "lasso2d", "autoScale2d",
                                     "zoomIn2d", "zoomOut2d", "toggleSpikelines"]}


def _short(label) -> str:
    label = str(label)
    return label if len(label) <= MAX_LABEL else label[:MAX_LABEL - 1] + "…"


def _label_width(labels) -> int:
    return 16 + 7 * max((len(_short(label)) for label in labels), default=0)


def _style(fig: go.Figure, height: int, margin: dict | None = None, **layout) -> go.Figure:
    """Shared look; explicit margins because Streamlit's plotly.js may not grow them."""
    fig.update_layout(
        template="plotly_dark",
        height=height,
        margin=dict(l=56, r=16, t=8, b=40) | (margin or {}),
        paper_bgcolor=TRANSPARENT,
        plot_bgcolor=TRANSPARENT,
        font=dict(family=FONT, size=13, color=TEXT),
        hoverlabel=dict(bgcolor=RAISED, bordercolor=LINE, font=dict(family=FONT, color=TEXT)),
        modebar=dict(bgcolor=TRANSPARENT, color=MUTED, activecolor=TEXT),
        showlegend=False,
        barcornerradius=4,
        **layout,
    )
    axis = dict(gridcolor=LINE, linecolor=LINE, zeroline=False, automargin=True,
                tickfont=dict(color=MUTED), title_font=dict(color=MUTED, size=12))
    fig.update_xaxes(**axis)
    fig.update_yaxes(**axis)
    return fig


def trend(daily: pd.DataFrame, column: str, label: str, value_format: str,
          height: int = 300) -> go.Figure:
    fig = go.Figure(go.Scatter(
        x=daily["day"], y=daily[column], mode="lines",
        line=dict(color=TURQUOISE, width=2), fill="tozeroy", fillcolor=AREA,
        hovertemplate=f"%{{x|%a %d %b %Y}}<br>{label}: %{{y:{value_format}}}<extra></extra>",
    ))
    fig.update_yaxes(tickformat=value_format, rangemode="tozero")
    fig.update_xaxes(showgrid=False, showspikes=True, spikecolor=MUTED, spikethickness=1,
                     spikedash="solid", spikemode="across")
    return _style(fig, height, margin=dict(b=32), hovermode="x")


def weekday_hour_heatmap(averages: pd.DataFrame, height: int = 300) -> go.Figure:
    fig = go.Figure(go.Heatmap(
        z=averages.to_numpy(), x=[f"{h:02d}h" for h in averages.columns], y=averages.index,
        colorscale=COLORSCALE, xgap=3, ygap=3,
        colorbar=dict(title=dict(text="Avg trips", font=dict(color=MUTED, size=12)),
                      thickness=10, outlinewidth=0, tickfont=dict(color=MUTED),
                      tickformat=",.0f"),
        hovertemplate="%{y} %{x}<br>%{z:,.0f} trips on average<extra></extra>",
    ))
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(showgrid=False, dtick=2)
    return _style(fig, height, margin=dict(l=44, b=28))


def hourly_line(profile: pd.DataFrame, column: str, label: str, value_format: str,
                height: int = 260) -> go.Figure:
    fig = go.Figure(go.Scatter(
        x=profile["hour"], y=profile[column], mode="lines+markers",
        line=dict(color=TURQUOISE, width=2),
        marker=dict(size=8, color=TURQUOISE, line=dict(color=CARD, width=2)),
        hovertemplate=f"%{{x:02d}}h<br>{label}: %{{y:{value_format}}}<extra></extra>",
    ))
    fig.update_xaxes(title_text="Pickup hour", tickvals=list(range(0, 24, 3)),
                     ticktext=[f"{h:02d}h" for h in range(0, 24, 3)], showgrid=False)
    fig.update_yaxes(title_text=label, tickformat=value_format, rangemode="tozero")
    return _style(fig, height, margin=dict(b=48), hovermode="x")


def bars_height(bars: int) -> int:
    """Height of ranked_bars, so the cards of one row can be sized alike."""
    return 70 + 30 * bars


def ranked_bars(frame: pd.DataFrame, label: str, value: str, value_label: str,
                value_format: str, value_suffix: str = "", show_values: bool = True,
                height: int | None = None, customdata: list[str] | None = None,
                extra_hover: str = "") -> go.Figure:
    """Horizontal bars, largest on top; extra_hover uses customdata[1:] (0 is the label)."""
    fig = go.Figure(go.Bar(
        x=frame[value], y=[_short(name) for name in frame[label]], orientation="h",
        marker=dict(color=TURQUOISE, line=dict(width=0)),
        customdata=frame[[label] + (customdata or [])],
        text=frame[value] if show_values else None,
        texttemplate=f"%{{x:{value_format}}}{value_suffix}" if show_values else None,
        textposition="outside", cliponaxis=False,
        textfont=dict(color=MUTED),
        hovertemplate=(f"%{{customdata[0]}}<br>{value_label}: %{{x:{value_format}}}{value_suffix}"
                       f"{extra_hover}<extra></extra>"),
    ))
    fig.update_yaxes(autorange="reversed", showgrid=False, ticksuffix="  ")
    fig.update_xaxes(title_text=value_label, tickformat=value_format, ticksuffix=value_suffix,
                     rangemode="tozero", nticks=5)
    return _style(fig, height or bars_height(len(frame)), bargap=0.3,
                  margin=dict(l=_label_width(frame[label]), r=64, b=44))


def flows_heatmap(flows: pd.DataFrame, height: int | None = None) -> go.Figure:
    values = flows.to_numpy()
    text = [[f"{v:.1f}%" if v >= 0.05 else "" for v in row] for row in values]
    fig = go.Figure(go.Heatmap(
        z=values, x=flows.columns, y=flows.index, colorscale=COLORSCALE,
        xgap=3, ygap=3, text=text, texttemplate="%{text}", showscale=False,
        hovertemplate="%{y} → %{x}<br>%{z:.2f}% of trips<extra></extra>",
    ))
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(showgrid=False, side="top")
    return _style(fig, height or 60 + 44 * len(flows),
                  margin=dict(l=_label_width(flows.index), t=32, b=8))


def histogram(dist: pd.DataFrame, x_label: str, height: int = 280) -> go.Figure:
    fig = go.Figure(go.Bar(
        x=dist["label"], y=dist["share"], customdata=dist["trips"],
        marker=dict(color=TURQUOISE, line=dict(width=0)),
        hovertemplate=(f"{x_label}: %{{x}}<br>%{{y:.1f}}% of trips"
                       "<br>%{customdata:,} trips<extra></extra>"),
    ))
    step = max(1, len(dist) // 10)       #at most ~10 tick labels
    fig.update_xaxes(title_text=x_label, type="category", showgrid=False, tickangle=0,
                     tickmode="array", tickvals=list(dist["label"])[::step])
    fig.update_yaxes(ticksuffix="%", rangemode="tozero")
    return _style(fig, height, bargap=0.15, margin=dict(b=52))
