"""Scheda Strategia: pagella, priorità, cosa funziona, idee e obiettivi."""
from __future__ import annotations

from datetime import datetime

import pandas as pd
import streamlit as st

from advisor import GRADE_LABEL, to_markdown

from .style import GRADE_COLOR, badge


def render(channel: dict, s: dict, r: dict, hist: dict) -> None:
    st.markdown(f'<div class="summary">{r["summary"]}</div>', unsafe_allow_html=True)
    if r["goal"]:
        st.caption(f"Obiettivo indicato: {r['goal']}")

    _grades(r)
    _priorities(r)
    _findings(r)
    _ideas(r)
    _targets(channel, r)
    _history(s, hist)


def _grades(r: dict) -> None:
    st.markdown("#### Pagella del canale")
    cols = st.columns(len(r["grades"]))
    for col, g in zip(cols, r["grades"]):
        col.markdown(
            f'<div class="grade-card" title="{g["info"]}"><div class="grade-area">{g["area"]} ⓘ</div>'
            f'<div class="grade-letter" style="color:{GRADE_COLOR[g["voto"]]}">{g["voto"]}</div>'
            f'<div class="grade-label">{GRADE_LABEL[g["voto"]]}</div>'
            f'<div class="grade-value">{g["valore"]}</div>'
            f'<div class="grade-note">{g["nota"]}</div></div>', unsafe_allow_html=True)


def _priorities(r: dict) -> None:
    st.markdown("#### Le 3 cose da fare adesso")
    cols = st.columns(max(len(r["priorities"]), 1))
    for i, (col, p) in enumerate(zip(cols, r["priorities"]), 1):
        with col.container(border=True):
            st.markdown(f"**{i}. {p['titolo']}**")
            st.markdown(f"📊 {p['perche']}")
            st.markdown(f"👉 {p['come']}")
    if r["more"]:
        with st.expander("Altri consigli"):
            for p in r["more"]:
                st.markdown(f"- **{p['titolo']}**. {p['perche']} {p['come']}")


def _findings(r: dict) -> None:
    a, b = st.columns(2)
    with a:
        st.markdown("#### ✅ Cosa funziona")
        for w in r["works"]:
            st.markdown(f"- {w['testo']} {badge(w['affidabilita'])}", unsafe_allow_html=True)
        if not r["works"]:
            st.write("Nessuna differenza abbastanza netta da essere certa.")
    with b:
        st.markdown("#### ⚠️ Cosa non funziona")
        for f in r["fails"]:
            st.markdown(f"- {f['testo']} {badge(f['affidabilita'])}", unsafe_allow_html=True)
        if not r["fails"]:
            st.write("Nessun punto debole certo nei dati.")
    st.caption(f"«Il solito» = {r['metodo']}. Sono mostrate solo le differenze con affidabilità alta "
               "(meno del 5% di probabilità che siano un caso) o media (meno del 15%).")


def _ideas(r: dict) -> None:
    st.markdown("#### 💡 Idee per i prossimi video")
    for i in range(0, len(r["ideas"]), 3):
        cols = st.columns(3)
        for col, idea in zip(cols, r["ideas"][i:i + 3]):
            with col.container(border=True):
                st.markdown(f'<span class="tag">{idea["tipo"]}</span>', unsafe_allow_html=True)
                st.markdown(f"**{idea['titolo']}**")
                st.caption(idea["dettaglio"])
                st.markdown(f"<small>📊 {idea['perche']}</small>", unsafe_allow_html=True)
    if not r["ideas"]:
        st.write("Servono più video o commenti per proporre idee basate sui dati.")


def _targets(channel: dict, r: dict) -> None:
    st.markdown("#### 🎯 Obiettivi")
    st.dataframe(pd.DataFrame(r["kpi"], columns=["Indicatore", "Oggi", "Tra 30 giorni", "Tra 90 giorni"]),
                 hide_index=True, width="stretch")
    st.download_button("⬇️ Scarica la strategia (.md)", to_markdown(channel, r),
                       file_name=f"strategia_{channel['title']}_{datetime.now():%Y%m%d}.md")
    st.caption("Medie di riferimento per l'interazione: AWISEE, 2026. "
               "CTR e fidelizzazione non sono pubblici: li trovi in YouTube Studio.")


def _history(s: dict, hist: dict) -> None:
    if hist["days"] <= 1:
        st.info("📅 **Storico avviato oggi.** " + (
            "Ogni notte alle 4 il server salverà i numeri di questo canale. Dopo 1-2 settimane i confronti "
            "tra video si faranno a parità di età (visualizzazioni a 7 giorni), molto più precisi."
            if hist["tracked"] else "Il canale non è seguito: attiva «Segui il canale ogni giorno» per raccogliere lo storico."))
    else:
        since = datetime.strptime(hist["since"], "%Y-%m-%d").strftime("%d/%m/%Y")
        st.info(f"📅 **Storico: {hist['days']} giorni di dati** (dal {since}). "
                f"{hist['v7_videos']} video hanno già le visualizzazioni a 7 giorni"
                + (" e i confronti si fanno a parità di età." if s["metodo"] == "7 giorni"
                   else f": servono almeno 10 video dello stesso tipo per usarle nei confronti."))
