"""HTML building blocks: formatting, deltas and escaping."""

from dashboard import components as ui
from dashboard.theme import stylesheet


def test_compact():
    assert ui.compact(None) == "–"
    assert ui.compact(950) == "950"
    assert ui.compact(12_345) == "12.3 k"
    assert ui.compact(116_500_000, "$") == "$116.5 M"


def test_change_relative_and_in_points():
    rise = ui.change(110, 100)
    assert (rise.text, rise.arrow, rise.tone) == ("10.0%", "▲", "up")
    fall = ui.change(18.0, 19.5, points=True)
    assert (fall.text, fall.arrow, fall.tone) == ("1.5 pt", "▼", "down")


def test_change_neutral_flat_and_undefined():
    assert ui.change(26, 25, neutral=True).tone == "flat"
    assert ui.change(26, 25, neutral=True).arrow == "▲"      #direction still shown
    flat = ui.change(100.01, 100)
    assert (flat.text, flat.arrow, flat.tone) == ("±0.0%", "", "flat")
    assert ui.change(5, 0) is None and ui.change(None, 5) is None


def test_kpi_cards_escape_text_and_show_deltas():
    html = ui.kpi_cards([ui.Kpi("Trips <b>", "2.8 M", ui.change(110, 100), 'say "hi"')],
                        note="vs prev.", columns=3)
    assert "Trips &lt;b&gt;" in html and "<b>" not in html
    assert 'title="say &quot;hi&quot;"' in html
    assert 'class="kpi-delta up"' in html and "▲ 10.0%" in html
    assert "--kpi-columns: 3" in html


def test_fact_tiles_and_definitions():
    tiles = ui.fact_tiles([("43%", "short trips"), ("25%", "long <trips>")], height=280)
    assert tiles.count('class="fact"') == 2 and "height: 280px" in tiles
    assert "long &lt;trips&gt;" in tiles
    table = ui.definitions([("Card tip", "<code>tip / fare</code>")])
    assert "<td>Card tip</td>" in table and "<code>tip / fare</code>" in table


def test_stylesheet_exposes_the_palette():
    css = stylesheet()
    assert css.startswith("<style>") and "--turquoise: #13b5a6;" in css
    assert ".kpi" in css
