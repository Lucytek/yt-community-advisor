"""YouTube Analytics del proprio canale (accesso con l'account Google del proprietario).
Dà i dati che non sono pubblici: fidelizzazione, percentuale vista, iscritti per video, fonti di traffico.

Collegamento (una volta sola): client OAuth di tipo "App desktop" creato nel proprio progetto Google Cloud.
Google non accetta indirizzi di rete locale (192.168.x.x) come ritorno dopo il login, quindi si usa il
ritorno su http://localhost:8765. Un tunnel SSH dal PC del browser porta quella porta al server, dove
callback_server() completa il collegamento da solo. Senza tunnel resta il copia-incolla dell'indirizzo.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import numpy as np
import pandas as pd
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from gapi import ApiError, get

os.environ.setdefault("OAUTHLIB_INSECURE_TRANSPORT", "1")   # il ritorno su http://localhost è previsto da Google per le app desktop
os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")

DATA = Path(__file__).parent / "data"
CLIENT_FILE = DATA / "client_secret.json"
TOKEN_FILE = DATA / "oauth_token.json"
PENDING_FILE = DATA / "pending_auth.json"
PENDING_TTL = 30 * 60  # secondi di validità di un link di collegamento
SCOPES = ["https://www.googleapis.com/auth/yt-analytics.readonly",
          "https://www.googleapis.com/auth/youtube.readonly"]
REDIRECT = "http://localhost:8765/"
TRAFFIC_IT = {
    "YT_SEARCH": "Ricerca su YouTube", "RELATED_VIDEO": "Video suggeriti", "SUBSCRIBER": "Home e iscrizioni",
    "SHORTS": "Feed degli Short", "EXT_URL": "Siti esterni", "NOTIFICATION": "Notifiche", "PLAYLIST": "Playlist",
    "YT_CHANNEL": "Pagina del canale", "YT_OTHER_PAGE": "Altre pagine YouTube", "END_SCREEN": "Schermate finali",
    "NO_LINK_OTHER": "Accesso diretto", "NO_LINK_EMBEDDED": "Video incorporati", "HASHTAGS": "Hashtag",
    "ADVERTISING": "Pubblicità", "ANNOTATION": "Schede", "LIVE_REDIRECT": "Reindirizzamento live",
    "SOUND_PAGE": "Pagina audio", "VIDEO_REMIXES": "Remix", "PRODUCT_PAGE": "Pagina prodotto",
    "PROMOTED": "Promozione", "WATCH_WITH": "Guarda con",
}


def _secure_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(0o600)


# ---------------- collegamento ----------------
def has_client() -> bool:
    return CLIENT_FILE.exists()


def save_client(raw: bytes) -> None:
    cfg = json.loads(raw)
    if "installed" not in cfg:
        raise ValueError("Il file non è di un client «App desktop». Crea l'ID client OAuth scegliendo «App desktop».")
    _secure_write(CLIENT_FILE, json.dumps(cfg))


def start_auth() -> tuple[str, str, str]:
    """Restituisce (link da aprire, state, code_verifier). Lo state resta anche su file, così il
    ricevitore automatico (callback_server) può completare il collegamento senza copia-incolla."""
    flow = Flow.from_client_secrets_file(str(CLIENT_FILE), scopes=SCOPES, redirect_uri=REDIRECT,
                                         autogenerate_code_verifier=True)
    url, state = flow.authorization_url(access_type="offline", prompt="consent", include_granted_scopes="true")
    # Tutti i tentativi degli ultimi 30 minuti restano validi: aprire un nuovo link non annulla i precedenti
    pend = {s: p for s, p in _load_pending().items() if time.time() - p["ts"] < PENDING_TTL}
    pend[state] = {"verifier": flow.code_verifier, "ts": time.time()}
    _secure_write(PENDING_FILE, json.dumps(pend))
    return url, state, flow.code_verifier


def _load_pending() -> dict:
    try:
        data = json.loads(PENDING_FILE.read_text())
        return data if isinstance(data, dict) and all(isinstance(v, dict) for v in data.values()) else {}
    except (OSError, ValueError):
        return {}


_PAGE = """<!doctype html><html lang="it"><meta charset="utf-8"><title>YT Advisor</title>
<body style="font-family:system-ui,sans-serif;max-width:560px;margin:80px auto;padding:0 20px;line-height:1.5">
<h1 style="font-size:1.6rem">{icon} {title}</h1><p>{text}</p></body></html>"""


class _CallbackHandler(BaseHTTPRequestHandler):
    """Riceve il ritorno di Google su http://localhost:8765/ (arriva al server tramite il tunnel SSH)."""

    def do_GET(self):
        if urlparse(self.path).path == "/favicon.ico":
            self.send_response(404)
            self.end_headers()
            return
        q = parse_qs(urlparse(self.path).query)
        state = q.get("state", [""])[0]
        pend = {s: p for s, p in _load_pending().items() if time.time() - p["ts"] < PENDING_TTL}
        try:
            if not pend:
                raise ValueError("Nessun collegamento in corso: nell'app premi «Collega il tuo canale» e riprova.")
            if state and state not in pend and "error" not in q:
                raise ValueError("Questo link è scaduto (più di 30 minuti) o è già stato usato. Nell'app premi "
                                 "«Collega il tuo canale» e usa il nuovo link.")
            s = state if state in pend else next(iter(pend))
            finish_auth(REDIRECT.rstrip("/") + self.path, s, pend[s]["verifier"])
            body = _PAGE.format(icon="✅", title="Canale collegato",
                                text="Puoi chiudere questa scheda e tornare a YT Community Advisor: "
                                     "analizza il tuo canale per vedere i dati di YouTube Analytics.")
            status = 200
            print("Collegamento completato", flush=True)
        except Exception as e:
            body = _PAGE.format(icon="⚠️", title="Collegamento non riuscito", text=str(e))
            status = 400
            # Nel registro solo l'esito e i nomi dei parametri ricevuti, mai il codice
            print(f"Collegamento non riuscito: {e} | parametri: {sorted(q)}", flush=True)
        data = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):  # niente righe di log con il codice di autorizzazione
        pass


def callback_server(port: int = 8765) -> HTTPServer | None:
    """Avvia (una volta) il ricevitore su 127.0.0.1:8765. Solo locale: dall'esterno ci si arriva col tunnel SSH."""
    try:
        srv = HTTPServer(("127.0.0.1", port), _CallbackHandler)
    except OSError:
        return None  # già avviato da un altro processo
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def finish_auth(pasted: str, state: str, code_verifier: str) -> None:
    """Accetta l'indirizzo completo della pagina finale oppure solo il codice (4/0…)."""
    pasted = pasted.strip().strip('"').strip()
    q = parse_qs(urlparse(pasted).query) if "://" in pasted else {}
    if "error" in q:
        err = q["error"][0]
        raise ValueError("Google ha negato l'accesso" + (
            ": hai premuto «Annulla», oppure l'account non è tra gli «Utenti di test» del progetto "
            "(Google Auth Platform → Pubblico)." if err == "access_denied" else f" ({err})."))
    host = urlparse(pasted).netloc.lower() if "://" in pasted else ""
    # Si guarda il dominio, non il testo: il ritorno valido contiene anche iss=https://accounts.google.com
    if host.endswith("accounts.google.com") or (pasted.startswith("http") and "code" not in q):
        raise ValueError("Questo è l'indirizzo di una pagina intermedia di Google, non di quella finale. "
                         "Torna nella pagina di Google e premi «Continua» fino in fondo: solo l'ultimo passaggio "
                         "porta nell'indirizzo «?state=…&code=…».")
    flow = Flow.from_client_secrets_file(str(CLIENT_FILE), scopes=SCOPES, redirect_uri=REDIRECT,
                                         state=state, code_verifier=code_verifier)
    if "code" in q:
        if q.get("state", [state])[0] != state:
            raise ValueError("Questo indirizzo viene da un tentativo precedente. Premi «Annulla», poi di nuovo "
                             "«Collega il tuo canale» e usa il nuovo link.")
        flow.fetch_token(code=q["code"][0])
    elif re.fullmatch(r"4/[\w\-]+", pasted):
        flow.fetch_token(code=pasted)
    else:
        raise ValueError("Non trovo il codice. Incolla l'indirizzo completo della pagina finale "
                         "(inizia con http://localhost:8765/?state=).")
    _secure_write(TOKEN_FILE, flow.credentials.to_json())
    PENDING_FILE.unlink(missing_ok=True)


def credentials() -> Credentials | None:
    if not TOKEN_FILE.exists():
        return None
    creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
    if not creds.valid and creds.refresh_token:
        creds.refresh(Request())
        _secure_write(TOKEN_FILE, creds.to_json())
    return creds if creds.valid else None


def disconnect() -> None:
    TOKEN_FILE.unlink(missing_ok=True)


def connected_channel() -> dict | None:
    """Il canale dell'account collegato, oppure None. Solleva l'errore se il collegamento è scaduto."""
    creds = credentials()
    if not creds:
        return None
    items = get("youtube", "channels", {"part": "snippet", "mine": "true"}, creds=creds).get("items", [])
    return {"id": items[0]["id"], "title": items[0]["snippet"]["title"]} if items else None


# ---------------- dati ----------------
def _query(creds, start: date, end: date, **kw) -> pd.DataFrame:
    res = get("youtubeAnalytics", "reports",
              {"ids": "channel==MINE", "startDate": start.isoformat(), "endDate": end.isoformat(), **kw}, creds=creds)
    cols = [h["name"] for h in res.get("columnHeaders", [])]
    return pd.DataFrame(res.get("rows", []), columns=cols)


def fetch(videos: pd.DataFrame, days: int = 90, retention_videos: int = 15) -> dict:
    """videos: dataframe del canale (id, duration_s, is_short, published_at, age_days).
    Restituisce i dati di Analytics degli ultimi 'days' giorni. Le parti non disponibili restano vuote."""
    creds = credentials()
    api = creds  # le chiamate dirette usano le credenziali OAuth
    end = date.today() - timedelta(days=1)          # i dati di oggi non sono ancora completi
    start = end - timedelta(days=days - 1)
    out: dict = {"start": start, "end": end, "errors": []}

    def safe(name, fn):
        try:
            return fn()
        except ApiError as e:
            out["errors"].append(f"{name}: {e.message}")
            return pd.DataFrame()

    # Per video: fidelizzazione media, iscritti, condivisioni
    out["videos"] = safe("video", lambda: _query(
        api, start, end, dimensions="video", sort="-views", maxResults=200,
        metrics="views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,"
                "subscribersGained,subscribersLost,likes,comments,shares"))
    # Impressioni e CTR: spesso non supportati dall'API ("query not supported") -> si va avanti senza, in silenzio
    try:
        ctr = _query(api, start, end, dimensions="video", sort="-videoThumbnailImpressions", maxResults=200,
                     metrics="videoThumbnailImpressions,videoThumbnailImpressionsClickRate")
    except ApiError:
        ctr = pd.DataFrame()
    if len(ctr) and len(out["videos"]):
        out["videos"] = out["videos"].merge(ctr, on="video", how="left")
    out["has_ctr"] = "videoThumbnailImpressionsClickRate" in out["videos"].columns
    # Fonti di traffico, separate tra Short e video normali
    out["traffic"] = safe("traffico", lambda: _query(
        api, start, end, dimensions="insightTrafficSourceType,creatorContentType", metrics="views,estimatedMinutesWatched"))
    # Iscritti / non iscritti
    out["subscribed"] = safe("iscritti", lambda: _query(
        api, start, end, dimensions="subscribedStatus", metrics="views,estimatedMinutesWatched"))
    # Totali: ultimi 28 giorni contro i 28 precedenti
    m = "views,estimatedMinutesWatched,subscribersGained,subscribersLost"
    e1 = end
    s1 = e1 - timedelta(days=27)
    out["last28"] = safe("totali", lambda: _query(api, s1, e1, metrics=m))
    out["prev28"] = safe("totali", lambda: _query(api, s1 - timedelta(days=28), s1 - timedelta(days=1), metrics=m))

    # Curva di fidelizzazione dei video normali più recenti, usciti da almeno 7 giorni e con abbastanza
    # spettatori (con poche visualizzazioni la curva è rumorosa)
    rows = []
    cand = videos[(~videos["is_short"]) & (videos["age_days"] >= 7) & (videos["duration_s"] >= 60)
                  & (videos["views"] >= 300)].head(retention_videos)
    for v in cand.itertuples():
        r = safe("fidelizzazione", lambda: _query(
            api, v.published_at.date(), end, dimensions="elapsedVideoTimeRatio", filters=f"video=={v.id}",
            metrics="audienceWatchRatio,relativeRetentionPerformance"))
        if len(r):
            r["video"] = v.id
            r["duration_s"] = v.duration_s
            rows.append(r)
    out["retention"] = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()
    return out


def mmss(sec: float) -> str:
    sec = int(round(sec))
    return f"{sec // 60}:{sec % 60:02d}"


def drop_analysis(ret: pd.DataFrame) -> dict[str, dict]:
    """Per ogni video, dalla curva di fidelizzazione:
    - il tratto in cui si perdono più spettatori (finestra di almeno 5 secondi, escluso il finale);
    - i momenti che il pubblico torna a rivedere (la curva risale);
    - gli spettatori presenti a 5, 15 e 30 secondi.
    audienceWatchRatio può superare 1 quando un punto viene rivisto: per le quote si limita a 1."""
    out = {}
    if ret.empty:
        return out
    for vid, g in ret.groupby("video"):
        g = g.sort_values("elapsedVideoTimeRatio")
        dur = float(g["duration_s"].iloc[0])
        t = (g["elapsedVideoTimeRatio"] * dur).to_numpy()
        w = g["audienceWatchRatio"].to_numpy(dtype=float)
        if len(w) < 10:
            continue
        step = dur / len(w)
        k = max(1, int(round(max(5.0, 0.05 * dur) / step)))       # ampiezza della finestra, in punti
        last = int(len(w) * 0.95) - k                                # il calo finale (schermata finale) è normale
        best_i, best_drop = 0, 0.0
        for i in range(max(last, 1)):
            d = w[i] - w[i + k]
            if d > best_drop:
                best_i, best_drop = i, d
        # La curva parte da 1 all'istante 0: anche il primissimo tratto conta come perdita
        first_loss = 1 - min(w[0], 1.0)
        if first_loss > best_drop:
            drop = {"start": 0.0, "end": float(t[0]), "drop": first_loss}
        else:
            drop = {"start": float(t[best_i]), "end": float(t[best_i + k]), "drop": float(best_drop)}
        rises = [(float(t[i + 1]), float(w[i + 1] - w[i])) for i in range(len(w) - 1)
                 if 0.05 * dur < t[i] < 0.95 * dur and w[i + 1] - w[i] >= 0.03]
        rewatch = [r for r in sorted(rises, key=lambda r: -r[1])][:2]
        out[vid] = {
            "duration": dur, "drop": drop, "rewatch": sorted(rewatch),
            "at": {s: float(min(np.interp(s, t, w, left=1.0), 1.0)) for s in (5, 15, 30)},
            "curve": pd.DataFrame({"secondi": t, "spettatori": np.minimum(w, 1.5) * 100}),
        }
    return out


def average_start(drops: dict[str, dict], seconds: int = 60) -> pd.DataFrame:
    """Curva media dei primi 'seconds' secondi, sui video che durano almeno così."""
    curves = []
    for d in drops.values():
        if d["duration"] >= seconds:
            c = d["curve"]
            curves.append(np.interp(np.arange(seconds + 1), np.r_[0, c["secondi"]], np.r_[100, c["spettatori"]]))
    if len(curves) < 3:
        return pd.DataFrame()
    return pd.DataFrame({"secondi": np.arange(seconds + 1), "spettatori": np.median(np.vstack(curves), axis=0),
                         "video": len(curves)})


def retention_at(ret: pd.DataFrame, seconds: float = 30) -> pd.DataFrame:
    """Per ogni video: quota di spettatori ancora presenti dopo 'seconds' secondi e a metà video."""
    if ret.empty:
        return pd.DataFrame()
    rows = []
    for vid, g in ret.groupby("video"):
        g = g.sort_values("elapsedVideoTimeRatio")
        dur = g["duration_s"].iloc[0]
        x = min(seconds / dur, 1.0)
        at = float(g.iloc[(g["elapsedVideoTimeRatio"] - x).abs().argsort()[:1]]["audienceWatchRatio"].iloc[0])
        mid = float(g.iloc[(g["elapsedVideoTimeRatio"] - 0.5).abs().argsort()[:1]]["audienceWatchRatio"].iloc[0])
        rel = float(g.iloc[(g["elapsedVideoTimeRatio"] - x).abs().argsort()[:1]]["relativeRetentionPerformance"].iloc[0])
        rows.append({"video": vid, "at_30s": min(at, 1.0), "at_half": min(mid, 1.0), "rel_30s": rel})
    return pd.DataFrame(rows)
