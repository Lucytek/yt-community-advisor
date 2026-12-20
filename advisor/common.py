"""Tabelle e funzioni usate da tutte le parti del report."""
from __future__ import annotations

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


def grade(value: float, a: float, b: float, c: float) -> str:
    return "A" if value >= a else "B" if value >= b else "C" if value >= c else "D"


def benchmark(subs: int | None) -> float:
    subs = subs or 0
    return next(v for limit, v in ENGAGEMENT_BENCHMARK if subs < limit)


def fact(text: str, aff: str | None) -> dict:
    return {"testo": text, "affidabilita": aff}
