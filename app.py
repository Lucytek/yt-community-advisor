"""YT Community Advisor — interfaccia web (Streamlit)."""
from __future__ import annotations

from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from gapi import ApiError
from metrics import num
from pipeline import analyze
from ui import audience, charts, sidebar, strategy, studio, videos
from ui.style import apply_style
from youtube_data import YouTubeError

load_dotenv()
_LOGO = Path(__file__).parent / "assets" / "logo.png"
st.set_page_config(page_title="YT Community Advisor", page_icon=str(_LOGO) if _LOGO.exists() else "📈", layout="wide")
apply_style()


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


with st.sidebar:
    yt_key, max_videos, comment_videos, track = sidebar.render()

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

with tab_s:
    strategy.render(channel, s, r, hist)
if an:
    with tabs["🔎 Analytics"]:
        studio.render(an, df)
with tab_c:
    charts.render(channel, df)
with tab_v:
    videos.render(channel, df, r)
with tab_p:
    audience.render(r["community"], res["comments"])
