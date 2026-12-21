"""Configuration partagée pour les tests unitaires de dataviz_exercice4."""

from pathlib import Path
import sys

import pytest
import streamlit as st

DATAVIZ_DIR = Path(__file__).resolve().parent.parent
if str(DATAVIZ_DIR) not in sys.path:
    sys.path.insert(0, str(DATAVIZ_DIR))


@pytest.fixture(autouse=True)
def clear_streamlit_caches():
    """Vide les caches Streamlit avant et après chaque test pour garantir l'isolation."""
    st.cache_data.clear()
    st.cache_resource.clear()
    yield
    st.cache_data.clear()
    st.cache_resource.clear()