"""Plotly figures of the dashboard.

Colors: one series is always drawn in blue; magnitudes (map, heatmap) use a single-hue blue
ramp, light to dark. Categories are never told apart by color alone: they are on an axis or
labelled. Gridlines and axes are light hairlines.
"""

import plotly.express as px
import plotly.graph_objects as go

BLUE = "#257de0"
TEXT = "#191919"
TEXT_SECONDARY = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
# Sequential ramp (light = few, dark = many)
BLUES = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
FONT = 'system-ui, -apple-system, "Segoe UI", sans-serif'

# View of the five boroughs on the map
NYC_CENTER = {"lat": 40.70, "lon": -73.94}


def style(fig, title=None, height=360, left=72):
    """Apply the common look: white surface, hairline grid, no chart junk.

    Parameters
    ----------
    fig : plotly.graph_objects.Figure
        Figure to style (changed in place).
    title : str, optional
        Title shown above the plot.
    height : int, optional
        Height in pixels, axis labels included.
    left : int, optional
        Left margin in pixels, wide enough for the labels of the y axis.

    Returns
    -------
    plotly.graph_objects.Figure
        The same figure.
    """
    fig.update_layout(
        title={"text": title, "font": {"size": 15, "color": TEXT}} if title else None,
        height=height,
        margin={"l": left, "r": 16, "t": 44 if title else 12, "b": 48},
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        font={"family": FONT, "color": TEXT_SECONDARY, "size": 12},
        hoverlabel={"bgcolor": "#ffffff", "font": {"color": TEXT, "family": FONT}},
        showlegend=False,
        barcornerradius=4,
        bargap=0.25,
    )
    fig.update_xaxes(showgrid=False, linecolor=AXIS, ticks="", zeroline=False, automargin=True,
                     title_font={"color": TEXT_SECONDARY})
    fig.update_yaxes(gridcolor=GRID, linecolor=AXIS, zeroline=False, automargin=True,
                     title_font={"color": TEXT_SECONDARY})
    return fig


def line(frame, x, y, title, y_title, hover_format=",.0f", height=320):
    """One-series line chart with a hover on each point.

    Parameters
    ----------
    frame : pandas.DataFrame
        Data.
    x, y : str
        Columns on the axes.
    title : str
        Chart title.
    y_title : str
        Title of the y axis (with its unit).
    hover_format : str, optional
        d3 format of the value in the tooltip.
    height : int, optional
        Height in pixels.

    Returns
    -------
    plotly.graph_objects.Figure
        The chart.
    """
    fig = go.Figure(go.Scatter(
        x=frame[x], y=frame[y], mode="lines", line={"color": BLUE, "width": 2},
        hovertemplate=f"%{{x}}<br><b>%{{y:{hover_format}}}</b><extra></extra>"))
    fig.update_layout(hovermode="x")
    fig.update_yaxes(title_text=y_title, rangemode="tozero")
    return style(fig, title, height, left=80)


def bars(frame, category, value, title, value_title, horizontal=False,
         value_format=",.0f", height=320):
    """One-series bar chart, values on a single axis.

    Parameters
    ----------
    frame : pandas.DataFrame
        Data, already in the display order.
    category : str
        Column of the categories.
    value : str
        Column of the values.
    title : str
        Chart title.
    value_title : str
        Title of the value axis (with its unit).
    horizontal : bool, optional
        Horizontal bars (for long category names); the first row is drawn on top.
    value_format : str, optional
        d3 format of the value in the tooltip.
    height : int, optional
        Height in pixels.

    Returns
    -------
    plotly.graph_objects.Figure
        The chart.
    """
    hover = f"%{{{'y' if horizontal else 'x'}}}<br><b>%{{{'x' if horizontal else 'y'}" \
            f":{value_format}}}</b><extra></extra>"
    if horizontal:
        trace = go.Bar(y=frame[category], x=frame[value], orientation="h",
                       marker_color=BLUE, hovertemplate=hover)
    else:
        trace = go.Bar(x=frame[category], y=frame[value], marker_color=BLUE,
                       hovertemplate=hover)
    fig = go.Figure(trace)
    if horizontal:
        fig.update_yaxes(autorange="reversed", showgrid=False, type="category")
        fig.update_xaxes(title_text=value_title, showgrid=True, gridcolor=GRID)
    else:
        fig.update_xaxes(type="category")
        fig.update_yaxes(title_text=value_title)
    return style(fig, title, height, left=230 if horizontal else 80)


def zone_map(frame, outlines, value, value_title, value_format=",.0f"):
    """Choropleth of the taxi zones.

    Parameters
    ----------
    frame : pandas.DataFrame
        One row per zone: ``location_id``, ``zone_name``, ``borough_name`` and ``value``.
    outlines : dict
        GeoJSON of the zones (``zone_id`` in the properties of each feature).
    value : str
        Column that colors the zones.
    value_title : str
        Title of the color scale (with its unit).
    value_format : str, optional
        d3 format of the value in the tooltip.

    Returns
    -------
    plotly.graph_objects.Figure
        The map; zones without data stay uncolored.
    """
    fig = px.choropleth_map(
        frame, geojson=outlines, locations="location_id",
        featureidkey="properties.zone_id", color=value,
        color_continuous_scale=BLUES, map_style="carto-positron",
        center=NYC_CENTER, zoom=9.4, opacity=0.85,
        custom_data=["zone_name", "borough_name", value])
    fig.update_traces(
        marker_line_width=0.5, marker_line_color="#ffffff",
        hovertemplate=(f"<b>%{{customdata[0]}}</b><br>%{{customdata[1]}}<br>"
                       f"{value_title}: %{{customdata[2]:{value_format}}}<extra></extra>"))
    fig.update_layout(coloraxis_colorbar={"title": {"text": value_title}, "thickness": 12})
    style(fig, None, 560)
    fig.update_layout(margin={"l": 0, "r": 0, "t": 0, "b": 0})
    return fig


def heatmap(grid, value, title, value_title, value_format=",.0f"):
    """Day of the week x hour heatmap.

    Parameters
    ----------
    grid : pandas.DataFrame
        Result of ``metrics.hourly_grid``.
    value : str
        Column that colors the cells.
    title : str
        Chart title.
    value_title : str
        Title of the color scale (with its unit).
    value_format : str, optional
        d3 format of the value in the tooltip.

    Returns
    -------
    plotly.graph_objects.Figure
        The heatmap, Monday on top.
    """
    table = grid.pivot(index="day_name", columns="hour", values=value)
    days = grid.sort_values("day_of_week")["day_name"].unique()
    table = table.loc[days]
    fig = go.Figure(go.Heatmap(
        z=table.to_numpy(), x=[f"{hour}h" for hour in table.columns], y=list(table.index),
        colorscale=BLUES, xgap=2, ygap=2,
        colorbar={"title": {"text": value_title}, "thickness": 12},
        hovertemplate=f"%{{y}} %{{x}}<br><b>%{{z:{value_format}}}</b><extra></extra>"))
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(showline=False)
    return style(fig, title, 340, left=96)
