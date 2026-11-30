"""Fotografia giornaliera dei canali seguiti (lanciato ogni notte dal timer systemd).
Prende solo i video dell'ultimo mese (almeno 30): sono gli unici che servono per i dati a 7 giorni e per la
crescita recente. Costo: circa 4-6 unità di quota YouTube per canale. Poi pulisce lo storico."""
import os
import sys
from datetime import date, timedelta
from pathlib import Path

from dotenv import load_dotenv

import history
from youtube_data import fetch_channel, fetch_short_ids, fetch_videos

load_dotenv(Path(__file__).parent / ".env")
key = os.environ["YOUTUBE_API_KEY"]

errors = 0
for cid, title in history.tracked_channels():
    try:
        ch = fetch_channel(key, cid)
        vids = fetch_videos(key, ch["uploads_playlist"], max_videos=200, stop_after_days=30, min_videos=30)
        since = min(v["published_at"] for v in vids) - timedelta(days=1) if vids else None
        shorts = fetch_short_ids(key, cid, since) if since else set()
        history.record(ch, vids, shorts)
        print(f"OK  {title}: {len(vids)} video")
    except Exception as e:  # un canale che fallisce non deve fermare gli altri
        errors += 1
        print(f"ERR {title}: {e}", file=sys.stderr)

# Pulizia: dati a 7 giorni salvati per sempre, fotografie superflue eliminate; compattazione la domenica
removed = history.prune(vacuum=date.today().weekday() == 6)
print(f"Pulizia storico: {removed} fotografie eliminate")
sys.exit(1 if errors else 0)
