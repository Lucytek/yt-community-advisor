"""Pagella del canale dai dati pubblici."""
from __future__ import annotations

from metrics import dec, pct

from .common import grade
from .context import Context


def build_grades(c: Context) -> list[dict]:
    s, eng, bench = c.s, c.eng, c.bench
    grades = []
    if eng is not None:
        grades.append({
            "area": "Interazione", "voto": grade(c.eng_ratio, 1.3, 0.9, 0.6), "valore": pct(eng),
            "nota": f"Media per la tua fascia: {pct(bench)}",
            "info": "Like più commenti, divisi per le visualizzazioni. Confronto con la mediana dei canali con un numero "
                    "simile di iscritti." + (" Calcolata con i dati di YouTube Studio degli ultimi 90 giorni, perché i like "
                                             "sono nascosti al pubblico." if c.eng_src == "studio" else "")})
    else:
        grades.append({
            "area": "Interazione", "voto": "?", "valore": "like nascosti",
            "nota": "Collega YouTube Analytics per calcolarla",
            "info": "Il canale nasconde il numero dei like sulla maggior parte dei video, quindi l'interazione non si può "
                    "calcolare dai dati pubblici. Con YouTube Analytics collegato si usano i like veri."})
    grades.append({
        "area": "Commenti", "voto": grade(s["commenti_1000"], 5, 2, 1), "valore": dec(s["commenti_1000"]),
        "nota": "Ogni 1.000 visualizzazioni",
        "info": "Commenti ricevuti ogni 1.000 visualizzazioni: misura quanto il pubblico partecipa. Sotto 1 è poco, sopra 5 è molto."})
    freq = s["video_a_settimana"]
    cons = 4 if freq >= 1 else 3 if freq >= 0.5 else 2 if freq >= 0.25 else 1
    if c.irregular:
        cons -= 1
    if s["giorni_da_ultimo"] > 30:
        cons = 1
    grades.append({
        "area": "Costanza", "voto": "DCBA"[max(cons, 1) - 1], "valore": f"{dec(freq)} a sett.",
        "nota": "Video a settimana" + (f" · ultimo {int(s['giorni_da_ultimo'])} giorni fa" if s["giorni_da_ultimo"] >= 7 else ""),
        "info": "Quanti video pubblichi a settimana e con quale regolarità."})
    if s["trend"]:
        trend_ch, trend_ok = c.trend_ch, c.trend_ok
        grades.append({
            "area": "Andamento", "voto": grade(trend_ch, 0.2, -0.05, -0.25),
            "valore": f"{trend_ch:+.0%}".replace(".", ",") + ("" if trend_ok else " ~"),
            "nota": "Ultimi 10 video sui precedenti" + ("" if trend_ok else " · dato incerto"),
            "info": "Visualizzazioni tipiche degli ultimi 10 video usciti da almeno 2 settimane, rispetto ai precedenti. "
                    "Con ~ i video sono troppo diversi tra loro per dire se la variazione è reale o casuale."})
    if s["views_per_iscritto"] is not None:
        vps = s["views_per_iscritto"]
        grades.append({
            "area": "Portata", "voto": grade(vps, 0.2, 0.08, 0.03), "valore": pct(vps * 100),
            "nota": "Iscritti raggiunti da un video",
            "info": "Visualizzazioni tipiche di un video normale (Short esclusi) divise per il numero di iscritti."})
    return grades
