"""Colori e stile della pagina."""
from __future__ import annotations

import streamlit as st

GRADE_COLOR = {"A": "#2e9e5b", "B": "#7cb342", "C": "#f0a020", "D": "#d9534f", "?": "#8a8a8a"}
CSS = """
<style>
.grade-card {border:1px solid rgba(128,128,128,.25); border-radius:12px; padding:14px 16px; height:100%;}
.grade-area {font-size:.9rem; opacity:.8; font-weight:600;}
.grade-letter {font-size:2.2rem; font-weight:700; line-height:1.1;}
.grade-label {font-size:.9rem; font-weight:600;}
.grade-value {font-size:.95rem; margin-top:2px;}
.grade-note {font-size:.78rem; opacity:.7; margin-top:6px;}
.summary {font-size:1.15rem; padding:14px 18px; border-radius:12px; background:rgba(100,150,250,.10);}
.tag {display:inline-block; font-size:.72rem; padding:2px 8px; border-radius:20px;
      background:rgba(128,128,128,.18); margin-bottom:6px;}
.aff {display:inline-block; font-size:.68rem; padding:1px 7px; border-radius:20px; margin-left:4px;
      vertical-align:middle; white-space:nowrap;}
.aff-alta {background:rgba(46,158,91,.18); color:#2e9e5b;}
.aff-media {background:rgba(240,160,32,.18); color:#c98510;}
.aff-studio {background:rgba(100,150,250,.18); color:#4a7fe0;}
</style>"""


def apply_style() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def badge(aff: str | None) -> str:
    if aff == "studio":
        return '<span class="aff aff-studio">dati di YouTube Studio</span>'
    return f'<span class="aff aff-{aff}">affidabilità {aff}</span>' if aff else ""
