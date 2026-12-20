"""Metriche sui video del canale: interazione, punteggio rispetto al periodo, fasce orarie,
argomenti dei titoli e test di affidabilità."""
from __future__ import annotations

import re
from functools import lru_cache

import numpy as np
import pandas as pd

SHORT_MAX_S = 180          # usato solo se la playlist degli Short non è disponibile
MIN_AGE_DAYS = 3           # i video più giovani hanno numeri ancora incompleti
MIN_V7_VIDEOS = 10         # video con dati a 7 giorni necessari per usare lo storico
WEEKDAYS_IT = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
SLOTS = [("notte", 0, 6), ("mattina", 6, 12), ("pomeriggio", 12, 18), ("sera", 18, 24)]

STOPWORDS = set("""
a ad al alla alle allo ai agli all anche ancora che chi ci col come con contro cosa cose da dal dalla dalle dai dagli
dei del della delle dello degli di dove e ed è era fa fare gli ha hai ho i il in io la le lei li lo loro lui ma me mi
mia mio ne nei nel nella nelle no noi non o od per perché più poi può quale quando quanto quella quelle quello questa
queste questo se sei si sia siamo sono su sua sue suo sul sulla sui tra tu tua tuo tutti tutto tutte un una uno vi
voi già molto sempre solo ogni the and for you your with this that are was what how why not but all can have just
from out get new more about when they them his her its our one two who will would like of to in on at is it my
video videos shorts short official ufficiale ep episodio puntata parte part
ti te cos vs dico penso finalmente volta oggi ora prima dopo mai davvero proprio quasi senza così cosi tipo
fatto fatti fatta nuovo nuova nuovi ecco qui qua chiesto vostro vostra nostro nostra essere avere
potrebbe potrebbero possono deve devono dovrebbe vuole vogliono sarà saranno stato stata stati sembra arriva
arrivano dice dicono parla parlano succede cambia torna tornano spiega serve servono resta restano diventa
""".split())
INNER_OK = {"di", "del", "della", "dei", "delle", "al", "alla", "alle", "ai", "allo", "con", "in", "e", "da", "of", "and"}


# ---------------- formato numeri e testi ----------------
def num(x, dec: int = 1) -> str:
    """Numero in stile italiano: 20,4 mila · 2,9 mln · 1.234."""
    if x is None or pd.isna(x):
        return "n/d"
    x = float(x)
    if abs(x) >= 1e9:
        return f"{x / 1e9:.{dec}f} mld".replace(".", ",")
    if abs(x) >= 1e6:
        return f"{x / 1e6:.{dec}f} mln".replace(".", ",")
    if abs(x) >= 1e4:
        return f"{x / 1e3:.{dec}f} mila".replace(".", ",")
    return f"{x:,.0f}".replace(",", ".")


def pct(x, dec: int = 1) -> str:
    return f"{x:.{dec}f}%".replace(".", ",")


def dec(x, d: int = 1) -> str:
    return f"{x:.{d}f}".replace(".", ",")


def _elided(n: int) -> bool:
    # Si legge con una vocale iniziale: uno, otto, undici, ottanta…
    return n in (1, 8, 11) or 80 <= n <= 89


def ilpct(frac: float, cap: bool = False) -> str:
    """Percentuale con l'articolo giusto: «l'80%», «l'11%», «il 45%»."""
    n = round(frac * 100)
    art = ("L'" if cap else "l'") if _elided(n) else ("Il " if cap else "il ")
    return f"{art}{n}%"


def alpct(frac: float) -> str:
    """«all'80%», «al 45%»."""
    n = round(frac * 100)
    return f"{'all' + chr(39) if _elided(n) else 'al '}{n}%"


def times(x) -> str:
    """Rapporto leggibile: '3 volte', '1,5 volte'."""
    return (f"{x:.0f}" if x >= 3 else dec(x)) + " volte"


def clean_title(t: str) -> str:
    """Titolo leggibile: senza #hashtag, emoji e TUTTO MAIUSCOLO."""
    t = re.sub(r"#\w+", "", t)
    t = re.sub(r"[^\w\s,.:;!?'’«»\"()\-–—&/+%€]", "", t)
    t = re.sub(r"\s+", " ", t).strip(" -–—|:")
    letters = [c for c in t if c.isalpha()]
    if letters and sum(c.isupper() for c in letters) / len(letters) > 0.4:
        words = [w if (len(w) <= 3 and w.isupper()) else w.lower() for w in t.split()]
        t = " ".join(words)
        t = t[:1].upper() + t[1:]
    return t


def short(text: str, n: int = 60) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= n else text[: n - 1].rsplit(" ", 1)[0] + "…"


# ---------------- affidabilità ----------------
def pvalue(a, b, n: int = 3000) -> float:
    """Test di permutazione: probabilità che la differenza tra le mediane (in scala logaritmica)
    dei gruppi a e b sia dovuta al caso. Piccolo = differenza affidabile."""
    a = np.log(np.clip(np.asarray(a, float), 1e-3, None))
    b = np.log(np.clip(np.asarray(b, float), 1e-3, None))
    if len(a) < 2 or len(b) < 2:
        return 1.0
    obs = abs(np.median(a) - np.median(b))
    pool, k = np.concatenate([a, b]), len(a)
    perms = np.random.default_rng(0).permuted(np.tile(pool, (n, 1)), axis=1)
    diffs = np.abs(np.median(perms[:, :k], axis=1) - np.median(perms[:, k:], axis=1))
    return (int((diffs >= obs - 1e-12).sum()) + 1) / (n + 1)


def reliability(p: float) -> str | None:
    return "alta" if p < 0.05 else "media" if p < 0.15 else None


# ---------------- dataframe ----------------
def format_of(duration_s: int, is_live: bool, is_short: bool) -> str:
    if is_live:
        return "Live"
    if is_short:
        return "Short"
    if duration_s <= 8 * 60:
        return "Video brevi (fino a 8 min)"
    if duration_s <= 20 * 60:
        return "Video medi (8-20 min)"
    return "Video lunghi (oltre 20 min)"


def _slot(hour: int) -> str:
    return next(name for name, a, b in SLOTS if a <= hour < b)


def build_dataframe(videos: list[dict], short_ids: set[str] | None = None,
                    views_7d: dict[str, float] | None = None) -> pd.DataFrame:
    """short_ids: ID degli Short dalla playlist ufficiale (None = stima dalla durata).
    views_7d: visualizzazioni a 7 giorni dallo storico, per confronti a parità di età."""
    df = pd.DataFrame(videos)
    if df.empty:
        return df
    df = df.sort_values("published_at", ascending=False).reset_index(drop=True)
    df["likes_f"] = df["likes"].fillna(0)
    df["comments_f"] = df["comments"].fillna(0)
    views = df["views"].clip(lower=1)
    df["engagement_rate"] = (df["likes_f"] + df["comments_f"]) / views * 100
    df["comment_rate"] = df["comments_f"] / views * 1000          # commenti ogni 1.000 visualizzazioni
    df["views_per_day"] = df["views"] / df["age_days"]
    df["is_short"] = (df["id"].isin(short_ids) if short_ids is not None
                      else df["duration_s"] <= SHORT_MAX_S) & ~df["is_live"]
    df["format"] = [format_of(d, l, s) for d, l, s in zip(df["duration_s"], df["is_live"], df["is_short"])]
    local = df["published_at"].dt.tz_convert("Europe/Rome")
    df["weekday"] = local.dt.weekday.map(lambda i: WEEKDAYS_IT[i])
    df["hour"] = local.dt.hour
    df["slot"] = df["hour"].map(_slot)
    df["mature"] = df["age_days"] >= MIN_AGE_DAYS
    df["nice_title"] = df["title"].map(clean_title)
    df["outlier"] = _relative(df, "views")
    df["views_7d"] = df["id"].map(views_7d or {})
    # Punteggio usato nelle analisi: a parità di età (7 giorni) quando lo storico basta, altrimenti
    # rispetto ai video dello stesso periodo. Sempre separato tra Short e video normali.
    df["score"] = df["outlier"]
    df["score_method"] = "periodo"
    for is_short, g in df.groupby("is_short"):
        has = g[g["views_7d"].notna()]
        if len(has) >= MIN_V7_VIDEOS:
            rel = _relative(has, "views_7d")
            df.loc[g.index, "score"] = np.nan
            df.loc[has.index, "score"] = rel
            df.loc[g.index, "score_method"] = "7 giorni"
    return df


def _relative(df: pd.DataFrame, col: str, window: int = 5) -> pd.Series:
    """Come il punteggio outlier di vidIQ: valore del video diviso il valore tipico dei video
    vicini nel tempo (±5) dello stesso tipo (Short / non Short)."""
    scores = pd.Series(1.0, index=df.index)
    for _, g in df.groupby("is_short"):
        g = g.sort_values("published_at")
        idx, vals = list(g.index), g[col].astype(float).tolist()
        group_median = max(float(g[col].median()), 1)
        for i, ix in enumerate(idx):
            neigh = vals[max(0, i - window): i] + vals[i + 1: i + 1 + window]
            base = float(np.median(neigh)) if len(neigh) >= 3 else group_median
            scores[ix] = vals[i] / max(base, 1)
    return scores


def scored(df: pd.DataFrame) -> pd.DataFrame:
    """Video su cui il punteggio è affidabile: maturi e con punteggio calcolato."""
    return df[df["mature"] & df["score"].notna()]


# ---------------- argomenti dei titoli ----------------
def _tokens(title: str) -> list[str]:
    return re.findall(r"[a-zà-ü0-9]+", clean_title(title).lower())


@lru_cache(maxsize=20000)
def _lemma(w: str) -> str:
    """Radice della parola, per contare insieme singolare e plurale senza dizionari (risparmia ~45 MB di RAM):
    "ricetta"/"ricette" -> "ricett", "videogioco"/"videogiochi" -> "videogioc", "songs" -> "song"."""
    w = w.lower()
    if len(w) < 5 or w.isdigit():
        return w
    if w.endswith("ies") and len(w) > 5:                 # inglese: stories -> stori
        return w[:-3] + "i"
    if w.endswith("s") and not w.endswith("ss"):        # inglese: songs -> song
        w = w[:-1]
    if w[-1] in "aeiouàèéìòù":                         # italiano: via la vocale finale
        w = w[:-1]
    if w.endswith(("ch", "gh")):                        # giochi -> gioc, come gioco
        w = w[:-1]
    return w


def _phrases(tokens: list[str], banned: set[str]) -> dict[str, str]:
    """Frasi di 1-3 parole che non iniziano né finiscono con parole vuote.
    Restituisce {chiave con le forme base: frase come scritta}."""
    out = {}
    for n in (1, 2, 3):
        for i in range(len(tokens) - n + 1):
            p = tokens[i:i + n]
            if p[0] in STOPWORDS or p[-1] in STOPWORDS or any(w in banned for w in p):
                continue
            # All'interno ammessi solo collegamenti tipici dei nomi ("pasta al forno", "discorsi in osteria")
            if any(w in STOPWORDS and w not in INNER_OK for w in p[1:-1]):
                continue
            if p[0].isdigit() or p[-1].isdigit() or (n == 1 and len(p[0]) < 5):
                continue
            key = " ".join(w if w in STOPWORDS else _lemma(w) for w in p)
            out.setdefault(key, " ".join(p))
    return out


def topic_performance(df: pd.DataFrame, channel_title: str) -> pd.DataFrame:
    """Argomenti ricorrenti in titoli e tag, con quanto rendono e quanto è affidabile il dato."""
    d = scored(df)
    if len(d) < 8:
        return pd.DataFrame()
    # Il nome del canale non è un argomento ("GialloZafferano" -> giallo, zafferano)
    banned = set(_tokens(re.sub(r"([a-zà-ü])([A-Z])", r"\1 \2", channel_title))) | set(_tokens(channel_title))
    rows = []
    for v in d.itertuples():
        found = _phrases(_tokens(v.title), banned)
        for tag in (v.tags or [])[:30]:
            for k, s in _phrases(_tokens(tag), banned).items():
                found.setdefault(k, s)
        rows += [(k, s, v.id, v.score) for k, s in found.items()]
    if not rows:
        return pd.DataFrame()
    r = pd.DataFrame(rows, columns=["key", "surface", "id", "score"])
    min_support = 3 if len(d) >= 20 else 2
    g = r.groupby("key").agg(n=("id", "nunique"), score=("score", "median"),
                             surface=("surface", lambda s: s.value_counts().index[0]),
                             ids=("id", lambda s: frozenset(s))).reset_index()
    g = g[(g["n"] >= min_support) & (g["n"] <= len(d) * 0.6)]  # escludi parole presenti ovunque
    g["words"] = g["key"].str.count(" ") + 1
    # Preferisci la frase più lunga quando copre gli stessi video ("cavolo nero" invece di "cavolo")
    g = g.sort_values(["words", "n"], ascending=False)
    chosen, sets = [], []
    for row in g.itertuples():
        if any(len(row.ids & s) / len(row.ids | s) >= 0.6 for s in sets):
            continue
        chosen.append(row)
        sets.append(row.ids)
    if not chosen:
        return pd.DataFrame()
    out = pd.DataFrame(chosen)
    score_by_id = d.set_index("id")["score"]
    # sorted: l'ordine di un insieme cambia a ogni avvio, e con lui il risultato del test a campione
    out["p"] = [pvalue(score_by_id[sorted(ids)], score_by_id.drop(sorted(ids))) for ids in out["ids"]]
    out["affidabilita"] = out["p"].map(reliability)
    out = out[out["affidabilita"].notna()].sort_values("score", ascending=False)
    # Ripristina le maiuscole come appaiono nei titoli ("PC gaming" e non "pc gaming")
    titles = " | ".join(d["nice_title"])

    def original_case(p: str) -> str:
        m = re.search(r"(?<!\w)" + r"\W+".join(map(re.escape, p.split())) + r"(?!\w)", titles, re.IGNORECASE)
        return re.sub(r"\s*[-–—|:]+\s*", " ", m.group(0)) if m else p
    out["phrase"] = out["surface"].map(original_case)
    return out


# ---------------- confronti per gruppo ----------------
def group_effect(df: pd.DataFrame, col: str, min_n: int = 3) -> pd.DataFrame:
    """Per giorni e fasce orarie: punteggio tipico del gruppo (1 = come al solito) e
    affidabilità della differenza rispetto a tutti gli altri video."""
    d = scored(df)
    rows = []
    for name, g in d.groupby(col):
        if len(g) < min_n or len(g) == len(d):
            continue
        p = pvalue(g["score"], d.loc[d[col] != name, "score"])
        rows.append({col: name, "n": len(g), "score": float(g["score"].median()), "p": p,
                     "affidabilita": reliability(p) or ""})   # "" e non None: nei DataFrame None diventa NaN (che risulta vero)
    return pd.DataFrame(rows).set_index(col).sort_values("score", ascending=False) if rows else pd.DataFrame()


def format_stats(df: pd.DataFrame, min_n: int = 3) -> pd.DataFrame:
    """Confronto tra i formati NON Short (le visualizzazioni degli Short si contano in modo diverso
    e non sono confrontabili con quelle dei video normali)."""
    d = df[df["mature"] & ~df["is_short"] & ~df["is_live"]]
    g = d.groupby("format").agg(n=("id", "count"), views=("views", "median"),
                                eng=("engagement_rate", "median"), cmt=("comment_rate", "median"))
    g = g[g["n"] >= min_n].sort_values("views", ascending=False)
    if len(g) >= 2:
        best = g.index[0]
        g["p_best"] = pvalue(d.loc[d["format"] == best, "views"], d.loc[d["format"] != best, "views"])
    return g


def summarize(channel: dict, df: pd.DataFrame) -> dict:
    if df.empty:
        return {"video_analizzati": 0}
    d = df[df["mature"]] if df["mature"].sum() >= 5 else df
    span_days = max((df["published_at"].max() - df["published_at"].min()).days, 1)
    gaps = df["published_at"].sort_values().diff().dt.total_seconds().dropna() / 86400
    # Andamento: punteggio a parità di età se c'è lo storico, altrimenti visualizzazioni dei video
    # usciti da almeno 2 settimane (i più giovani stanno ancora crescendo)
    t = df[df["age_days"] >= 14]
    recent, older = t.head(10), t.iloc[10:]
    trend = None
    if len(recent) == 10 and len(older) >= 5:
        trend = {"recenti": float(recent["views"].median()), "precedenti": float(older["views"].median()),
                 "p": pvalue(recent["views"], older["views"])}
    shorts, longs = d[d["is_short"]], d[~d["is_short"] & ~d["is_live"]]
    return {
        "video_analizzati": len(df),
        "video_a_settimana": len(df) / span_days * 7 if len(df) > 1 else 0,
        "regolarita": float(gaps.std() / gaps.mean()) if len(gaps) >= 3 and gaps.mean() > 0 else None,
        "giorni_da_ultimo": float(df["age_days"].min()),
        "views": float(d["views"].median()),
        # Se il canale nasconde i like sulla maggior parte dei video, l'interazione pubblica non è calcolabile
        "like_nascosti": bool(df["likes"].notna().mean() < 0.5),
        "engagement": float(d["engagement_rate"].median()) if df["likes"].notna().mean() >= 0.5 else None,
        "commenti_1000": float(d["comment_rate"].median()),
        "views_per_iscritto": (float((longs if len(longs) >= 5 else d)["views"].median()) / channel["subscribers"]
                               if channel["subscribers"] else None),
        "trend": trend,
        "quota_short": float(df["is_short"].mean()),
        "short": {"n": len(shorts), "views": float(shorts["views"].median()), "eng": float(shorts["engagement_rate"].median()),
                  "cmt": float(shorts["comment_rate"].median())} if len(shorts) >= 3 else None,
        "lunghi": {"n": len(longs), "views": float(longs["views"].median()), "eng": float(longs["engagement_rate"].median()),
                   "cmt": float(longs["comment_rate"].median())} if len(longs) >= 3 else None,
        "metodo": "7 giorni" if (df["score_method"] == "7 giorni").any() else "periodo",
    }
