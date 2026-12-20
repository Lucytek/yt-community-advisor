"""Scheda Video: tabella di tutti i video analizzati."""
from __future__ import annotations

import pandas as pd
import streamlit as st

import history
from metrics import num


def render(channel: dict, df: pd.DataFrame, r: dict) -> None:
    growth = history.recent_growth(channel["id"])
    g24 = df["id"].map(growth.set_index("id")["views_24h"]) if len(growth) else pd.Series(index=df.index, dtype=float)
    if g24.notna().any():
        st.markdown("**🔥 In crescita adesso** (visualizzazioni nelle ultime 24 ore)")
        top = df.assign(g24=g24).dropna(subset=["g24"]).sort_values("g24", ascending=False).head(5)
        for v in top.itertuples():
            st.markdown(f"- {v.nice_title} — **+{num(v.g24)}** in 24 ore")
    show = pd.DataFrame({
        "Titolo": df["nice_title"], "Formato": df["format"],
        "Data": df["published_at"].dt.strftime("%d/%m/%Y"),
        "Visualizzazioni": df["views"], "A 7 giorni": df["views_7d"].round(), "Ultime 24 ore": g24.round(),
        "Like": df["likes"], "Commenti": df["comments"],
        "Interazione %": df["engagement_rate"], "Rispetto al solito": df["score"],
        "Link": "https://youtu.be/" + df["id"],
    })
    if show["A 7 giorni"].isna().all():
        show = show.drop(columns=["A 7 giorni"])
    if show["Ultime 24 ore"].isna().all():
        show = show.drop(columns=["Ultime 24 ore"])
    st.caption(f"**Rispetto al solito**: il video confrontato con {r['metodo']}. 2,0 = il doppio del solito. "
               "Le colonne «A 7 giorni» e «Ultime 24 ore» compaiono quando lo storico ha abbastanza dati.")
    st.dataframe(show, width="stretch", hide_index=True, column_config={
        "Interazione %": st.column_config.NumberColumn(format="%.2f"),
        "Rispetto al solito": st.column_config.ProgressColumn(format="%.1f×", min_value=0,
                                                              max_value=float(max(df["score"].max(), 2))),
        "Link": st.column_config.LinkColumn(display_text="apri"),
    })
