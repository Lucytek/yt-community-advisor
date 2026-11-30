"""Storico giornaliero dei numeri (SQLite): permette di confrontare i video a parità di età
("visualizzazioni dopo 7 giorni") e di vedere cosa sta crescendo adesso."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

DB_PATH = Path(__file__).parent / "data" / "history.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS channels (
    id TEXT PRIMARY KEY, title TEXT, handle TEXT, tracked INTEGER DEFAULT 1, added_at TEXT);
CREATE TABLE IF NOT EXISTS channel_snapshots (
    channel_id TEXT, day TEXT, ts TEXT, subscribers INTEGER, total_views INTEGER, video_count INTEGER,
    PRIMARY KEY (channel_id, day));
CREATE TABLE IF NOT EXISTS videos (
    id TEXT PRIMARY KEY, channel_id TEXT, title TEXT, published_at TEXT, duration_s INTEGER, is_short INTEGER);
CREATE TABLE IF NOT EXISTS video_snapshots (
    video_id TEXT, day TEXT, ts TEXT, views INTEGER, likes INTEGER, comments INTEGER,
    PRIMARY KEY (video_id, day));
CREATE INDEX IF NOT EXISTS idx_videos_channel ON videos(channel_id);
"""


def _conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.executescript(SCHEMA)
    try:  # visualizzazioni a 7 giorni salvate per sempre: le fotografie vecchie si possono eliminare
        con.execute("ALTER TABLE videos ADD COLUMN views_7d REAL")
    except sqlite3.OperationalError:
        pass  # colonna già presente
    return con


KEEP_DAYS = 14  # fotografie conservate per video: le prime 2 settimane (bastano per il dato a 7 giorni)


def prune(vacuum: bool = False) -> int:
    """Salva le visualizzazioni a 7 giorni dei video ormai «maturi», poi elimina le fotografie non più utili:
    restano quelle delle prime 2 settimane di ogni video e le ultime 2 (per la crescita nelle ultime 24 ore).
    Restituisce quante righe ha eliminato."""
    with _conn() as con:
        for (cid,) in con.execute("SELECT DISTINCT channel_id FROM videos").fetchall():
            for vid, v in views_at_age(cid, 7).items():
                con.execute("UPDATE videos SET views_7d = ? WHERE id = ? AND views_7d IS NULL "
                            "AND julianday('now') - julianday(published_at) >= 10", (v, vid))
        cur = con.execute(f"""
            DELETE FROM video_snapshots WHERE rowid IN (
              SELECT s.rowid FROM video_snapshots s JOIN videos v ON v.id = s.video_id
              WHERE julianday(s.ts) - julianday(v.published_at) > {KEEP_DAYS}
                AND s.day < (SELECT MIN(day) FROM (SELECT day FROM video_snapshots s2
                                                   WHERE s2.video_id = s.video_id ORDER BY day DESC LIMIT 2)))""")
        removed = cur.rowcount
    if vacuum:
        con = sqlite3.connect(DB_PATH)
        con.execute("VACUUM")
        con.close()
    return removed


def record(channel: dict, videos: list[dict], short_ids: set[str] | None, handle: str = "",
           track: bool = True) -> None:
    """Salva la fotografia di oggi. Una sola riga per video e giorno (l'ultima vince)."""
    now = datetime.now(timezone.utc)
    day, ts = now.strftime("%Y-%m-%d"), now.isoformat()
    with _conn() as con:
        con.execute("INSERT INTO channels(id, title, handle, tracked, added_at) VALUES (?,?,?,?,?) "
                    "ON CONFLICT(id) DO UPDATE SET title=excluded.title, "
                    "tracked=MAX(channels.tracked, excluded.tracked), "
                    "handle=COALESCE(NULLIF(excluded.handle, ''), channels.handle)",
                    (channel["id"], channel["title"], handle, int(track), ts))
        con.execute("INSERT OR REPLACE INTO channel_snapshots VALUES (?,?,?,?,?,?)",
                    (channel["id"], day, ts, channel["subscribers"], channel["total_views"], channel["video_count"]))
        for v in videos:
            is_short = (v["id"] in short_ids) if short_ids is not None else v["duration_s"] <= 180
            con.execute("INSERT INTO videos(id, channel_id, title, published_at, duration_s, is_short) "
                        "VALUES (?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET title=excluded.title, "
                        "duration_s=excluded.duration_s, is_short=excluded.is_short",
                        (v["id"], channel["id"], v["title"], v["published_at"].isoformat(), v["duration_s"], int(is_short)))
            con.execute("INSERT OR REPLACE INTO video_snapshots VALUES (?,?,?,?,?,?)",
                        (v["id"], day, ts, v["views"], v["likes"], v["comments"]))


def tracked_channels() -> list[tuple[str, str]]:
    with _conn() as con:
        return con.execute("SELECT id, title FROM channels WHERE tracked = 1").fetchall()


def set_tracked(channel_id: str, tracked: bool) -> None:
    with _conn() as con:
        con.execute("UPDATE channels SET tracked = ? WHERE id = ?", (int(tracked), channel_id))


def is_tracked(channel_id: str) -> bool:
    with _conn() as con:
        r = con.execute("SELECT tracked FROM channels WHERE id = ?", (channel_id,)).fetchone()
    return bool(r and r[0])


def _snapshots(channel_id: str) -> pd.DataFrame:
    with _conn() as con:
        df = pd.read_sql_query(
            "SELECT s.video_id, s.ts, s.views, v.published_at, v.is_short FROM video_snapshots s "
            "JOIN videos v ON v.id = s.video_id WHERE v.channel_id = ?", con, params=(channel_id,))
    if df.empty:
        return df
    df["ts"] = pd.to_datetime(df["ts"], utc=True, format="ISO8601")
    df["published_at"] = pd.to_datetime(df["published_at"], utc=True, format="ISO8601")
    df["age"] = (df["ts"] - df["published_at"]).dt.total_seconds() / 86400
    return df


def views_at_age(channel_id: str, days: float = 7, tolerance: float = 2) -> dict[str, float]:
    """Visualizzazioni di ogni video a 'days' giorni dall'uscita, interpolando tra due
    fotografie che stanno a cavallo (o prendendo la più vicina entro 'tolerance' giorni)."""
    out: dict[str, float] = {}
    if days == 7:  # valori già salvati per sempre da prune()
        with _conn() as con:
            out = dict(con.execute("SELECT id, views_7d FROM videos WHERE channel_id = ? AND views_7d IS NOT NULL",
                                   (channel_id,)).fetchall())
    df = _snapshots(channel_id)
    if df.empty:
        return out
    for vid, g in df.groupby("video_id"):
        if vid in out:
            continue
        g = g.sort_values("age")
        before, after = g[g["age"] <= days], g[g["age"] >= days]
        if len(before) and len(after):
            a, b = before.iloc[-1], after.iloc[0]
            if b["age"] - a["age"] <= 2 * tolerance + 1:
                out[vid] = a["views"] if b["age"] == a["age"] else \
                    a["views"] + (b["views"] - a["views"]) * (days - a["age"]) / (b["age"] - a["age"])
                continue
        near = g.iloc[(g["age"] - days).abs().argsort()[:1]]
        if len(near) and abs(near["age"].iloc[0] - days) <= tolerance:
            out[vid] = float(near["views"].iloc[0])
    return out


def recent_growth(channel_id: str) -> pd.DataFrame:
    """Visualizzazioni guadagnate tra le ultime due fotografie (normalizzate a 24 ore)."""
    df = _snapshots(channel_id)
    if df.empty:
        return pd.DataFrame()
    rows = []
    for vid, g in df.sort_values("ts").groupby("video_id"):
        if len(g) < 2:
            continue
        a, b = g.iloc[-2], g.iloc[-1]
        hours = (b["ts"] - a["ts"]).total_seconds() / 3600
        if 6 <= hours <= 72:
            rows.append({"id": vid, "views_24h": (b["views"] - a["views"]) / hours * 24})
    return pd.DataFrame(rows)


def channel_series(channel_id: str) -> pd.DataFrame:
    with _conn() as con:
        df = pd.read_sql_query("SELECT day, subscribers, total_views, video_count FROM channel_snapshots "
                               "WHERE channel_id = ? ORDER BY day", con, params=(channel_id,))
    df["day"] = pd.to_datetime(df["day"])
    return df


def coverage(channel_id: str) -> dict:
    with _conn() as con:
        r = con.execute("SELECT COUNT(DISTINCT day), MIN(day) FROM channel_snapshots WHERE channel_id = ?",
                        (channel_id,)).fetchone()
    return {"days": r[0] or 0, "since": r[1]}
