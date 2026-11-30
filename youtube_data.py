"""Raccolta dati dal canale YouTube tramite YouTube Data API v3 (solo dati pubblici, basta una API key)."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

import isodate

from gapi import ApiError, get


class YouTubeError(Exception):
    pass


def _yt(api_key: str, path: str, **params) -> dict:
    return get("youtube", path, params, key=api_key)


def resolve_channel_id(api_key: str, query: str) -> str:
    """Accetta URL del canale, @handle, ID canale (UC...) o nome."""
    q = query.strip()

    m = re.search(r"(UC[\w-]{22})", q)
    if m:
        return m.group(1)

    m = re.search(r"@([\w.\-]+)", q)
    if m:
        res = _yt(api_key, "channels", part="id", forHandle=m.group(1))
        if res.get("items"):
            return res["items"][0]["id"]

    m = re.search(r"youtube\.com/(?:user|c)/([\w.\-]+)", q)
    if m:
        res = _yt(api_key, "channels", part="id", forUsername=m.group(1))
        if res.get("items"):
            return res["items"][0]["id"]
        q = m.group(1)

    # Ultima spiaggia: ricerca per nome (costa 100 unità di quota)
    res = _yt(api_key, "search", part="snippet", q=q, type="channel", maxResults=1)
    if res.get("items"):
        return res["items"][0]["snippet"]["channelId"]
    raise YouTubeError(f"Canale non trovato: {query}")


def fetch_channel(api_key: str, channel_id: str) -> dict:
    res = _yt(api_key, "channels", part="snippet,statistics,contentDetails,brandingSettings", id=channel_id)
    if not res.get("items"):
        raise YouTubeError("Canale non trovato.")
    c = res["items"][0]
    s = c.get("statistics", {})
    return {
        "id": c["id"],
        "title": c["snippet"]["title"],
        "description": c["snippet"].get("description", ""),
        "country": c["snippet"].get("country"),
        "published_at": c["snippet"]["publishedAt"],
        "thumbnail": c["snippet"]["thumbnails"].get("medium", {}).get("url"),
        "keywords": c.get("brandingSettings", {}).get("channel", {}).get("keywords", ""),
        "subscribers": int(s.get("subscriberCount", 0)) if not s.get("hiddenSubscriberCount") else None,
        "total_views": int(s.get("viewCount", 0)),
        "video_count": int(s.get("videoCount", 0)),
        "uploads_playlist": c["contentDetails"]["relatedPlaylists"]["uploads"],
    }


def fetch_videos(api_key: str, uploads_playlist: str, max_videos: int = 50,
                 stop_after_days: int | None = None, min_videos: int = 0) -> list[dict]:
    """Ultimi video del canale. Con stop_after_days smette di sfogliare appena ha superato i video di quel
    periodo (ma ne prende almeno min_videos): la fotografia notturna non ha bisogno dei video vecchi."""
    ids: list[str] = []
    token = None
    cutoff = (datetime.now(timezone.utc) - timedelta(days=stop_after_days)).strftime("%Y-%m-%dT%H:%M:%SZ") \
        if stop_after_days else None
    while len(ids) < max_videos:
        res = _yt(api_key, "playlistItems", part="contentDetails", playlistId=uploads_playlist,
                  maxResults=min(50, max_videos - len(ids)), pageToken=token)
        items = res.get("items", [])
        ids += [i["contentDetails"]["videoId"] for i in items]
        token = res.get("nextPageToken")
        oldest = min((i["contentDetails"].get("videoPublishedAt", "9999") for i in items), default="0")
        if not token or (cutoff and len(ids) >= min_videos and oldest < cutoff):
            break

    now = datetime.now(timezone.utc)
    videos = []
    for start in range(0, len(ids), 50):
        res = _yt(api_key, "videos", part="snippet,statistics,contentDetails", id=",".join(ids[start:start + 50]))
        for v in res.get("items", []):
            sn, st, cd = v["snippet"], v.get("statistics", {}), v["contentDetails"]
            published = datetime.fromisoformat(sn["publishedAt"].replace("Z", "+00:00"))
            try:
                duration = int(isodate.parse_duration(cd.get("duration", "PT0S")).total_seconds())
            except Exception:
                duration = 0
            videos.append({
                "id": v["id"],
                "title": sn["title"],
                "description": sn.get("description", "")[:500],
                "tags": sn.get("tags", []),
                "published_at": published,
                "age_days": max((now - published).total_seconds() / 86400, 0.5),
                "duration_s": duration,
                "is_live": sn.get("liveBroadcastContent", "none") != "none",
                "views": int(st.get("viewCount", 0)),
                "likes": int(st.get("likeCount", 0)) if "likeCount" in st else None,
                "comments": int(st.get("commentCount", 0)) if "commentCount" in st else None,
                "thumbnail": sn["thumbnails"].get("medium", {}).get("url"),
            })
    videos.sort(key=lambda x: x["published_at"], reverse=True)
    return videos


def fetch_short_ids(api_key: str, channel_id: str, since: datetime) -> set[str] | None:
    """ID degli Short del canale, dalla playlist automatica "solo Short" (UUSH…).
    Più affidabile della durata: un video normale di 2 minuti non è uno Short.
    None se la playlist non è disponibile (si torna a usare la durata)."""
    ids, token = set(), None
    try:
        for _ in range(10):
            res = _yt(api_key, "playlistItems", part="contentDetails", playlistId="UUSH" + channel_id[2:],
                      maxResults=50, pageToken=token)
            items = res.get("items", [])
            ids |= {i["contentDetails"]["videoId"] for i in items}
            token = res.get("nextPageToken")
            oldest = min((i["contentDetails"].get("videoPublishedAt", "9999") for i in items), default="0")
            if not token or oldest < since.strftime("%Y-%m-%dT%H:%M:%SZ"):
                break
    except ApiError as e:
        return set() if e.status == 404 else None  # 404 = il canale non ha Short
    return ids


def fetch_top_comments(api_key: str, video_id: str, max_comments: int = 100) -> list[dict]:
    """Commenti più rilevanti di un video: servono a capire cosa chiede la community."""
    try:
        res = _yt(api_key, "commentThreads", part="snippet", videoId=video_id, order="relevance",
                  maxResults=min(max_comments, 100), textFormat="plainText")
    except ApiError:
        return []  # commenti disattivati o non accessibili
    out = []
    for t in res.get("items", []):
        top = t["snippet"]["topLevelComment"]["snippet"]
        out.append({
            "text": top["textDisplay"][:400],
            "likes": top.get("likeCount", 0),
            "replies": t["snippet"].get("totalReplyCount", 0),
            "author_id": top.get("authorChannelId", {}).get("value", ""),
        })
    return out
