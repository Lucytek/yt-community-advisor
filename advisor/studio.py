"""Regole sui dati privati di YouTube Analytics."""
from __future__ import annotations

import pandas as pd

from analytics import TRAFFIC_IT, average_start, drop_analysis, mmss, retention_at
from metrics import dec, ilpct, num, pct, short, times

from .common import fact, grade


def analytics_insights(a: dict, df: pd.DataFrame) -> dict:
    """Restituisce voti, priorità, fatti, idee e numeri chiave: ogni funzione qui sotto ne aggiunge una parte."""
    out = {"grades": [], "acts": [], "works": [], "fails": [], "ideas": [], "cards": [], "retention": pd.DataFrame(),
           "drops": {}, "avg_start": pd.DataFrame()}
    v = a.get("videos", pd.DataFrame())
    if len(v):
        v = v.merge(df[["id", "nice_title", "is_short", "duration_s"]], left_on="video", right_on="id", how="inner")
    longs = v[~v["is_short"]] if len(v) else v
    shorts = v[v["is_short"]] if len(v) else v

    _key_numbers(a, out)
    _retention(a, df, out)
    _view_percentage(longs, shorts, out)
    _thumbnails(a, longs, out)
    _conversion(v, out)
    _traffic(a, out)
    _subscribed(a, out)
    return out


def _key_numbers(a: dict, out: dict) -> None:
    """Numeri degli ultimi 28 giorni."""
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


def _retention(a: dict, df: pd.DataFrame, out: dict) -> None:
    """Quanti spettatori restano e dove se ne vanno."""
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
    worst_drop_txt = _worst_drops(drops, titles, out) if drops else ""
    if len(ret) >= 3:
        _first_seconds(ret, drops, early, loss10, worst_drop_txt, out)


def _worst_drops(drops: dict, titles: pd.Series, out: dict) -> str:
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
        out["works"].append(fact(f"In **«{short(titles.get(k, k), 40)}»** molti tornano indietro a rivedere il momento "
                                  f"a **{mmss(sec)}**: è il tipo di passaggio che il pubblico cerca.", "studio"))
    return worst_drop_txt


def _first_seconds(ret: pd.DataFrame, drops: dict, early: list, loss10: float | None, worst_drop_txt: str,
                   out: dict) -> None:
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
        out["fails"].append(fact(f"**Inizio dei video**: dopo 30 secondi resta {ilpct(at30)} degli spettatori.", "studio"))
    elif at30 >= 0.7 and rel >= 0.5:
        out["works"].append(fact(f"**L'inizio dei video funziona**: dopo 30 secondi resta {ilpct(at30)} degli spettatori, "
                                  "meglio dei video di durata simile su YouTube.", "studio"))
    out["grades"].append({
        "area": "Fidelizzazione", "voto": grade(rel, 0.6, 0.45, 0.3), "valore": pct(at30 * 100, 0),
        "nota": "Spettatori dopo 30 secondi",
        "info": "Quota di spettatori ancora presenti dopo 30 secondi (video normali recenti). Il voto confronta "
                "con i video di durata simile su YouTube (relativeRetentionPerformance)."})


def _view_percentage(longs: pd.DataFrame, shorts: pd.DataFrame, out: dict) -> None:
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


def _thumbnails(a: dict, longs: pd.DataFrame, out: dict) -> None:
    """Impressioni e CTR, se l'API li fornisce."""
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


def _conversion(v: pd.DataFrame, out: dict) -> None:
    """Iscritti portati dai video."""
    if len(v) >= 5:
        base = v[v["views"] >= max(100, v["views"].median() * 0.3)].copy()
        if len(base) >= 5:
            base["subs_1000"] = base["subscribersGained"] / base["views"].clip(lower=1) * 1000
            # Media sul totale (iscritti / visualizzazioni): il valore tipico per video è spesso zero e falserebbe i confronti
            rate = float(v["subscribersGained"].sum() / max(v["views"].sum(), 1) * 1000)
            out["grades"].append({
                "area": "Conversione", "voto": grade(rate, 4, 2, 1), "valore": dec(rate),
                "nota": "Iscritti ogni 1.000 visual.",
                "info": "Nuovi iscritti ogni 1.000 visualizzazioni, su tutti i video degli ultimi 90 giorni."})
            top = base[base["subscribersGained"] >= 3].sort_values("subs_1000", ascending=False)
            top = top.iloc[0] if len(top) else None
            if top is not None and top["subs_1000"] >= max(rate * 2, 1):
                out["works"].append(fact(f"**«{short(top['nice_title'], 45)}»** porta {dec(top['subs_1000'])} iscritti ogni "
                                          f"1.000 visualizzazioni, {times(top['subs_1000'] / max(rate, 0.1))} la media del canale.",
                                          "studio"))
                out["ideas"].append({"tipo": "Porta iscritti", "titolo": f"Un altro video come «{short(top['nice_title'], 50)}»",
                                     "dettaglio": "Stesso tipo di contenuto e di promessa: è quello che convince le persone a iscriversi.",
                                     "perche": f"Porta {dec(top['subs_1000'])} iscritti ogni 1.000 visualizzazioni."})
            lost = v[(v["subscribersLost"] > v["subscribersGained"]) & (v["subscribersLost"] >= 3)]
            for r in lost.head(2).itertuples():
                out["fails"].append(fact(f"**«{short(r.nice_title, 45)}»** ha fatto perdere più iscritti di quanti ne ha portati "
                                          f"(−{int(r.subscribersLost)} / +{int(r.subscribersGained)}).", "studio"))


def _traffic(a: dict, out: dict) -> None:
    """Fonti di traffico."""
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
            out["works"].append(fact(f"**{ilpct(search, True)} delle visualizzazioni arriva dalla ricerca**: "
                                      "i titoli chiari e descrittivi ti premiano.", "studio"))
            out["acts"].append((5, {"titolo": "Scrivi i titoli come ricerche",
                                    "perche": f"{ilpct(search, True)} delle visualizzazioni arriva dalla ricerca su YouTube.",
                                    "come": "Metti all'inizio del titolo le parole che il pubblico scriverebbe per trovare il video."}))
        if related_long is not None and related_long < 0.1 and tl["views"].sum() >= 1000:
            out["acts"].append((6, {"titolo": "Fai girare il pubblico tra i tuoi video",
                                    "perche": f"Solo {ilpct(related_long)} delle visualizzazioni dei video normali arriva dai video suggeriti.",
                                    "come": "Schermata finale verso il video successivo della serie e playlist per argomento."}))
        if followers < 0.1:
            out["fails"].append(fact(f"Solo **{ilpct(followers)} delle visualizzazioni** arriva da chi ti segue già "
                                      "(home degli iscritti e notifiche).", "studio"))


def _subscribed(a: dict, out: dict) -> None:
    """Iscritti e non iscritti: usa il voto «Conversione» scritto da _conversion."""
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
