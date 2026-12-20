"""Scheda Grafici."""
from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

import history
from metrics import WEEKDAYS_IT


def render(channel: dict, df: pd.DataFrame) -> None:
    _growth(channel)
    _views_and_formats(df)
    _days_and_hours(df)


def _growth(channel: dict) -> None:
    series = history.channel_series(channel["id"])
    if len(series) >= 2:
        st.markdown("**Crescita del canale** (dallo storico giornaliero)")
        g1, g2 = st.columns(2)
        g1.altair_chart(alt.Chart(series).mark_line(point=True).encode(
            x=alt.X("day:T", title=None), y=alt.Y("subscribers:Q", title="Iscritti", scale=alt.Scale(zero=False)),
            tooltip=[alt.Tooltip("day:T", title="Giorno", format="%d/%m"), alt.Tooltip("subscribers", title="Iscritti", format=",")],
        ).properties(height=220), width="stretch")
        g2.altair_chart(alt.Chart(series).mark_line(point=True).encode(
            x=alt.X("day:T", title=None), y=alt.Y("total_views:Q", title="Visualizzazioni totali", scale=alt.Scale(zero=False)),
            tooltip=[alt.Tooltip("day:T", title="Giorno", format="%d/%m"), alt.Tooltip("total_views", title="Visualizzazioni", format=",")],
        ).properties(height=220), width="stretch")


def _views_and_formats(df: pd.DataFrame) -> None:
    plot = df[["nice_title", "views", "engagement_rate", "format", "score"]].copy()
    plot["views"] = plot["views"].clip(lower=1)
    plot["data"] = df["published_at"].dt.tz_convert("Europe/Rome").dt.tz_localize(None)
    a, b = st.columns(2)
    with a:
        st.markdown("**Visualizzazioni nel tempo**")
        st.altair_chart(alt.Chart(plot).mark_circle(size=70, opacity=0.75).encode(
            x=alt.X("data:T", title=None),
            y=alt.Y("views:Q", title="Visualizzazioni", scale=alt.Scale(type="log")),
            color=alt.Color("format:N", title="Formato", legend=alt.Legend(orient="bottom", columns=2)),
            tooltip=[alt.Tooltip("nice_title", title="Titolo"), alt.Tooltip("views", title="Visualizzazioni", format=","),
                     alt.Tooltip("score", title="Rispetto al solito", format=".1f"),
                     alt.Tooltip("data:T", title="Data", format="%d/%m/%Y")],
        ).properties(height=340), width="stretch")
    with b:
        st.markdown("**Interazione per formato** (valore tipico, %)")
        st.altair_chart(alt.Chart(df).mark_bar().encode(
            x=alt.X("median(engagement_rate):Q", title="Interazione %"),
            y=alt.Y("format:N", title=None, sort="-x"),
            tooltip=[alt.Tooltip("format", title="Formato"), alt.Tooltip("count()", title="Video")],
        ).properties(height=340), width="stretch")


def _days_and_hours(df: pd.DataFrame) -> None:
    """Giorni e orari sul punteggio "rispetto al solito": così Short e video normali non si mescolano."""
    sc = df[df["mature"] & df["score"].notna()]
    rule = alt.Chart(pd.DataFrame({"y": [1]})).mark_rule(strokeDash=[4, 4], opacity=0.6).encode(y="y:Q")
    c, d = st.columns(2)
    with c:
        st.markdown("**Rendimento per giorno di uscita** (1 = il solito)")
        st.altair_chart(alt.Chart(sc).mark_bar().encode(
            x=alt.X("weekday:N", sort=WEEKDAYS_IT, title=None),
            y=alt.Y("median(score):Q", title="Rispetto al solito"),
            tooltip=[alt.Tooltip("weekday", title="Giorno"), alt.Tooltip("median(score):Q", title="Rispetto al solito", format=".2f"),
                     alt.Tooltip("count()", title="Video")],
        ) + rule, width="stretch")
    with d:
        st.markdown("**Rendimento per ora di uscita** (ora italiana, 1 = il solito)")
        st.altair_chart(alt.Chart(sc).mark_bar().encode(
            x=alt.X("hour:O", title="Ora"),
            y=alt.Y("median(score):Q", title="Rispetto al solito"),
            tooltip=[alt.Tooltip("hour", title="Ora"), alt.Tooltip("median(score):Q", title="Rispetto al solito", format=".2f"),
                     alt.Tooltip("count()", title="Video")],
        ) + rule, width="stretch")
    st.caption("Barre con pochi video sono poco indicative: le conclusioni affidabili sono nella scheda Strategia.")
