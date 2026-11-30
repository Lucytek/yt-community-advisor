"""Test senza rete: dati finti -> metriche -> report."""
from datetime import datetime, timedelta, timezone
import random

from advisor import generate_report, to_markdown
from metrics import build_dataframe, clean_title, num, summarize

random.seed(1)
now = datetime.now(timezone.utc)
TITLES = ["Come montare un PC gaming in 10 minuti", "PROVO la nuova SCHEDA VIDEO?", "Vlog del weekend",
          "Setup gaming economico", "Recensione mouse wireless", "Vi mostro la mia scrivania"]
videos = []
for i in range(50):
    t = random.choice(TITLES)
    dur = random.choice([45, 400, 900, 1500])
    base = 9000 if "gaming" in t.lower() else 2500
    videos.append({
        "id": f"v{i}", "title": f"{t} #{i} 🔥", "description": "", "tags": [],
        "published_at": now - timedelta(days=i * 4 + 1, hours=random.randint(0, 23)),
        "age_days": i * 4 + 1.5, "duration_s": dur, "is_live": False,
        "views": int(base * random.uniform(0.4, 1.8) * (2 if dur == 45 else 1)),
        "likes": random.randint(5, 900), "comments": None if i == 3 else random.randint(0, 120), "thumbnail": None,
    })
channel = {"id": "UCx", "title": "Canale Test", "description": "", "keywords": "", "subscribers": 5000,
           "total_views": 400000, "video_count": 50, "published_at": "2020-01-01T00:00:00Z"}
comments = {"Setup gaming economico": [
    {"text": "Potresti fare un video sul setup audio per streaming?", "likes": 40, "replies": 0},
    {"text": "Che monitor usi? Lo consiglieresti per giocare?", "likes": 22, "replies": 1},
    {"text": "Fai un video su come scegliere la scheda video economica", "likes": 15, "replies": 0},
    {"text": "Quanto hai speso in tutto per il setup completo?", "likes": 9, "replies": 0},
    {"text": "Ma il case quanto scalda d'estate secondo te?", "likes": 3, "replies": 0},
]}

from metrics import _lemma
assert _lemma("ricetta") == _lemma("ricette") and _lemma("videogioco") == _lemma("videogiochi")
assert _lemma("songs") == _lemma("song") and _lemma("polpetta") == _lemma("polpette") and _lemma("PC") == "pc"
assert clean_title("PASTA CREMOSA con CAVOLO NERO 🍂 #Shorts") == "Pasta cremosa con cavolo nero"
assert num(20400) == "20,4 mila" and num(2_880_000) == "2,9 mln" and num(1234) == "1.234"

df = build_dataframe(videos)
r = generate_report(channel, df, summarize(channel, df), comments, "più commenti")
md = to_markdown(channel, r)
assert len(r["priorities"]) == 3 and r["ideas"] and r["grades"]
assert any("setup audio per streaming" in i["titolo"] for i in r["ideas"]), r["ideas"]
small = build_dataframe(videos[:4])
generate_report(channel, small, summarize(channel, small), {}, "")

# Affidabilità: gruppi molto diversi -> p piccolo; gruppi uguali -> p grande
from metrics import pvalue
assert pvalue([10, 12, 11, 13, 12, 11], [1, 2, 1, 2, 1, 2]) < 0.05
assert pvalue([1, 2, 3, 4], [1, 2, 3, 4]) > 0.5

# Short dalla playlist: un video di 45 s che NON è nella playlist è un video normale
ids_short = {v["id"] for v in videos if v["duration_s"] == 45 and v["id"] != "v0"}
d2 = build_dataframe(videos, short_ids=ids_short)
assert d2.loc[d2["id"].isin(ids_short), "format"].eq("Short").all()

# Storico: interpolazione delle visualizzazioni a 7 giorni su un database temporaneo
import tempfile
from pathlib import Path
import history
history.DB_PATH = Path(tempfile.mkdtemp()) / "h.db"
pub = now - timedelta(days=20)
vid = {"id": "x1", "title": "t", "published_at": pub, "duration_s": 600, "views": 0, "likes": 0, "comments": 0}
con = history._conn()
con.execute("INSERT INTO videos(id, channel_id, title, published_at, duration_s, is_short) VALUES ('x1','UCx','t',?,600,0)", (pub.isoformat(),))
for age, views in ((5, 500), (9, 900)):
    ts = (pub + timedelta(days=age)).isoformat()
    con.execute("INSERT INTO video_snapshots VALUES ('x1',?,?,?,0,0)", (ts[:10], ts, views))
con.commit()
v7 = history.views_at_age("UCx", 7)
assert abs(v7["x1"] - 700) < 1, v7
history.record(channel, videos[:3], None)
assert history.is_tracked("UCx") and history.coverage("UCx")["days"] == 1
# Pulizia: il dato a 7 giorni resta salvato anche dopo aver eliminato le fotografie vecchie
for age in (12, 15, 16, 18):   # fotografie a 12 giorni (si tiene) e oltre le 2 settimane
    ts = (pub + timedelta(days=age)).isoformat()
    con = history._conn(); con.execute("INSERT INTO video_snapshots VALUES ('x1',?,?,?,0,0)", (ts[:10], ts, 1000 + age)); con.commit()
removed = history.prune(vacuum=True)
assert removed == 1, removed   # via solo quella a 15 giorni: entro 14 giorni si tengono, 16 e 18 sono le ultime 2
assert abs(history.views_at_age("UCx", 7)["x1"] - 700) < 1

# YouTube Analytics: regole su dati finti (inizio debole, un video che porta molti iscritti, poca ricerca)
import pandas as pd
from datetime import date
from metrics import ilpct, alpct
assert ilpct(0.8) == "l'80%" and ilpct(0.45) == "il 45%" and ilpct(0.11, True) == "L'11%" and alpct(0.82) == "all'82%"
an_videos = pd.DataFrame([{"video": v["id"], "views": v["views"], "estimatedMinutesWatched": v["views"] * 2,
                           "averageViewDuration": 120, "averageViewPercentage": 25.0,
                           "subscribersGained": 30 if v["id"] == "v5" else 2, "subscribersLost": 1,
                           "likes": 1, "comments": 1, "shares": 1} for v in videos])
ret_rows = []
for v in [x for x in videos if x["duration_s"] >= 400][:6]:
    for i in range(1, 101):
        ret_rows.append({"elapsedVideoTimeRatio": i / 100, "audienceWatchRatio": max(0.2, 0.7 - i / 60),
                         "relativeRetentionPerformance": 0.3, "video": v["id"], "duration_s": v["duration_s"]})
fake = {"start": date(2026, 9, 1), "end": date(2026, 11, 29), "errors": ["impressioni: non disponibile"],
        "videos": an_videos, "has_ctr": False, "retention": pd.DataFrame(ret_rows),
        "traffic": pd.DataFrame([{"insightTrafficSourceType": "RELATED_VIDEO", "creatorContentType": "VIDEO_ON_DEMAND", "views": 50, "estimatedMinutesWatched": 1},
                                 {"insightTrafficSourceType": "YT_SEARCH", "creatorContentType": "VIDEO_ON_DEMAND", "views": 5000, "estimatedMinutesWatched": 1},
                                 {"insightTrafficSourceType": "SUBSCRIBER", "creatorContentType": "VIDEO_ON_DEMAND", "views": 100, "estimatedMinutesWatched": 1}]),
        "subscribed": pd.DataFrame([{"subscribedStatus": "SUBSCRIBED", "views": 100, "estimatedMinutesWatched": 1},
                                    {"subscribedStatus": "UNSUBSCRIBED", "views": 900, "estimatedMinutesWatched": 1}]),
        "last28": pd.DataFrame([{"views": 10000, "estimatedMinutesWatched": 30000, "subscribersGained": 50, "subscribersLost": 10}]),
        "prev28": pd.DataFrame([{"views": 8000, "estimatedMinutesWatched": 20000, "subscribersGained": 40, "subscribersLost": 5}])}
ra = generate_report(channel, df, summarize(channel, df), comments, "", fake)
titles = [p["titolo"] for p in ra["priorities"]]
assert titles[0] == "Migliora i primi 30 secondi", titles
assert any(g["area"] == "Fidelizzazione" for g in ra["grades"]) and any(g["area"] == "Conversione" for g in ra["grades"])
assert any(i["tipo"] == "Porta iscritti" for i in ra["ideas"]), ra["ideas"]
assert ra["analytics"]["cards"] and len(ra["analytics"]["retention"]) == 6
md_a = to_markdown(channel, ra)
# Like nascosti al pubblico: senza Analytics voto "?", con Analytics interazione dai dati di Studio
hidden = [{**v, "likes": None} for v in videos]
dh = build_dataframe(hidden); sh_ = summarize(channel, dh)
assert sh_["engagement"] is None and sh_["like_nascosti"]
rh = generate_report(channel, dh, sh_, {}, "")
assert next(g for g in rh["grades"] if g["area"] == "Interazione")["voto"] == "?"
rh2 = generate_report(channel, dh, sh_, {}, "", fake)
assert next(g for g in rh2["grades"] if g["area"] == "Interazione")["voto"] in "ABCD"
assert "nan" not in to_markdown(channel, rh2)
assert "dati di YouTube Studio" in md_a

# Dove si perdono gli spettatori: curva finta di 200 secondi con un crollo tra 60 e 70 s e un momento rivisto a 120 s
from analytics import drop_analysis, average_start, mmss
pts = []
for i in range(1, 101):
    t = i * 2
    w = 0.9 - (0.35 if t > 60 else 0) * min(max((t - 60) / 10, 0), 1) - t * 0.0005
    w += 0.06 if 120 <= t < 126 else 0
    pts.append({"elapsedVideoTimeRatio": i / 100, "audienceWatchRatio": w, "relativeRetentionPerformance": 0.5,
                "video": "c1", "duration_s": 200})
da = drop_analysis(pd.DataFrame(pts))["c1"]
assert 56 <= da["drop"]["start"] <= 62 and da["drop"]["drop"] > 0.3, da["drop"]
assert any(118 <= s <= 122 for s, _ in da["rewatch"]), da["rewatch"]
assert mmss(75) == "1:15"
three = pd.concat([pd.DataFrame(pts).assign(video=f"c{j}") for j in range(3)])
assert len(average_start(drop_analysis(three))) == 61

# Link di autorizzazione generato con un client OAuth di prova (nessuna rete)
import json, analytics
analytics.DATA = Path(tempfile.mkdtemp())          # tutti i file del collegamento in una cartella temporanea
analytics.CLIENT_FILE = analytics.DATA / "client_secret.json"
analytics.TOKEN_FILE = analytics.DATA / "oauth_token.json"
analytics.PENDING_FILE = analytics.DATA / "pending_auth.json"
analytics.save_client(json.dumps({"installed": {"client_id": "x.apps.googleusercontent.com", "client_secret": "s",
    "auth_uri": "https://accounts.google.com/o/oauth2/auth", "token_uri": "https://oauth2.googleapis.com/token",
    "redirect_uris": ["http://localhost"]}}).encode())
url, state, verifier = analytics.start_auth()
assert "access_type=offline" in url and "code_challenge=" in url and "localhost%3A8765" in url
for bad, expect in [
    ("http://localhost:8765&authuser=0&as=S1:2&aes=X", "pagina intermedia"),       # indirizzo di una pagina di Google
    ("https://accounts.google.com/signin/oauth/consent?authuser=0", "pagina intermedia"),
    ("http://localhost:8765/?error=access_denied&state=" + state, "Utenti di test"),
    ("http://localhost:8765/?state=VECCHIO&code=4/abc&scope=x", "tentativo precedente"),
    ("ciao", "Non trovo il codice"),
]:
    try:
        analytics.finish_auth(bad, state, verifier)
        raise AssertionError(f"doveva fallire: {bad}")
    except ValueError as e:
        assert expect in str(e), (bad, str(e))
# Ricevitore automatico: risponde con una pagina chiara, senza mai restituire il codice nei log
import urllib.request, urllib.error
analytics.TOKEN_FILE = analytics.DATA / "oauth_token.json"
analytics.PENDING_FILE = analytics.DATA / "pending_auth.json"
url, state, verifier = analytics.start_auth()
assert analytics.PENDING_FILE.exists()
srv = analytics.callback_server(8799)
def get(path):
    try:
        with urllib.request.urlopen("http://127.0.0.1:8799" + path, timeout=5) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()
st_, body = get("/?state=VECCHIO&code=4/abc&scope=x")
assert st_ == 400 and "scaduto" in body, body
# Ritorno reale di Google: contiene iss=https://accounts.google.com e non va scambiato per una pagina intermedia
st_, body = get(f"/?state={state}&iss=https%3A%2F%2Faccounts.google.com&code=4/finto&scope=x")
assert "pagina intermedia" not in body, body
url2, state2, _ = analytics.start_auth()          # un secondo tentativo non annulla il primo
assert {state, state2} <= set(analytics._load_pending())
st_, body = get(f"/?error=access_denied&state={state}")
assert st_ == 400 and "Utenti di test" in body, body
analytics.PENDING_FILE.unlink()
st_, body = get(f"/?state={state}&code=4/abc")
assert st_ == 400 and "Nessun collegamento in corso" in body, body
srv.shutdown()

try:
    analytics.save_client(b'{"web": {}}')
    raise AssertionError("un client web doveva essere rifiutato")
except ValueError:
    pass

print(md_a)
print("\nOK")
