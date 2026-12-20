"""Fatti: cosa funziona e cosa no."""
from __future__ import annotations

from metrics import alpct, dec, num, pvalue, reliability, times

from .common import FMT, fact
from .context import Context


def find_works_and_fails(c: Context) -> tuple[list[dict], list[dict]]:
    df, s, fmt, days, slots = c.df, c.s, c.fmt, c.days, c.slots
    works, fails = [], []
    if len(fmt) >= 2:
        best, worst = fmt.index[0], fmt.index[-1]
        r = fmt.iloc[0]["views"] / max(fmt.iloc[-1]["views"], 1)
        aff = reliability(fmt["p_best"].iloc[0])
        if r >= 1.3 and aff:
            works.append(fact(f"**{FMT[best][2]}** fanno {num(fmt.iloc[0]['views'])} visualizzazioni tipiche, "
                               f"{times(r)} di più rispetto {FMT[worst][1]}.", aff))
    sh, lo = s.get("short"), s.get("lunghi")
    if sh and lo:
        sd, ld = df[df["mature"] & df["is_short"]], df[df["mature"] & ~df["is_short"] & ~df["is_live"]]
        aff = reliability(pvalue(sd["comment_rate"] + 0.01, ld["comment_rate"] + 0.01))
        if aff and lo["cmt"] >= sh["cmt"] * 1.5:
            works.append(fact(f"**I video normali** raccolgono {dec(lo['cmt'])} commenti ogni 1.000 visualizzazioni, "
                               f"contro {dec(sh['cmt'])} degli Short: sono loro a far parlare il pubblico.", aff))
        elif aff and sh["cmt"] >= lo["cmt"] * 1.5:
            works.append(fact(f"**Gli Short** raccolgono {dec(sh['cmt'])} commenti ogni 1.000 visualizzazioni, "
                               f"contro {dec(lo['cmt'])} dei video normali.", aff))
    for name, row in days.iterrows():
        if row["affidabilita"] and row["score"] >= 1.3:
            works.append(fact(f"I video pubblicati di **{name}** fanno {times(row['score'])} il solito.", row["affidabilita"]))
            break
    for name, row in days[::-1].iterrows():
        if row["affidabilita"] and row["score"] <= 0.75:
            fails.append(fact(f"I video pubblicati di **{name}** si fermano {alpct(row['score'])} del solito.", row["affidabilita"]))
            break
    for name, row in slots.iterrows():
        if row["affidabilita"] and row["score"] >= 1.25:
            works.append(fact(f"I video pubblicati **di {name}** (ora italiana) fanno {times(row['score'])} il solito.",
                               row["affidabilita"]))
            break
    for t in c.good_topics.itertuples():
        works.append(fact(f"I video su **«{t.phrase}»** fanno {times(t.score)} il solito ({t.n} video).", t.affidabilita))
    for t in c.bad_topics.itertuples():
        fails.append(fact(f"I video su **«{t.phrase}»** si fermano {alpct(t.score)} del solito ({t.n} video).", t.affidabilita))
    mature = df[df["mature"]]
    zero = mature[mature["comments"] == 0]
    if len(zero) >= 3:
        fails.append(fact(f"**{len(zero)} video senza commenti**: manca un invito a partecipare.", "alta"))
    if c.trend_ok and c.trend_ch <= -0.2:
        fails.append(fact(f"Gli ultimi 10 video sono in calo: {num(s['trend']['recenti'])} visualizzazioni tipiche "
                           f"contro {num(s['trend']['precedenti'])}.", reliability(s["trend"]["p"])))
    return works, fails
