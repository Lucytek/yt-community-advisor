"""Barra laterale: impostazioni dell'analisi, collegamento ad Analytics e canali seguiti."""
from __future__ import annotations

import os

import streamlit as st

import analytics
import history


@st.cache_data(ttl=600, show_spinner=False)
def cached_connected(token_mtime: float):
    """Canale collegato, ricontrollato al massimo ogni 10 minuti o quando cambia il collegamento."""
    return analytics.connected_channel()


def render() -> tuple[str, int, int, bool]:
    """Restituisce chiave API, video da analizzare, video di cui leggere i commenti e se seguire il canale."""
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
    st.divider()
    _analytics_account()
    _tracked_channels()
    return yt_key, max_videos, comment_videos, track


def _analytics_account() -> None:
    """Collegamento a YouTube Analytics (canale di cui sei proprietario)."""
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
            _auth_steps()


def _auth_steps() -> None:
    """Istruzioni mentre il collegamento con Google è in corso."""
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


def _tracked_channels() -> None:
    tracked = history.tracked_channels()
    if tracked:
        with st.expander(f"Canali seguiti ({len(tracked)})"):
            for cid, title in tracked:
                a, b = st.columns([4, 1])
                a.write(title)
                if b.button("✕", key=f"untrack_{cid}", help="Smetti di seguire"):
                    history.set_tracked(cid, False)
                    st.rerun()
