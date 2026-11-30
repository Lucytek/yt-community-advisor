"""Flusso completo di un'analisi: dati da YouTube -> storico -> metriche -> report.
Usato sia dalla pagina web sia dalla riga di comando."""
from __future__ import annotations

from datetime import timedelta
from typing import Callable

import analytics
import history
from advisor import generate_report
from metrics import build_dataframe, summarize
from youtube_data import (fetch_channel, fetch_short_ids, fetch_top_comments,
                          fetch_videos, resolve_channel_id)


def analyze(api_key: str, query: str, max_videos: int = 100, comment_videos: int = 20,
            goal: str = "", track: bool = True, log: Callable[[str], None] = lambda m: None) -> dict:
    channel = fetch_channel(api_key, resolve_channel_id(api_key, query))
    log(f"Canale trovato: **{channel['title']}**")
    videos = fetch_videos(api_key, channel["uploads_playlist"], max_videos)
    log(f"{len(videos)} video scaricati")
    short_ids = None
    if videos:
        since = min(v["published_at"] for v in videos) - timedelta(days=1)
        short_ids = fetch_short_ids(api_key, channel["id"], since)
        log("Short riconosciuti dalla playlist ufficiale" if short_ids is not None
            else "Playlist degli Short non disponibile: Short stimati dalla durata")

    # Fotografia di oggi nello storico, poi lettura delle visualizzazioni a 7 giorni
    # Nello storico solo i canali seguiti: un'analisi occasionale non lascia dati
    if track or history.is_tracked(channel["id"]):
        history.record(channel, videos, short_ids, handle=query, track=track)
    v7 = history.views_at_age(channel["id"], 7)
    cov = history.coverage(channel["id"])

    df = build_dataframe(videos, short_ids, v7)
    comments: dict[str, list[dict]] = {}
    if comment_videos and not df.empty:
        # Video con più discussione + i più recenti
        pick = (df.sort_values("comments_f", ascending=False).head(comment_videos)["id"].tolist()
                + df.head(3)["id"].tolist())
        for vid in dict.fromkeys(pick):
            cs = fetch_top_comments(api_key, vid)
            if cs:
                comments[df.loc[df["id"] == vid, "nice_title"].iloc[0]] = cs
        log(f"{sum(len(c) for c in comments.values())} commenti letti da {len(comments)} video")
    # Dati privati di YouTube Analytics, solo se l'account collegato è il proprietario di questo canale
    an, an_status = None, "non collegato"
    if analytics.has_client() and not df.empty:
        try:
            mine = analytics.connected_channel()
            if mine and mine["id"] == channel["id"]:
                an = analytics.fetch(df)
                an_status = "ok"
                log("Dati di YouTube Analytics scaricati")
            elif mine:
                an_status = f"collegato a un altro canale ({mine['title']})"
        except Exception as e:  # collegamento scaduto o revocato: l'analisi pubblica va avanti
            an_status = f"errore: {e}"
            log(f"YouTube Analytics non disponibile: {e}")
    s = summarize(channel, df) if not df.empty else None
    report = generate_report(channel, df, s, comments, goal, an) if s else None
    return {"channel": channel, "df": df, "s": s, "comments": comments, "report": report, "analytics_status": an_status,
            "history": {**cov, "v7_videos": int(df["views_7d"].notna().sum()) if not df.empty else 0,
                        "tracked": history.is_tracked(channel["id"])}}
