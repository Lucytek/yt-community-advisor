"""Idee per i prossimi video."""
from __future__ import annotations

import re

from metrics import short, times


def build_ideas(df, outliers, good_topics, ca, has_both_formats) -> list[dict]:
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
