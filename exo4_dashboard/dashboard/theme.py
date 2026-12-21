"""Colours shared by the page CSS and the charts (keep .streamlit/config.toml in step)."""

from __future__ import annotations

from pathlib import Path

PAGE = "#0b0b12"          #page background
CARD = "#13131c"          #cards
RAISED = "#1b1b27"        #inputs, tooltips
LINE = "#262636"          #borders and gridlines
TEXT = "#ececf3"
MUTED = "#9b9bb0"
PURPLE = "#8b5cf6"        #interface accent
TURQUOISE = "#13b5a6"     #data (every single-series chart)
UP = "#34d399"            #KPI rise
DOWN = "#f87171"          #KPI fall

#Heatmaps: one hue, dark to bright.
SEQUENTIAL = ["#16202b", "#123a3d", "#0f5551", "#0d7066",
              "#0f8c7f", "#13a898", "#3cc4b4", "#8ee3d7"]

FONT = '"Source Sans", "Source Sans Pro", sans-serif'   #Streamlit's own font

_STYLE_FILE = Path(__file__).with_name("style.css")


def stylesheet() -> str:
    """style.css with the palette above as CSS variables."""
    variables = {"page": PAGE, "card": CARD, "raised": RAISED, "line": LINE, "text": TEXT,
                 "muted": MUTED, "purple": PURPLE, "turquoise": TURQUOISE, "up": UP,
                 "down": DOWN}
    root = " ".join(f"--{name}: {value};" for name, value in variables.items())
    return f"<style>:root {{ {root} }}\n{_STYLE_FILE.read_text()}</style>"
