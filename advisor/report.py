"""Il report completo: mette insieme pagella, fatti, priorità, idee e obiettivi."""
from __future__ import annotations

import pandas as pd

from metrics import dec, num, pct

from .context import Context, build_context
from .findings import find_works_and_fails
from .grades import build_grades
from .ideas import build_ideas
from .priorities import build_actions
from .studio import analytics_insights


def generate_report(channel: dict, df: pd.DataFrame, s: dict, comments: dict, goal: str = "",
                    analytics: dict | None = None) -> dict:
    c = build_context(channel, df, s, comments, analytics)
    grades = build_grades(c)
    works, fails = find_works_and_fails(c)
    # Dati privati di YouTube Analytics (se il canale è collegato): misure dirette, vengono prima
    ai = analytics_insights(analytics, df) if analytics else None
    if ai:
        grades += ai["grades"]
        works = ai["works"] + works
        fails = ai["fails"] + fails
    order = {"studio": -1, "alta": 0, "media": 1}
    works.sort(key=lambda f: order.get(f["affidabilita"], 2))
    fails.sort(key=lambda f: order.get(f["affidabilita"], 2))

    acts = build_actions(c)
    if ai:
        acts += ai["acts"]
    acts.sort(key=lambda a: -a[0])
    priorities = [a for _, a in acts[:3]]
    more = [a for _, a in acts[3:6]]

    has_both_formats = s.get("short") is not None and s.get("lunghi") is not None
    ideas = build_ideas(df, c.outliers, c.good_topics, c.community, has_both_formats)
    if ai:
        ideas = (ai["ideas"] + ideas)[:6]

    method = ("le visualizzazioni a 7 giorni dall'uscita, dallo storico giornaliero" if s["metodo"] == "7 giorni" else
              "le visualizzazioni dei video dello stesso tipo usciti nello stesso periodo")
    return {"summary": _summary(c, priorities), "goal": goal.strip(), "grades": grades, "priorities": priorities, "more": more,
            "works": works[:5 if ai else 4], "fails": fails[:4 if ai else 3], "ideas": ideas, "community": c.community,
            "kpi": _targets(c), "metodo": method,
            "analytics": {"cards": ai["cards"], "traffic": ai.get("traffic"), "retention": ai["retention"],
                          "drops": ai["drops"], "avg_start": ai["avg_start"],
                          "errors": analytics.get("errors", []), "start": analytics["start"], "end": analytics["end"],
                          "videos": analytics.get("videos"), "has_ctr": analytics.get("has_ctr", False)}
            if ai else None}


def _summary(c: Context, priorities: list[dict]) -> str:
    s, eng_ratio, trend_ch, trend_ok = c.s, c.eng_ratio, c.trend_ch, c.trend_ok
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
    return summary.strip()


def _targets(c: Context) -> list[tuple[str, str, str, str]]:
    """Obiettivi a 30 e 90 giorni."""
    s, eng, cmt, freq = c.s, c.eng, c.s["commenti_1000"], c.s["video_a_settimana"]
    target_freq = round(freq) if freq >= 4 else max(1, min(3, round(max(freq, 1) * 1.25)))
    return [
        ("Visualizzazioni tipiche per video", num(s["views"]), num(s["views"] * 1.15), num(s["views"] * 1.4)),
    ] + ([("Interazione", pct(eng), pct(eng * 1.1), pct(eng * 1.25))] if eng is not None else []) + [
        ("Commenti ogni 1.000 visualizzazioni", dec(cmt), dec(max(cmt * 1.3, cmt + 0.3)), dec(max(cmt * 1.6, cmt + 0.6))),
        ("Video a settimana", dec(freq), str(target_freq), str(target_freq)),
    ]
