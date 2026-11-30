"""Motore di regole: trasforma i dati del canale in una pagella, tre priorità e idee video.
Gratuito e locale. Ogni consiglio nasce da un dato, lo cita e mostra quanto è affidabile."""
from __future__ import annotations

import re
from collections import Counter

import pandas as pd

from metrics import (STOPWORDS, dec, format_stats, group_effect, alpct, ilpct, num, pct, pvalue,
                     reliability, scored, short, times, topic_performance)

# Engagement mediano (like + commenti / visualizzazioni) per fascia di iscritti.
# Fonte: mediane pubblicate da AWISEE (2026); valore intermedio stimato per 50-100 mila.
ENGAGEMENT_BENCHMARK = [(10_000, 5.2), (50_000, 3.7), (100_000, 2.9), (500_000, 2.1), (float("inf"), 1.4)]

FMT = {  # formato -> ("sugli …", "agli …", "Gli …", "degli …")
    "Short": ("sugli Short", "agli Short", "Gli Short", "degli Short"),
    "Video brevi (fino a 8 min)": ("sui video brevi (fino a 8 min)", "ai video brevi (fino a 8 min)",
                                   "I video brevi (fino a 8 min)", "dei video brevi (fino a 8 min)"),
    "Video medi (8-20 min)": ("sui video medi (8-20 min)", "ai video medi (8-20 min)", "I video medi (8-20 min)",
                              "dei video medi (8-20 min)"),
    "Video lunghi (oltre 20 min)": ("sui video lunghi (oltre 20 min)", "ai video lunghi (oltre 20 min)",
                                    "I video lunghi (oltre 20 min)", "dei video lunghi (oltre 20 min)"),
    "Live": ("sulle dirette", "alle dirette", "Le dirette", "delle dirette"),
}

GRADE_LABEL = {"A": "Ottimo", "B": "Buono", "C": "Da migliorare", "D": "Debole", "?": "Non disponibile"}

# Solo frasi rivolte al creator per chiedere un contenuto ("quando parla di…" non è una richiesta)
REQUEST_RE = re.compile(
    r"(?:fai(?:resti)? un video|fate un video|potresti (?:fare|parlare|portare|spiegare)|"
    r"(?:puoi|potete|potreste) (?:fare|parlare|portare|spiegare)|faresti (?:un video|una puntata)|"
    r"(?:mi piacerebbe|vorrei|vorremmo) (?:vedere|un video)|ci vorrebbe un video|aspetto un video|"
    r"(?:nel )?prossimo video|tutorial su|"
    r"make a video|can you (?:do|make|talk)|please (?:do|make))\s*(.*)", re.IGNORECASE)
LEADING_FILLER = re.compile(
    r"^(?:(?:un|una|il|lo|la|i|gli|le)\s+)?(?:video\s+)?(?:anche\s+)?"
    r"(?:su|sul|sullo|sulla|sui|sugli|sulle|di|del|dello|della|dei|degli|delle|con|con il|con la|"
    r"con i|con le|riguardo|su come|about|on)\s+", re.IGNORECASE)
URL_RE = re.compile(r"https?://|www\.")
# Domande rivolte al creator: hanno la precedenza sugli aneddoti con un punto di domanda
DIRECT_Q = re.compile(r"\b(?:hai|avete|potresti|puoi|sai|sapete|usi|usate|consigli|consigliate|pensi|pensate|"
                      r"come (?:fai|fate|si)|quale|quali|quanto|quanta|quanti|dove|perch[eé]|"
                      r"do you|can you|what|which|how)\b", re.IGNORECASE)


def _grade(value: float, a: float, b: float, c: float) -> str:
    return "A" if value >= a else "B" if value >= b else "C" if value >= c else "D"


def _benchmark(subs: int | None) -> float:
    subs = subs or 0
    return next(v for limit, v in ENGAGEMENT_BENCHMARK if subs < limit)


def _fact(text: str, aff: str | None) -> dict:
    return {"testo": text, "affidabilita": aff}


# ---------------- commenti ----------------
def analyze_comments(comments: dict[str, list[dict]], channel_id: str = "") -> dict:
    # Esclude i commenti del canale stesso (es. il commento fissato con un link)
    all_c = [c for cs in comments.values() for c in cs if c.get("author_id") != channel_id]
    requests, questions = [], []
    for c in all_c:
        text = c["text"].strip()
        if URL_RE.search(text):
            continue
        m = REQUEST_RE.search(text)
        if m:
            topic = re.split(r"[.!?\n,;]|\s+(?:perché|perche|così|cosi|che ne)\s", m.group(1))[0].strip()
            topic = LEADING_FILLER.sub("", topic).strip(" ,:;-\"'«»")
            words = re.findall(r"[a-zà-ü]{4,}", topic.lower())
            letters = sum(ch.isalpha() or ch.isspace() for ch in topic) / max(len(topic), 1)
            if (2 <= len(topic.split()) <= 10 and letters >= 0.85
                    and any(w not in STOPWORDS for w in words)
                    and not re.match(r"(?:se|ma|che|non|perch[eé])\b", topic, re.IGNORECASE)):
                requests.append({**c, "topic": topic[:1].lower() + topic[1:]})
                continue
        q = re.search(r"[^.!?\n]{20,180}\?", text)
        if q:
            questions.append({**c, "question": q.group(0).strip()})
    # Temi: coppie di parole che tornano in almeno 3 commenti diversi
    pairs = Counter()
    for c in all_c:
        w = re.findall(r"[a-zà-ü]+", c["text"].lower())
        pairs.update({f"{a} {b}" for a, b in zip(w, w[1:])
                      if a not in STOPWORDS and b not in STOPWORDS and len(a) > 3 and len(b) > 3})

    def direct(c):
        return bool(DIRECT_Q.search(c["question"])) and not re.search(r"[\"«»“”]", c["question"])
    return {
        "total": len(all_c),
        "requests": sorted(requests, key=lambda c: c["likes"], reverse=True),
        "questions": sorted(questions, key=lambda c: (direct(c), c["likes"]), reverse=True),
        "topics": [(p, n) for p, n in pairs.most_common(6) if n >= max(3, len(all_c) // 100)],
        "avg_replies": sum(c["replies"] for c in all_c) / len(all_c) if all_c else 0,
    }


# ---------------- report ----------------
def generate_report(channel: dict, df: pd.DataFrame, s: dict, comments: dict, goal: str = "",
                    analytics: dict | None = None) -> dict:
    subs = channel.get("subscribers")
    bench = _benchmark(subs)
    fmt = format_stats(df)                       # solo video normali: confrontabili tra loro
    days = group_effect(df, "weekday")
    slots = group_effect(df, "slot")
    topics = topic_performance(df, channel["title"])
    good_topics = topics[topics["score"] >= 1.4].head(3) if len(topics) else topics
    bad_topics = topics[topics["score"] <= 0.7].tail(2) if len(topics) else topics
    ca = analyze_comments(comments, channel["id"])
    d = scored(df)
    outliers = d[d["score"] >= 2].sort_values("score", ascending=False)
    long_df = df[~df["is_short"] & ~df["is_live"]]
    long_share = long_df["format"].value_counts(normalize=True)

    # ---- Pagella ----
    grades = []
    eng, eng_src = s["engagement"], "pubblici"
    av = analytics.get("videos") if analytics else None
    if eng is None and av is not None and len(av) and av["views"].sum() >= 300:
        # Like nascosti al pubblico: YouTube Studio li conosce (ultimi 90 giorni, like netti mai sotto zero)
        eng = float((av["likes"].clip(lower=0) + av["comments"].clip(lower=0)).sum() / av["views"].sum() * 100)
        eng_src = "studio"
    eng_ratio = eng / bench if eng is not None else None
    if eng is not None:
        grades.append({
            "area": "Interazione", "voto": _grade(eng_ratio, 1.3, 0.9, 0.6), "valore": pct(eng),
            "nota": f"Media per la tua fascia: {pct(bench)}",
            "info": "Like più commenti, divisi per le visualizzazioni. Confronto con la mediana dei canali con un numero "
                    "simile di iscritti." + (" Calcolata con i dati di YouTube Studio degli ultimi 90 giorni, perché i like "
                                             "sono nascosti al pubblico." if eng_src == "studio" else "")})
    else:
        grades.append({
            "area": "Interazione", "voto": "?", "valore": "like nascosti",
            "nota": "Collega YouTube Analytics per calcolarla",
            "info": "Il canale nasconde il numero dei like sulla maggior parte dei video, quindi l'interazione non si può "
                    "calcolare dai dati pubblici. Con YouTube Analytics collegato si usano i like veri."})
    grades.append({
        "area": "Commenti", "voto": _grade(s["commenti_1000"], 5, 2, 1), "valore": dec(s["commenti_1000"]),
        "nota": "Ogni 1.000 visualizzazioni",
        "info": "Commenti ricevuti ogni 1.000 visualizzazioni: misura quanto il pubblico partecipa. Sotto 1 è poco, sopra 5 è molto."})
    freq = s["video_a_settimana"]
    cons = 4 if freq >= 1 else 3 if freq >= 0.5 else 2 if freq >= 0.25 else 1
    irregular = s["regolarita"] is not None and s["regolarita"] > 1.2 and freq < 2  # chi pubblica ogni giorno è regolare comunque
    if irregular:
        cons -= 1
    if s["giorni_da_ultimo"] > 30:
        cons = 1
    grades.append({
        "area": "Costanza", "voto": "DCBA"[max(cons, 1) - 1], "valore": f"{dec(freq)} a sett.",
        "nota": "Video a settimana" + (f" · ultimo {int(s['giorni_da_ultimo'])} giorni fa" if s["giorni_da_ultimo"] >= 7 else ""),
        "info": "Quanti video pubblichi a settimana e con quale regolarità."})
    trend_ch, trend_ok = None, False
    if s["trend"]:
        trend_ch = s["trend"]["recenti"] / max(s["trend"]["precedenti"], 1) - 1
        trend_ok = reliability(s["trend"]["p"]) is not None
        grades.append({
            "area": "Andamento", "voto": _grade(trend_ch, 0.2, -0.05, -0.25),
            "valore": f"{trend_ch:+.0%}".replace(".", ",") + ("" if trend_ok else " ~"),
            "nota": "Ultimi 10 video sui precedenti" + ("" if trend_ok else " · dato incerto"),
            "info": "Visualizzazioni tipiche degli ultimi 10 video usciti da almeno 2 settimane, rispetto ai precedenti. "
                    "Con ~ i video sono troppo diversi tra loro per dire se la variazione è reale o casuale."})
    if s["views_per_iscritto"] is not None:
        vps = s["views_per_iscritto"]
        grades.append({
            "area": "Portata", "voto": _grade(vps, 0.2, 0.08, 0.03), "valore": pct(vps * 100),
            "nota": "Iscritti raggiunti da un video",
            "info": "Visualizzazioni tipiche di un video normale (Short esclusi) divise per il numero di iscritti."})

    # ---- Fatti: cosa funziona / cosa no ----
    works, fails = [], []
    if len(fmt) >= 2:
        best, worst = fmt.index[0], fmt.index[-1]
        r = fmt.iloc[0]["views"] / max(fmt.iloc[-1]["views"], 1)
        aff = reliability(fmt["p_best"].iloc[0])
        if r >= 1.3 and aff:
            works.append(_fact(f"**{FMT[best][2]}** fanno {num(fmt.iloc[0]['views'])} visualizzazioni tipiche, "
                               f"{times(r)} di più rispetto {FMT[worst][1]}.", aff))
    sh, lo = s.get("short"), s.get("lunghi")
    if sh and lo:
        sd, ld = df[df["mature"] & df["is_short"]], df[df["mature"] & ~df["is_short"] & ~df["is_live"]]
        aff = reliability(pvalue(sd["comment_rate"] + 0.01, ld["comment_rate"] + 0.01))
        if aff and lo["cmt"] >= sh["cmt"] * 1.5:
            works.append(_fact(f"**I video normali** raccolgono {dec(lo['cmt'])} commenti ogni 1.000 visualizzazioni, "
                               f"contro {dec(sh['cmt'])} degli Short: sono loro a far parlare il pubblico.", aff))
        elif aff and sh["cmt"] >= lo["cmt"] * 1.5:
            works.append(_fact(f"**Gli Short** raccolgono {dec(sh['cmt'])} commenti ogni 1.000 visualizzazioni, "
                               f"contro {dec(lo['cmt'])} dei video normali.", aff))
    for name, row in days.iterrows():
        if row["affidabilita"] and row["score"] >= 1.3:
            works.append(_fact(f"I video pubblicati di **{name}** fanno {times(row['score'])} il solito.", row["affidabilita"]))
            break
    for name, row in days[::-1].iterrows():
        if row["affidabilita"] and row["score"] <= 0.75:
            fails.append(_fact(f"I video pubblicati di **{name}** si fermano {alpct(row['score'])} del solito.", row["affidabilita"]))
            break
    for name, row in slots.iterrows():
        if row["affidabilita"] and row["score"] >= 1.25:
            works.append(_fact(f"I video pubblicati **di {name}** (ora italiana) fanno {times(row['score'])} il solito.",
                               row["affidabilita"]))
            break
    for t in good_topics.itertuples():
        works.append(_fact(f"I video su **«{t.phrase}»** fanno {times(t.score)} il solito ({t.n} video).", t.affidabilita))
    for t in bad_topics.itertuples():
        fails.append(_fact(f"I video su **«{t.phrase}»** si fermano {alpct(t.score)} del solito ({t.n} video).", t.affidabilita))
    mature = df[df["mature"]]
    zero = mature[mature["comments"] == 0]
    if len(zero) >= 3:
        fails.append(_fact(f"**{len(zero)} video senza commenti**: manca un invito a partecipare.", "alta"))
    if trend_ok and trend_ch <= -0.2:
        fails.append(_fact(f"Gli ultimi 10 video sono in calo: {num(s['trend']['recenti'])} visualizzazioni tipiche "
                           f"contro {num(s['trend']['precedenti'])}.", reliability(s["trend"]["p"])))
    # Dati privati di YouTube Analytics (se il canale è collegato): misure dirette, vengono prima
    ai = analytics_insights(analytics, df) if analytics else None
    if ai:
        grades += ai["grades"]
        works = ai["works"] + works
        fails = ai["fails"] + fails
    order = {"studio": -1, "alta": 0, "media": 1}
    works.sort(key=lambda f: order.get(f["affidabilita"], 2))
    fails.sort(key=lambda f: order.get(f["affidabilita"], 2))

    # ---- Priorità ----
    acts: list[tuple[int, dict]] = []
    cmt = s["commenti_1000"]
    if cmt < 2:
        acts.append((10, {"titolo": "Fai partire la conversazione",
                          "perche": f"Ricevi {dec(cmt)} commenti ogni 1.000 visualizzazioni: sono pochi.",
                          "come": "Chiudi ogni video con una domanda a cui si risponde in una parola "
                                  "(«A o B?») e fissala come primo commento."}))
    if len(fmt) >= 2 and fmt.iloc[0]["views"] >= fmt.iloc[-1]["views"] * 1.5 and reliability(fmt["p_best"].iloc[0]):
        best, worst = fmt.index[0], fmt.index[-1]
        r = fmt.iloc[0]["views"] / max(fmt.iloc[-1]["views"], 1)
        if long_share.get(best, 0) < 0.6:
            acts.append((9, {"titolo": f"Punta {FMT[best][0]}",
                             "perche": f"{FMT[best][2]} rendono {times(r)} di più rispetto {FMT[worst][1]}, "
                                       f"ma sono solo {ilpct(long_share.get(best, 0))} dei tuoi video normali.",
                             "come": "Per un mese portali ad almeno 6 uscite su 10, poi confronta i numeri."}))
    if sh is None and lo and lo["n"] >= 5:
        acts.append((6, {"titolo": "Prova gli Short",
                         "perche": "Non pubblichi Short: è il modo più economico per farti scoprire da nuove persone.",
                         "come": "2-3 Short a settimana ricavati dai momenti migliori dei video, con il collegamento al video completo."}))
    if sh and lo and s["quota_short"] >= 0.7 and lo["cmt"] >= sh["cmt"] * 1.5:
        acts.append((7, {"titolo": "Dai più spazio ai video normali",
                         "perche": f"Sono {ilpct(1 - s['quota_short'])} delle uscite ma raccolgono "
                                   f"{times(lo['cmt'] / max(sh['cmt'], 0.01))} i commenti degli Short.",
                         "come": "Almeno un video normale a settimana, e usa gli Short per portarci il pubblico."}))
    if trend_ok and trend_ch <= -0.2:
        acts.append((9, {"titolo": "Recupera il calo recente",
                         "perche": f"Gli ultimi 10 video fanno {ilpct(-trend_ch)} di visualizzazioni in meno dei precedenti.",
                         "come": "Torna per qualche settimana agli argomenti e ai formati dei tuoi video migliori."}))
    if len(ca["requests"]) + len(ca["questions"]) >= 3:
        acts.append((8, {"titolo": "Rispondi al tuo pubblico con un video",
                         "perche": "Nei commenti ci sono " + " e ".join(x for x in (
                             f"{len(ca['requests'])} richieste di video" if ca["requests"] else "",
                             f"{len(ca['questions'])} domande" if ca["questions"] else "") if x) + ".",
                         "come": "Una volta al mese, un video sulle domande più votate. Cita chi le ha fatte."}))
    if ca["total"] and ca["avg_replies"] < 1:
        acts.append((7, {"titolo": "Rispondi ai commenti nelle prime ore",
                         "perche": "I commenti principali ricevono in media meno di una risposta.",
                         "come": "Nelle prime 2 ore dopo l'uscita rispondi ai primi commenti: la discussione si allunga."}))
    if freq < 0.5 or irregular:
        acts.append((8, {"titolo": "Pubblica con regolarità",
                         "perche": f"Oggi pubblichi {dec(freq)} video a settimana, con pause irregolari.",
                         "come": "Scegli un giorno fisso e rispettalo per un mese, anche con video più semplici."}))
    if len(good_topics):
        t = good_topics.iloc[0]
        acts.append((7, {"titolo": f"Crea una serie su «{t['phrase']}»",
                         "perche": f"I video su questo argomento fanno {times(t['score'])} il solito "
                                   f"(affidabilità {t['affidabilita']}).",
                         "come": "Tre video collegati, con lo stesso stile di titolo e di miniatura."}))
    best_day = next(((n, r) for n, r in days.iterrows() if r["affidabilita"] and r["score"] >= 1.3), None)
    if best_day:
        best_slot = next((n for n, r in slots.iterrows() if r["affidabilita"] and r["score"] >= 1.25), None)
        acts.append((6, {"titolo": f"Pubblica di {best_day[0]}" + (f" {best_slot}" if best_slot else ""),
                         "perche": f"I video usciti di {best_day[0]} fanno {times(best_day[1]['score'])} il solito.",
                         "come": "Fissa l'uscita principale in quel momento per creare un appuntamento."}))
    if not df["is_live"].any():
        acts.append((4, {"titolo": "Prova una diretta al mese",
                         "perche": "Non fai dirette: sono il formato con più interazione in tempo reale.",
                         "come": "30 minuti di domande e risposte, annunciati con un post nella scheda Community."}))
    if ai:
        acts += ai["acts"]
    acts.sort(key=lambda a: -a[0])
    priorities = [a for _, a in acts[:3]]
    more = [a for _, a in acts[3:6]]

    # ---- Idee video ----
    ideas = _ideas(df, outliers, good_topics, ca, sh is not None and lo is not None)
    if ai:
        ideas = (ai["ideas"] + ideas)[:6]

    # ---- Sintesi ----
    trend_txt = ""
    if s["trend"]:
        trend_txt = ("visualizzazioni in crescita" if trend_ok and trend_ch >= 0.1 else
                     "visualizzazioni in calo" if trend_ok and trend_ch <= -0.1 else "visualizzazioni stabili")
    if eng_ratio is not None:
        eng_word = "alta" if eng_ratio >= 1.3 else "nella media" if eng_ratio >= 0.9 else "bassa"
        summary = f"Interazione {eng_word} per un canale della tua dimensione" + (f" e {trend_txt}." if trend_txt else ".")
    else:
        summary = (trend_txt[:1].upper() + trend_txt[1:] + ". ") if trend_txt else ""
        summary = summary.strip()
    if priorities:
        summary += f" La prima cosa da fare: {priorities[0]['titolo'][0].lower() + priorities[0]['titolo'][1:]}."
    summary = summary.strip()

    # ---- Obiettivi ----
    target_freq = round(freq) if freq >= 4 else max(1, min(3, round(max(freq, 1) * 1.25)))
    kpi = [
        ("Visualizzazioni tipiche per video", num(s["views"]), num(s["views"] * 1.15), num(s["views"] * 1.4)),
    ] + ([("Interazione", pct(eng), pct(eng * 1.1), pct(eng * 1.25))] if eng is not None else []) + [
        ("Commenti ogni 1.000 visualizzazioni", dec(cmt), dec(max(cmt * 1.3, cmt + 0.3)), dec(max(cmt * 1.6, cmt + 0.6))),
        ("Video a settimana", dec(freq), str(target_freq), str(target_freq)),
    ]
    method = ("le visualizzazioni a 7 giorni dall'uscita, dallo storico giornaliero" if s["metodo"] == "7 giorni" else
              "le visualizzazioni dei video dello stesso tipo usciti nello stesso periodo")
    return {"summary": summary, "goal": goal.strip(), "grades": grades, "priorities": priorities, "more": more,
            "works": works[:5 if ai else 4], "fails": fails[:4 if ai else 3], "ideas": ideas, "community": ca,
            "kpi": kpi, "metodo": method,
            "analytics": {"cards": ai["cards"], "traffic": ai.get("traffic"), "retention": ai["retention"],
                          "drops": ai["drops"], "avg_start": ai["avg_start"],
                          "errors": analytics.get("errors", []), "start": analytics["start"], "end": analytics["end"],
                          "videos": analytics.get("videos"), "has_ctr": analytics.get("has_ctr", False)}
            if ai else None}


def analytics_insights(a: dict, df: pd.DataFrame) -> dict:
    """Regole sui dati privati di YouTube Analytics. Restituisce voti, priorità, fatti, idee e numeri chiave."""
    from analytics import TRAFFIC_IT, average_start, drop_analysis, mmss, retention_at
    out = {"grades": [], "acts": [], "works": [], "fails": [], "ideas": [], "cards": [], "retention": pd.DataFrame(),
           "drops": {}, "avg_start": pd.DataFrame()}
    v = a.get("videos", pd.DataFrame())
    if len(v):
        v = v.merge(df[["id", "nice_title", "is_short", "duration_s"]], left_on="video", right_on="id", how="inner")
    longs = v[~v["is_short"]] if len(v) else v
    shorts = v[v["is_short"]] if len(v) else v

    # ---- Numeri chiave (ultimi 28 giorni) ----
    l28, p28 = a.get("last28", pd.DataFrame()), a.get("prev28", pd.DataFrame())
    if len(l28):
        r = l28.iloc[0]
        net = r["subscribersGained"] - r["subscribersLost"]
        delta = None
        if len(p28) and p28.iloc[0]["views"] > 0:
            delta = r["views"] / p28.iloc[0]["views"] - 1
        out["cards"].append(("Visualizzazioni (28 giorni)", num(r["views"]),
                             f"{delta:+.0%} sui 28 precedenti".replace(".", ",") if delta is not None else ""))
        out["cards"].append(("Iscritti netti (28 giorni)", f"{net:+,.0f}".replace(",", "."),
                             f"+{num(r['subscribersGained'])} / −{num(r['subscribersLost'])}"))
        out["cards"].append(("Ore di visione (28 giorni)", num(r["estimatedMinutesWatched"] / 60), ""))

    # ---- Fidelizzazione ----
    ret = retention_at(a.get("retention", pd.DataFrame()))
    if len(ret):
        # Solo video con abbastanza spettatori: con poche visualizzazioni la curva è rumorosa
        ret = ret.merge(df[["id", "nice_title", "views"]], left_on="video", right_on="id")
        ret = ret[ret["views"] >= 300]
        out["retention"] = ret

    # ---- Dove si perdono gli spettatori (curva di ogni video) ----
    titles = df.set_index("id")["nice_title"]
    drops = {k: d for k, d in drop_analysis(a.get("retention", pd.DataFrame())).items()
             if len(ret) and k in set(ret["video"])}
    out["drops"] = {k: {**d, "title": titles.get(k, k)} for k, d in drops.items()}
    out["avg_start"] = average_start(drops)
    early = [k for k, d in drops.items() if d["drop"]["start"] < 15]
    loss10 = None
    if len(out["avg_start"]):
        loss10 = 1 - float(out["avg_start"].loc[out["avg_start"]["secondi"] == 10, "spettatori"].iloc[0]) / 100
        out["cards"].append(("Persi nei primi 10 secondi", pct(loss10 * 100, 0),
                             f"curva media di {int(out['avg_start']['video'].iloc[0])} video"))
    if drops:
        # Il tratto peggiore tra tutti i video, con il link al secondo esatto
        wk, wd = max(drops.items(), key=lambda kv: kv[1]["drop"]["drop"])
        worst_drop_txt = (f"«{short(titles.get(wk, wk), 40)}» perde {ilpct(wd['drop']['drop'])} degli spettatori "
                          f"tra {mmss(wd['drop']['start'])} e {mmss(wd['drop']['end'])}")
        mid = [(k, d) for k, d in drops.items() if d["drop"]["start"] >= 15 and d["drop"]["drop"] >= 0.12]
        if len(drops) >= 3 and len(mid) > len(drops) / 2:
            mk, md = max(mid, key=lambda kv: kv[1]["drop"]["drop"])
            out["acts"].append((9, {
                "titolo": "Sistema il punto in cui perdi più pubblico",
                "perche": f"In {len(mid)} video su {len(drops)} il calo più forte arriva dopo l'inizio: per esempio "
                          f"«{short(titles.get(mk, mk), 40)}» perde {ilpct(md['drop']['drop'])} tra "
                          f"{mmss(md['drop']['start'])} e {mmss(md['drop']['end'])}.",
                "come": "Riguarda quei secondi (link nella scheda Analytics): di solito è una pausa, una ripetizione "
                        "o una parte lenta. Taglia o accelera."}))
        best_rw = max(((k, r) for k, d in drops.items() for r in d["rewatch"]), key=lambda kr: kr[1][1], default=None)
        if best_rw:
            k, (sec, _) = best_rw
            out["works"].append(_fact(f"In **«{short(titles.get(k, k), 40)}»** molti tornano indietro a rivedere il momento "
                                      f"a **{mmss(sec)}**: è il tipo di passaggio che il pubblico cerca.", "studio"))

    if len(ret) >= 3:
        at30, rel = float(ret["at_30s"].median()), float(ret["rel_30s"].median())
        out["cards"].append(("Spettatori dopo 30 secondi", pct(at30 * 100, 0), f"mediana di {len(ret)} video recenti"))
        if at30 < 0.55 or (rel < 0.45 and at30 < 0.75):
            detail = ""
            if loss10 is not None:
                detail += f" In media se ne va {ilpct(loss10)} già nei primi 10 secondi"
                detail += (f", e in {len(early)} video su {len(drops)} il calo più forte è proprio all'inizio." if drops
                           else ".")
            if drops:
                detail += f" Il caso più evidente: {worst_drop_txt}."
            out["acts"].append((11, {
                "titolo": "Migliora i primi 30 secondi",
                "perche": f"Dopo 30 secondi resta {ilpct(at30)} degli spettatori"
                          + (", meno dei video di durata simile su YouTube" if rel < 0.5 else "") + "." + detail,
                "come": "Apri con il risultato o la promessa del titolo, taglia saluti e premesse: "
                        "la presentazione va dopo il primo momento forte."}))
            out["fails"].append(_fact(f"**Inizio dei video**: dopo 30 secondi resta {ilpct(at30)} degli spettatori.", "studio"))
        elif at30 >= 0.7 and rel >= 0.5:
            out["works"].append(_fact(f"**L'inizio dei video funziona**: dopo 30 secondi resta {ilpct(at30)} degli spettatori, "
                                      "meglio dei video di durata simile su YouTube.", "studio"))
        out["grades"].append({
            "area": "Fidelizzazione", "voto": _grade(rel, 0.6, 0.45, 0.3), "valore": pct(at30 * 100, 0),
            "nota": "Spettatori dopo 30 secondi",
            "info": "Quota di spettatori ancora presenti dopo 30 secondi (video normali recenti). Il voto confronta "
                    "con i video di durata simile su YouTube (relativeRetentionPerformance)."})
    if len(longs) >= 3:
        avp = float(longs["averageViewPercentage"].median())
        out["cards"].append(("Percentuale vista", pct(avp, 0), "video normali, valore tipico"))
        if avp < 30:
            out["acts"].append((8, {
                "titolo": "Tieni alta l'attenzione fino alla fine",
                "perche": f"In media viene guardato {ilpct(avp / 100)} di ogni video normale.",
                "come": "Capitoli, un cambio di ritmo ogni 1-2 minuti e anticipa cosa arriva dopo "
                        "(«tra poco vi mostro…»)."}))
    if len(shorts) >= 3:
        out["cards"].append(("Percentuale vista degli Short", pct(float(shorts["averageViewPercentage"].median()), 0),
                             "oltre 100% = rivisti più volte"))

    # ---- Impressioni e CTR (se l'API li fornisce) ----
    if a.get("has_ctr") and len(longs) >= 5:
        c = longs.dropna(subset=["videoThumbnailImpressions", "videoThumbnailImpressionsClickRate"]).copy()
        if len(c) >= 5:
            scale = 1 if c["videoThumbnailImpressionsClickRate"].median() > 1 else 100
            c["ctr"] = c["videoThumbnailImpressionsClickRate"] * scale
            med = float(c["ctr"].median())
            out["cards"].append(("CTR delle miniature", pct(med), "video normali, valore tipico"))
            bad = c[(c["videoThumbnailImpressions"] >= c["videoThumbnailImpressions"].median()) & (c["ctr"] < med * 0.7)]
            if len(bad):
                b = bad.sort_values("videoThumbnailImpressions", ascending=False).iloc[0]
                out["acts"].append((9, {
                    "titolo": f"Rifai miniatura e titolo di «{short(b['nice_title'], 40)}»",
                    "perche": f"YouTube l'ha mostrato {num(b['videoThumbnailImpressions'])} volte, ma l'ha cliccato "
                              f"solo il {pct(b['ctr'])} delle volte (la tua media è {pct(med)}).",
                    "come": "Una miniatura con un solo soggetto e poche parole, e un titolo che prometta un risultato "
                            "concreto. YouTube Studio permette di provare più miniature."}))

    # ---- Iscritti portati dai video ----
    if len(v) >= 5:
        base = v[v["views"] >= max(100, v["views"].median() * 0.3)].copy()
        if len(base) >= 5:
            base["subs_1000"] = base["subscribersGained"] / base["views"].clip(lower=1) * 1000
            # Media sul totale (iscritti / visualizzazioni): il valore tipico per video è spesso zero e falserebbe i confronti
            rate = float(v["subscribersGained"].sum() / max(v["views"].sum(), 1) * 1000)
            out["grades"].append({
                "area": "Conversione", "voto": _grade(rate, 4, 2, 1), "valore": dec(rate),
                "nota": "Iscritti ogni 1.000 visual.",
                "info": "Nuovi iscritti ogni 1.000 visualizzazioni, su tutti i video degli ultimi 90 giorni."})
            top = base[base["subscribersGained"] >= 3].sort_values("subs_1000", ascending=False)
            top = top.iloc[0] if len(top) else None
            if top is not None and top["subs_1000"] >= max(rate * 2, 1):
                out["works"].append(_fact(f"**«{short(top['nice_title'], 45)}»** porta {dec(top['subs_1000'])} iscritti ogni "
                                          f"1.000 visualizzazioni, {times(top['subs_1000'] / max(rate, 0.1))} la media del canale.",
                                          "studio"))
                out["ideas"].append({"tipo": "Porta iscritti", "titolo": f"Un altro video come «{short(top['nice_title'], 50)}»",
                                     "dettaglio": "Stesso tipo di contenuto e di promessa: è quello che convince le persone a iscriversi.",
                                     "perche": f"Porta {dec(top['subs_1000'])} iscritti ogni 1.000 visualizzazioni."})
            lost = v[(v["subscribersLost"] > v["subscribersGained"]) & (v["subscribersLost"] >= 3)]
            for r in lost.head(2).itertuples():
                out["fails"].append(_fact(f"**«{short(r.nice_title, 45)}»** ha fatto perdere più iscritti di quanti ne ha portati "
                                          f"(−{int(r.subscribersLost)} / +{int(r.subscribersGained)}).", "studio"))

    # ---- Fonti di traffico ----
    t = a.get("traffic", pd.DataFrame())
    if len(t) and t["views"].sum() > 0:
        tot = t.groupby("insightTrafficSourceType")["views"].sum().sort_values(ascending=False)
        share = tot / tot.sum()
        out["traffic"] = pd.DataFrame({"fonte": [TRAFFIC_IT.get(k, k) for k in share.index], "quota": share.values,
                                       "views": tot.values})
        search = share.get("YT_SEARCH", 0)
        followers = share.get("SUBSCRIBER", 0) + share.get("NOTIFICATION", 0)
        tl = t[t["creatorContentType"] == "VIDEO_ON_DEMAND"] if "creatorContentType" in t else t
        related_long = (tl.loc[tl["insightTrafficSourceType"] == "RELATED_VIDEO", "views"].sum() / tl["views"].sum()
                        if len(tl) and tl["views"].sum() > 0 else None)
        if search >= 0.25:
            out["works"].append(_fact(f"**{ilpct(search, True)} delle visualizzazioni arriva dalla ricerca**: "
                                      "i titoli chiari e descrittivi ti premiano.", "studio"))
            out["acts"].append((5, {"titolo": "Scrivi i titoli come ricerche",
                                    "perche": f"{ilpct(search, True)} delle visualizzazioni arriva dalla ricerca su YouTube.",
                                    "come": "Metti all'inizio del titolo le parole che il pubblico scriverebbe per trovare il video."}))
        if related_long is not None and related_long < 0.1 and tl["views"].sum() >= 1000:
            out["acts"].append((6, {"titolo": "Fai girare il pubblico tra i tuoi video",
                                    "perche": f"Solo {ilpct(related_long)} delle visualizzazioni dei video normali arriva dai video suggeriti.",
                                    "come": "Schermata finale verso il video successivo della serie e playlist per argomento."}))
        if followers < 0.1:
            out["fails"].append(_fact(f"Solo **{ilpct(followers)} delle visualizzazioni** arriva da chi ti segue già "
                                      "(home degli iscritti e notifiche).", "studio"))

    # ---- Iscritti / non iscritti ----
    sb = a.get("subscribed", pd.DataFrame())
    if len(sb) and sb["views"].sum() > 0:
        subs_share = sb.loc[sb["subscribedStatus"] == "SUBSCRIBED", "views"].sum() / sb["views"].sum()
        out["cards"].append(("Visualizzazioni da iscritti", pct(subs_share * 100, 0), "il resto da chi non è iscritto"))
        conv = next((g for g in out["grades"] if g["area"] == "Conversione"), None)
        if subs_share < 0.2 and conv and conv["voto"] in "CD":
            out["acts"].append((7, {"titolo": "Trasforma gli spettatori in iscritti",
                                    "perche": f"{ilpct(1 - subs_share, True)} delle visualizzazioni arriva da chi non è iscritto, "
                                              "ma pochi si iscrivono.",
                                    "come": "Chiedi l'iscrizione subito dopo il momento più utile del video, spiegando cosa "
                                            "troveranno nei prossimi video. Non all'inizio."}))
    return out


def _ideas(df, outliers, good_topics, ca, has_both_formats) -> list[dict]:
    ideas: list[dict] = []
    for c in [c for c in ca["requests"] if c["likes"] >= 3][:2]:  # almeno qualche consenso dal pubblico
        ideas.append({"tipo": "Richiesta del pubblico", "titolo": f"Un video su: {c['topic']}",
                      "dettaglio": f"«{short(c['text'], 110)}»",
                      "perche": f"Richiesto nei commenti ({c['likes']} like)."})
    seen = set()
    for v in outliers.itertuples():
        key = re.sub(r"\d+", "", v.nice_title.lower())[:30]
        if key in seen:
            continue
        seen.add(key)
        ideas.append({"tipo": "Riprendi un successo", "titolo": f"Torna su «{short(v.nice_title, 55)}»",
                      "dettaglio": "Un seguito, una variante o un aggiornamento: il tema ha già dimostrato di funzionare. "
                                   "Richiama il video originale nel titolo o nella miniatura.",
                      "perche": f"Ha fatto {times(v.score)} il solito."})
        if len(seen) == 2:
            break
    covered = " ".join(i["titolo"].lower() for i in ideas)
    for t in good_topics.itertuples():
        if t.phrase.lower() in covered:
            continue
        ideas.append({"tipo": "Argomento che funziona", "titolo": f"Un nuovo video su «{t.phrase}»",
                      "dettaglio": "Prendi un aspetto che non hai ancora trattato: errori comuni, confronto, guida per chi inizia.",
                      "perche": f"I tuoi {t.n} video su questo argomento fanno {times(t.score)} il solito."})
        break
    if len(outliers) and has_both_formats:
        v = outliers.iloc[0]
        if v["is_short"]:
            ideas.append({"tipo": "Cambio di formato", "titolo": f"Versione lunga di «{short(v['nice_title'], 50)}»",
                          "dettaglio": "Lo Short ha incuriosito: approfondisci con passaggi, varianti e domande frequenti.",
                          "perche": "Porta il pubblico degli Short verso i video normali, che legano di più al canale."})
        else:
            ideas.append({"tipo": "Cambio di formato", "titolo": f"Short tratto da «{short(v['nice_title'], 50)}»",
                          "dettaglio": "I 30-60 secondi migliori, con il collegamento al video completo.",
                          "perche": "Fa scoprire il tuo video migliore a chi non ti segue ancora."})
    if len(ca["questions"]) >= 3:
        q = ca["questions"][0]
        ideas.append({"tipo": "Domande del pubblico", "titolo": "Rispondo alle vostre domande",
                      "dettaglio": f"Parti dalla più votata: «{q['question']}»",
                      "perche": f"Nei commenti ci sono {len(ca['questions'])} domande senza un video dedicato."})
    return ideas[:6]


# ---------------- esportazione ----------------
def to_markdown(channel: dict, r: dict) -> str:
    def fact(f):
        if f["affidabilita"] == "studio":
            return f["testo"] + " _(dati di YouTube Studio)_"
        return f["testo"] + (f" _(affidabilità {f['affidabilita']})_" if f["affidabilita"] else "")
    L = [f"# Strategia per {channel['title']}", "", r["summary"], ""]
    if r["goal"]:
        L += [f"Obiettivo indicato: {r['goal']}", ""]
    L += ["## Pagella", "", "| Area | Voto | Valore |", "|---|---|---|"]
    L += [f"| {g['area']} | {g['voto']} ({GRADE_LABEL[g['voto']]}) | {g['valore']} |" for g in r["grades"]]
    L += ["", "## Le 3 priorità", ""]
    for i, p in enumerate(r["priorities"], 1):
        L += [f"{i}. **{p['titolo']}**. {p['perche']} {p['come']}"]
    if r["works"]:
        L += ["", "## Cosa funziona", ""] + [f"- {fact(w)}" for w in r["works"]]
    if r["fails"]:
        L += ["", "## Cosa non funziona", ""] + [f"- {fact(f)}" for f in r["fails"]]
    L += ["", "## Idee video", ""]
    for i in r["ideas"]:
        L += [f"- **{i['titolo']}** ({i['tipo'].lower()}). {i['perche']} {i['dettaglio']}"]
    L += ["", "## Obiettivi", "", "| Indicatore | Oggi | 30 giorni | 90 giorni |", "|---|---|---|---|"]
    L += [f"| {a} | {b} | {c} | {d} |" for a, b, c, d in r["kpi"]]
    L += ["", f"_«Il solito» = {r['metodo']}._"]
    return "\n".join(L)
