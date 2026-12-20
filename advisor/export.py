"""Esportazione del report in Markdown."""
from __future__ import annotations

from .common import GRADE_LABEL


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
