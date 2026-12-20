"""Tests de la mise en forme à la française."""
from dashboard.formatting import (day_label, format_compact, format_number,
                                  month_label)

NNBSP = " "
NBSP = " "


def test_format_number_groups_thousands_with_a_thin_space():
    assert format_number(4293891) == f"4{NNBSP}293{NNBSP}891"


def test_format_number_uses_a_decimal_comma():
    assert format_number(27.149, 2) == "27,15"
    assert format_number(1234.5, 1) == f"1{NNBSP}234,5"


def test_format_compact_abbreviates_large_numbers():
    assert format_compact(45176992) == f"45,2{NBSP}M"
    assert format_compact(1.3e9) == f"1,3{NBSP}Md"
    assert format_compact(317400) == f"317,4{NBSP}k"
    assert format_compact(950) == "950"


def test_month_and_day_labels():
    assert month_label(202610) == "oct. 2026"
    assert month_label(202512) == "déc. 2025"
    assert day_label(1) == "lun."
    assert day_label(7) == "dim."
