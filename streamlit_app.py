"""
Streamlit wrapper for the US Macro Dashboard.

The dashboard itself is the static page docs/index.html, rebuilt twice a day
by GitHub Actions (.github/workflows/refresh.yml), which commits the new page
to the repository. Streamlit Community Cloud redeploys on every push, so this
app always serves the latest successful refresh. The file is read fresh on
every page load (no caching) so a redeploy is never masked by a stale cache.
"""
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(page_title="US Macro Dashboard for Personal Investors", page_icon="📈", layout="wide")

# Trim Streamlit's default padding so the embedded page uses the full width
st.markdown(
    "<style>.block-container{padding-top:1rem;padding-bottom:0;max-width:1280px}</style>",
    unsafe_allow_html=True,
)

html = (Path(__file__).parent / "docs" / "index.html").read_text(encoding="utf-8")
components.html(html, height=6000, scrolling=True)
