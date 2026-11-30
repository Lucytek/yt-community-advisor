"""YT Community Advisor — interfaccia web (Streamlit)."""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

import analytics
import history
from advisor import GRADE_LABEL, to_markdown
from metrics import WEEKDAYS_IT, ilpct, num, short
from gapi import ApiError
from pipeline import analyze
from youtube_data import YouTubeError

load_dotenv()
_LOGO = Path(__file__).parent / "assets" / "logo.png"
st.set_page_config(page_title="YT Community Advisor", page_icon=str(_LOGO) if _LOGO.exists() else "📈", layout="wide")

GRADE_COLOR = {"A": "#2e9e5b", "B": "#7cb342", "C": "#f0a020", "D": "#d9534f", "?": "#8a8a8a"}
st.markdown("""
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
</style>""", unsafe_allow_html=True)

def _release_memory() -> None:
    """Dopo un'analisi restituisce al sistema la memoria temporanea dei calcoli (test statistici, risposte
    delle API): senza questo il processo la terrebbe occupata anche se non la usa più."""
    import ctypes
    import gc
    gc.collect()
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except OSError:
        pass  # sistema senza glibc (es. Windows): nessun effetto


@st.cache_data(ttl=600, show_spinner=False)
def cached_connected(token_mtime: float):
    """Canale collegato, ricontrollato al massimo ogni 10 minuti o quando cambia il collegamento."""
    return analytics.connected_channel()


# ---------------- Barra laterale ----------------
with st.sidebar:
    st.header("⚙️ Impostazioni")
    yt_key = os.getenv("YOUTUBE_API_KEY") or st.text_input("Chiave YouTube Data API (gratuita)", type="password")
    if os.getenv("YOUTUBE_API_KEY"):
        st.caption("✅ Chiave caricata dal file .env")
    max_videos = st.slider("Video da analizzare", 20, 200, 100, step=10)
    comment_videos = st.slider("Video di cui leggere i commenti", 0, 30, 20,
                               help="Fino a 100 commenti per video. Ogni video costa 1 unità della quota gratuita.")
    track = st.checkbox("Segui il canale ogni giorno", value=True,
                        help="Ogni notte salva i numeri del canale: dopo 1-2 settimane i confronti tra video "
                             "si fanno a parità di età (visualizzazioni a 7 giorni).")
    # ---- Collegamento a YouTube Analytics (canale di cui sei proprietario) ----
    st.divider()
    st.subheader("🔐 YouTube Analytics")
    if not analytics.has_client():
        st.caption("Collega il tuo canale per avere fidelizzazione, iscritti per video e fonti di traffico. "
                   "Serve il file del client OAuth «App desktop» (istruzioni nel README).")
        up = st.file_uploader("File client OAuth (.json)", type="json")
        if up:
            try:
                analytics.save_client(up.getvalue())
                st.rerun()
            except ValueError as e:
                st.error(str(e))
    else:
        try:
            mine = cached_connected(analytics.TOKEN_FILE.stat().st_mtime if analytics.TOKEN_FILE.exists() else 0)
        except Exception as e:
            mine = None
            st.warning(f"Collegamento scaduto o revocato: ricollega il canale. ({e})")
        if mine:
            st.success(f"Collegato: **{mine['title']}**")
            if st.button("Scollega"):
                analytics.disconnect()
                cached_connected.clear()
                st.rerun()
        elif "auth" not in st.session_state:
            if st.button("Collega il tuo canale", type="primary"):
                st.session_state.auth = analytics.start_auth()
                st.rerun()
        elif analytics.TOKEN_FILE.exists():
            # Collegamento completato dal ricevitore automatico mentre la pagina era aperta
            del st.session_state.auth
            st.rerun()
        else:
            url, state, verifier = st.session_state.auth
            st.markdown(
                f"1. [**Apri la pagina di Google**]({url}) (si apre in una nuova scheda: lascia aperta questa).\n"
                "2. Scegli l'account del canale.\n"
                "3. Se compare «Google non ha verificato questa app»: **Continua** (o *Avanzate* → *Vai a YT Advisor*).\n"
                "4. Nella schermata dei permessi **spunta tutte le caselle** e premi **Continua**.\n"
                "5. Compare la pagina **«✅ Canale collegato»**: torna qui e premi **Ho finito**.")
            c_ok, c_no = st.columns(2)
            if c_ok.button("Ho finito", type="primary"):
                cached_connected.clear()
                st.rerun()
            if c_no.button("Annulla"):
                del st.session_state.auth
                st.rerun()
            with st.expander("Vedi «Impossibile raggiungere il sito»?"):
                st.caption("Il tunnel verso il server non è attivo sul PC che stai usando. In quel caso copia "
                           "l'indirizzo dalla barra in alto di quella pagina (inizia con `http://localhost:8765/?state=` "
                           "e contiene `code=`) e incollalo qui.")
                pasted = st.text_input("Indirizzo della pagina finale", placeholder="http://localhost:8765/?state=…&code=…")
                if st.button("Conferma", disabled=not pasted):
                    try:
                        analytics.finish_auth(pasted, state, verifier)
                        del st.session_state.auth
                        st.rerun()
                    except Exception as e:
                        st.error(f"Collegamento non riuscito: {e}")

    tracked = history.tracked_channels()
    if tracked:
        with st.expander(f"Canali seguiti ({len(tracked)})"):
            for cid, title in tracked:
                a, b = st.columns([4, 1])
                a.write(title)
                if b.button("✕", key=f"untrack_{cid}", help="Smetti di seguire"):
                    history.set_tracked(cid, False)
                    st.rerun()

t1, t2 = st.columns([1, 14], vertical_alignment="center")
if _LOGO.exists():
    t1.image(str(_LOGO), width=64)
t2.title("YT Community Advisor")
st.caption("Analizza un canale YouTube e ti dice cosa fare per far crescere la partecipazione del pubblico.")

c1, c2 = st.columns([2, 3])
channel_query = c1.text_input("Canale", placeholder="@nomecanale oppure il link del canale")
goal = c2.text_input("Il tuo obiettivo (facoltativo)", placeholder="Es. più commenti, arrivare a 10 mila iscritti…")

if st.button("Analizza canale", type="primary", disabled=not channel_query):
    if not yt_key:
        st.error("Manca la chiave YouTube Data API.")
        st.stop()
    try:
        with st.status("Raccolgo i dati del canale…", expanded=True) as status:
            res = analyze(yt_key, channel_query, max_videos, comment_videos, goal, track, log=st.write)
            status.update(label="Analisi completata", state="complete", expanded=False)
    except (YouTubeError, ApiError) as e:
        st.error(f"Errore da YouTube: {e}")
        st.stop()
    if res["report"] is None:
        st.warning("Il canale non ha video pubblici.")
        st.stop()
    st.session_state.res = res
    _release_memory()

if "res" not in st.session_state:
    st.info("Scrivi il nome di un canale e premi **Analizza canale**.")
    st.stop()

res = st.session_state.res
channel, df, s, r, hist = res["channel"], res["df"], res["s"], res["report"], res["history"]


def badge(aff: str | None) -> str:
    if aff == "studio":
        return '<span class="aff aff-studio">dati di YouTube Studio</span>'
    return f'<span class="aff aff-{aff}">affidabilità {aff}</span>' if aff else ""

# ---------------- Intestazione ----------------
h1, h2 = st.columns([1, 9])
if channel.get("thumbnail"):
    h1.image(channel["thumbnail"], width=80)
h2.subheader(channel["title"])
h2.caption(f"{num(channel['subscribers'])} iscritti · {num(channel['total_views'])} visualizzazioni totali · "
           f"{num(channel['video_count'])} video · analizzati gli ultimi {len(df)}")

an = r.get("analytics")
names = ["🧭 Strategia"] + (["🔎 Analytics"] if an else []) + ["📊 Grafici", "🎬 Video", "💬 Pubblico"]
tabs = dict(zip(names, st.tabs(names)))
tab_s, tab_c, tab_v, tab_p = tabs["🧭 Strategia"], tabs["📊 Grafici"], tabs["🎬 Video"], tabs["💬 Pubblico"]
if res.get("analytics_status", "").startswith("collegato a un altro canale"):
    st.caption(f"ℹ️ YouTube Analytics è {res['analytics_status']}: per questo canale si usano solo i dati pubblici.")

# ---------------- Strategia ----------------
with tab_s:
    st.markdown(f'<div class="summary">{r["summary"]}</div>', unsafe_allow_html=True)
    if r["goal"]:
        st.caption(f"Obiettivo indicato: {r['goal']}")

    st.markdown("#### Pagella del canale")
    cols = st.columns(len(r["grades"]))
    for col, g in zip(cols, r["grades"]):
        col.markdown(
            f'<div class="grade-card" title="{g["info"]}"><div class="grade-area">{g["area"]} ⓘ</div>'
            f'<div class="grade-letter" style="color:{GRADE_COLOR[g["voto"]]}">{g["voto"]}</div>'
            f'<div class="grade-label">{GRADE_LABEL[g["voto"]]}</div>'
            f'<div class="grade-value">{g["valore"]}</div>'
            f'<div class="grade-note">{g["nota"]}</div></div>', unsafe_allow_html=True)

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

    st.markdown("#### 🎯 Obiettivi")
    st.dataframe(pd.DataFrame(r["kpi"], columns=["Indicatore", "Oggi", "Tra 30 giorni", "Tra 90 giorni"]),
                 hide_index=True, width="stretch")
    st.download_button("⬇️ Scarica la strategia (.md)", to_markdown(channel, r),
                       file_name=f"strategia_{channel['title']}_{datetime.now():%Y%m%d}.md")
    st.caption("Medie di riferimento per l'interazione: AWISEE, 2026. "
               "CTR e fidelizzazione non sono pubblici: li trovi in YouTube Studio.")

    # Stato dello storico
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

# ---------------- Analytics (solo per il canale collegato) ----------------
if an:
    with tabs["🔎 Analytics"]:
        st.caption(f"Dati privati di YouTube Analytics dal {an['start']:%d/%m/%Y} al {an['end']:%d/%m/%Y} "
                   "(gli ultimi 90 giorni; i numeri di ieri possono essere ancora parziali).")
        cards = an["cards"]
        for i in range(0, len(cards), 4):
            cols = st.columns(4)
            for col, (label, value, note) in zip(cols, cards[i:i + 4]):
                with col.container(border=True):
                    st.metric(label, value)
                    if note:
                        st.caption(note)

        ret = an["retention"]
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

        # ---- Dove perdi spettatori ----
        drops = an.get("drops") or {}
        if drops:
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
            rows = [{"Video": short(d["title"], 42), "Calo più forte": f"{analytics.mmss(d['drop']['start'])} → {analytics.mmss(d['drop']['end'])}",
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

            # Curva di un video a scelta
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
            notes = [f"🔴 **Calo più forte**: tra {analytics.mmss(d['drop']['start'])} e {analytics.mmss(d['drop']['end'])} "
                     f"se ne va {ilpct(d['drop']['drop'])} degli spettatori — "
                     f"[guarda quel punto](https://youtu.be/{pick}?t={int(d['drop']['start'])})"]
            notes.append(f"Restano {ilpct(d['at'][5])} degli spettatori dopo 5 secondi, {ilpct(d['at'][15])} dopo 15 "
                         f"e {ilpct(d['at'][30])} dopo 30.")
            for s, _ in d["rewatch"]:
                notes.append(f"🟢 **Rivisto**: a {analytics.mmss(s)} molti tornano indietro — "
                             f"[guarda quel punto](https://youtu.be/{pick}?t={int(s)})")
            for n in notes:
                st.markdown(f"- {n}")
            st.caption("La curva copre tutta la vita del video. Sopra 100% = quel punto è stato rivisto più volte.")

        tr = an.get("traffic")
        if tr is not None and len(tr):
            st.markdown("#### Da dove arrivano gli spettatori")
            st.altair_chart(alt.Chart(tr.head(10)).mark_bar().encode(
                x=alt.X("quota:Q", title="Quota delle visualizzazioni", axis=alt.Axis(format="%")),
                y=alt.Y("fonte:N", title=None, sort="-x"),
                tooltip=[alt.Tooltip("fonte", title="Fonte"), alt.Tooltip("quota", title="Quota", format=".1%"),
                         alt.Tooltip("views", title="Visualizzazioni", format=",")],
            ).properties(height=300), width="stretch")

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
        if an["errors"]:
            with st.expander("Dati non disponibili"):
                for e in an["errors"]:
                    st.write(f"- {e}")

# ---------------- Grafici ----------------
with tab_c:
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
    # Giorni e orari sul punteggio "rispetto al solito": così Short e video normali non si mescolano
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

# ---------------- Video ----------------
with tab_v:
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

# ---------------- Pubblico ----------------
with tab_p:
    ca = r["community"]
    if not ca["total"]:
        st.write("Nessun commento disponibile.")
    else:
        st.caption(f"{ca['total']} commenti letti, i più rilevanti di {len(res['comments'])} video.")
        a, b = st.columns(2)
        with a:
            st.markdown("**🙋 Richieste di video**")
            for c in ca["requests"][:6] or []:
                st.markdown(f"- «{c['text'][:200]}» · 👍 {c['likes']}")
            if not ca["requests"]:
                st.write("Nessuna richiesta esplicita.")
        with b:
            st.markdown("**❓ Domande più votate**")
            for c in ca["questions"][:6]:
                st.markdown(f"- «{c['question']}» · 👍 {c['likes']}")
            if not ca["questions"]:
                st.write("Nessuna domanda.")
        if ca["topics"]:
            st.markdown("**Temi ricorrenti nei commenti:** " + ", ".join(f"«{t}» ({n})" for t, n in ca["topics"]))
        with st.expander("Tutti i commenti letti"):
            for title, cs in res["comments"].items():
                st.markdown(f"**{title}**")
                for c in cs[:15]:
                    st.markdown(f"- {c['text'][:300]} · 👍 {c['likes']} · 💬 {c['replies']}")
