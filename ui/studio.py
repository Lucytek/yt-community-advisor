"""Scheda Analytics: dati privati di YouTube Studio, solo per il canale collegato."""
from __future__ import annotations

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from analytics import mmss
from metrics import ilpct, short


def render(an: dict, df: pd.DataFrame) -> None:
    st.caption(f"Dati privati di YouTube Analytics dal {an['start']:%d/%m/%Y} al {an['end']:%d/%m/%Y} "
               "(gli ultimi 90 giorni; i numeri di ieri possono essere ancora parziali).")
    _cards(an["cards"])
    _retention(an["retention"])
    _drops(an)
    _traffic(an.get("traffic"))
    _videos(an, df)
    if an["errors"]:
        with st.expander("Dati non disponibili"):
            for e in an["errors"]:
                st.write(f"- {e}")


def _cards(cards: list[tuple]) -> None:
    for i in range(0, len(cards), 4):
        cols = st.columns(4)
        for col, (label, value, note) in zip(cols, cards[i:i + 4]):
            with col.container(border=True):
                st.metric(label, value)
                if note:
                    st.caption(note)


def _retention(ret: pd.DataFrame) -> None:
    if len(ret):
        st.markdown("#### Quanti spettatori restano")
        st.caption("Video normali recenti. «Rispetto a YouTube»: 0,5 = come i video di durata simile, "
                   "sopra 0,5 = meglio, sotto = peggio.")
        st.dataframe(pd.DataFrame({
            "Video": ret["nice_title"], "Dopo 30 secondi": ret["at_30s"] * 100, "A metà video": ret["at_half"] * 100,
            "Rispetto a YouTube (30 s)": ret["rel_30s"],
        }).sort_values("Dopo 30 secondi"), hide_index=True, width="stretch", column_config={
            "Dopo 30 secondi": st.column_config.ProgressColumn(format="%.0f%%", min_value=0, max_value=100),
            "A metà video": st.column_config.ProgressColumn(format="%.0f%%", min_value=0, max_value=100),
            "Rispetto a YouTube (30 s)": st.column_config.NumberColumn(format="%.2f"),
        })


def _drops(an: dict) -> None:
    """Dove se ne vanno gli spettatori: curva media, riepilogo e curva di un video a scelta."""
    drops = an.get("drops") or {}
    if not drops:
        return
    st.markdown("#### Dove perdi spettatori")
    avg = an.get("avg_start")
    if avg is not None and len(avg):
        st.caption(f"Curva media dei primi 60 secondi ({int(avg['video'].iloc[0])} video): quanti spettatori "
                   "restano, secondo per secondo.")
        st.altair_chart(alt.Chart(avg).mark_area(opacity=0.35, line=True).encode(
            x=alt.X("secondi:Q", title="Secondi dall'inizio"),
            y=alt.Y("spettatori:Q", title="Spettatori rimasti %", scale=alt.Scale(domain=[0, 100])),
            tooltip=[alt.Tooltip("secondi", title="Secondo"), alt.Tooltip("spettatori", title="Rimasti %", format=".0f")],
        ).properties(height=220), width="stretch")

    # Riepilogo: per ogni video il tratto peggiore, con il link che apre YouTube in quel punto
    rows = [{"Video": short(d["title"], 42), "Calo più forte": f"{mmss(d['drop']['start'])} → {mmss(d['drop']['end'])}",
             "Spettatori persi": d["drop"]["drop"] * 100,
             "Dopo 15 secondi": d["at"][15] * 100,
             "Guarda il punto": f"https://youtu.be/{vid}?t={int(d['drop']['start'])}"}
            for vid, d in drops.items()]
    st.dataframe(pd.DataFrame(rows).sort_values("Spettatori persi", ascending=False), hide_index=True,
                 width="stretch", column_config={
                     "Spettatori persi": st.column_config.ProgressColumn(format="%.0f%%", min_value=0, max_value=100),
                     "Dopo 15 secondi": st.column_config.ProgressColumn(format="%.0f%%", min_value=0, max_value=100),
                     "Guarda il punto": st.column_config.LinkColumn(display_text="apri al secondo ▶"),
                 })
    _drop_curve(drops)


def _drop_curve(drops: dict[str, dict]) -> None:
    order = sorted(drops, key=lambda k: -drops[k]["drop"]["drop"])
    pick = st.selectbox("Curva di un video", order, format_func=lambda k: drops[k]["title"])
    d = drops[pick]
    band = pd.DataFrame([{"da": d["drop"]["start"], "a": max(d["drop"]["end"], d["drop"]["start"] + 1)}])
    curve = alt.Chart(d["curve"]).mark_line().encode(
        x=alt.X("secondi:Q", title="Secondi dall'inizio"),
        y=alt.Y("spettatori:Q", title="Spettatori %"),
        tooltip=[alt.Tooltip("secondi", title="Secondo", format=".0f"),
                 alt.Tooltip("spettatori", title="Spettatori %", format=".0f")])
    shade = alt.Chart(band).mark_rect(opacity=0.18, color="#d9534f").encode(x="da:Q", x2="a:Q")
    layers = shade + curve
    if d["rewatch"]:
        pts = pd.DataFrame([{"secondi": s, "y": float(np.interp(s, d["curve"]["secondi"], d["curve"]["spettatori"]))}
                            for s, _ in d["rewatch"]])
        layers += alt.Chart(pts).mark_point(size=90, filled=True, color="#2e9e5b").encode(
            x="secondi:Q", y="y:Q", tooltip=[alt.Tooltip("secondi", title="Rivisto al secondo", format=".0f")])
    st.altair_chart(layers.properties(height=280), width="stretch")
    notes = [f"🔴 **Calo più forte**: tra {mmss(d['drop']['start'])} e {mmss(d['drop']['end'])} "
             f"se ne va {ilpct(d['drop']['drop'])} degli spettatori — "
             f"[guarda quel punto](https://youtu.be/{pick}?t={int(d['drop']['start'])})"]
    notes.append(f"Restano {ilpct(d['at'][5])} degli spettatori dopo 5 secondi, {ilpct(d['at'][15])} dopo 15 "
                 f"e {ilpct(d['at'][30])} dopo 30.")
    for s, _ in d["rewatch"]:
        notes.append(f"🟢 **Rivisto**: a {mmss(s)} molti tornano indietro — "
                     f"[guarda quel punto](https://youtu.be/{pick}?t={int(s)})")
    for n in notes:
        st.markdown(f"- {n}")
    st.caption("La curva copre tutta la vita del video. Sopra 100% = quel punto è stato rivisto più volte.")


def _traffic(tr: pd.DataFrame | None) -> None:
    if tr is not None and len(tr):
        st.markdown("#### Da dove arrivano gli spettatori")
        st.altair_chart(alt.Chart(tr.head(10)).mark_bar().encode(
            x=alt.X("quota:Q", title="Quota delle visualizzazioni", axis=alt.Axis(format="%")),
            y=alt.Y("fonte:N", title=None, sort="-x"),
            tooltip=[alt.Tooltip("fonte", title="Fonte"), alt.Tooltip("quota", title="Quota", format=".1%"),
                     alt.Tooltip("views", title="Visualizzazioni", format=",")],
        ).properties(height=300), width="stretch")


def _videos(an: dict, df: pd.DataFrame) -> None:
    av = an.get("videos")
    if av is not None and len(av):
        st.markdown("#### Video per video")
        t = av.merge(df[["id", "nice_title", "format"]], left_on="video", right_on="id", how="left")
        t["nice_title"] = t["nice_title"].fillna(t["video"])   # video più vecchi di quelli analizzati
        table = pd.DataFrame({
            "Video": t["nice_title"], "Formato": t["format"].fillna("—"),
            "Visualizzazioni (90 gg)": t["views"], "Percentuale vista": t["averageViewPercentage"],
            "Durata media vista (s)": t["averageViewDuration"],
            "Iscritti +": t["subscribersGained"], "Iscritti −": t["subscribersLost"],
            "Iscritti ogni 1.000": t["subscribersGained"] / t["views"].clip(lower=1) * 1000,
            "Condivisioni": t["shares"],
        })
        if an.get("has_ctr"):
            table["Impressioni"] = t["videoThumbnailImpressions"]
            table["CTR %"] = t["videoThumbnailImpressionsClickRate"] * (1 if t["videoThumbnailImpressionsClickRate"].median() > 1 else 100)
        st.dataframe(table, hide_index=True, width="stretch", column_config={
            "Percentuale vista": st.column_config.NumberColumn(format="%.0f%%"),
            "Iscritti ogni 1.000": st.column_config.NumberColumn(format="%.1f"),
            "CTR %": st.column_config.NumberColumn(format="%.1f"),
        })
        if not an.get("has_ctr"):
            st.caption("Impressioni e CTR delle miniature non sono disponibili tramite l'API per questo canale: "
                       "li trovi in YouTube Studio → Statistiche → Copertura.")
