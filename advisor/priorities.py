"""Azioni consigliate, ognuna con un peso: il report mostra le più pesanti."""
from __future__ import annotations

from metrics import dec, ilpct, reliability, times

from .common import FMT
from .context import Context


def build_actions(c: Context) -> list[tuple[int, dict]]:
    df, s, fmt, days, slots, ca = c.df, c.s, c.fmt, c.days, c.slots, c.community
    cmt, freq = s["commenti_1000"], s["video_a_settimana"]
    sh, lo = s.get("short"), s.get("lunghi")
    long_df = df[~df["is_short"] & ~df["is_live"]]
    long_share = long_df["format"].value_counts(normalize=True)
    acts: list[tuple[int, dict]] = []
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
    if c.trend_ok and c.trend_ch <= -0.2:
        acts.append((9, {"titolo": "Recupera il calo recente",
                         "perche": f"Gli ultimi 10 video fanno {ilpct(-c.trend_ch)} di visualizzazioni in meno dei precedenti.",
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
    if freq < 0.5 or c.irregular:
        acts.append((8, {"titolo": "Pubblica con regolarità",
                         "perche": f"Oggi pubblichi {dec(freq)} video a settimana, con pause irregolari.",
                         "come": "Scegli un giorno fisso e rispettalo per un mese, anche con video più semplici."}))
    if len(c.good_topics):
        t = c.good_topics.iloc[0]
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
    return acts
