"""Valori calcolati una volta sola e usati da pagella, fatti, priorità e idee."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from metrics import format_stats, group_effect, reliability, scored, topic_performance

from .comments import analyze_comments
from .common import benchmark


@dataclass
class Context:
    df: pd.DataFrame
    s: dict                     # riepilogo di metrics.summarize
    fmt: pd.DataFrame           # solo video normali: confrontabili tra loro
    days: pd.DataFrame
    slots: pd.DataFrame
    good_topics: pd.DataFrame
    bad_topics: pd.DataFrame
    outliers: pd.DataFrame
    community: dict             # risultato di analyze_comments
    eng: float | None           # interazione in %, None se i like sono nascosti
    eng_src: str                # "pubblici" oppure "studio"
    bench: float                # interazione tipica dei canali della stessa fascia
    trend_ch: float | None      # variazione degli ultimi 10 video sui precedenti
    trend_ok: bool              # True se la variazione è affidabile
    irregular: bool             # pubblica con pause irregolari

    @property
    def eng_ratio(self) -> float | None:
        return self.eng / self.bench if self.eng is not None else None


def build_context(channel: dict, df: pd.DataFrame, s: dict, comments: dict, analytics: dict | None) -> Context:
    topics = topic_performance(df, channel["title"])
    d = scored(df)
    eng, eng_src = _engagement(s, analytics)
    trend_ch, trend_ok = None, False
    if s["trend"]:
        trend_ch = s["trend"]["recenti"] / max(s["trend"]["precedenti"], 1) - 1
        trend_ok = reliability(s["trend"]["p"]) is not None
    return Context(
        df=df, s=s, fmt=format_stats(df), days=group_effect(df, "weekday"), slots=group_effect(df, "slot"),
        good_topics=topics[topics["score"] >= 1.4].head(3) if len(topics) else topics,
        bad_topics=topics[topics["score"] <= 0.7].tail(2) if len(topics) else topics,
        outliers=d[d["score"] >= 2].sort_values("score", ascending=False),
        community=analyze_comments(comments, channel["id"]),
        eng=eng, eng_src=eng_src, bench=benchmark(channel.get("subscribers")),
        trend_ch=trend_ch, trend_ok=trend_ok,
        # chi pubblica ogni giorno è regolare comunque
        irregular=s["regolarita"] is not None and s["regolarita"] > 1.2 and s["video_a_settimana"] < 2)


def _engagement(s: dict, analytics: dict | None) -> tuple[float | None, str]:
    eng, eng_src = s["engagement"], "pubblici"
    av = analytics.get("videos") if analytics else None
    if eng is None and av is not None and len(av) and av["views"].sum() >= 300:
        # Like nascosti al pubblico: YouTube Studio li conosce (ultimi 90 giorni, like netti mai sotto zero)
        eng = float((av["likes"].clip(lower=0) + av["comments"].clip(lower=0)).sum() / av["views"].sum() * 100)
        eng_src = "studio"
    return eng, eng_src
