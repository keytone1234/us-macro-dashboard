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

st.set_page_config(
    page_title="US Macro Dashboard for Personal Investors",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Edge-to-edge: remove Streamlit's header, padding and max-width so the
# embedded page fills the whole browser window (no side bars).
st.markdown(
    """
    <style>
      header[data-testid="stHeader"], [data-testid="stToolbar"], footer { display: none !important; }
      .stApp { background: #f9f9f7; }
      .block-container, [data-testid="stMainBlockContainer"] {
        padding: 0 !important; max-width: 100% !important;
      }
      [data-testid="stVerticalBlock"] { gap: 0 !important; }
      /* The dashboard frame is exactly one screen tall and scrolls internally,
         so the section icons, "Back to top" and the sticky time-range bar work. */
      iframe { display: block; border: 0; width: 100%; height: 100vh !important; }
      html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] { overflow: hidden !important; }
    </style>
    """,
    unsafe_allow_html=True,
)

html = (Path(__file__).parent / "docs" / "index.html").read_text(encoding="utf-8")
components.html(html, height=900, scrolling=True)
