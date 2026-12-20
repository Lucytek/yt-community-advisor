"""Commenti: richieste di video, domande e temi ricorrenti."""
from __future__ import annotations

import re
from collections import Counter

from metrics import STOPWORDS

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
        # dict e non set: una coppia conta una volta per commento, ma l'ordine resta quello del testo
        pairs.update(dict.fromkeys(f"{a} {b}" for a, b in zip(w, w[1:])
                                   if a not in STOPWORDS and b not in STOPWORDS and len(a) > 3 and len(b) > 3).keys())

    def direct(c):
        return bool(DIRECT_Q.search(c["question"])) and not re.search(r"[\"«»“”]", c["question"])
    return {
        "total": len(all_c),
        "requests": sorted(requests, key=lambda c: c["likes"], reverse=True),
        "questions": sorted(questions, key=lambda c: (direct(c), c["likes"]), reverse=True),
        "topics": [(p, n) for p, n in pairs.most_common(6) if n >= max(3, len(all_c) // 100)],
        "avg_replies": sum(c["replies"] for c in all_c) / len(all_c) if all_c else 0,
    }
