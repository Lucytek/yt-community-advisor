"""Scheda Pubblico: richieste, domande e commenti."""
from __future__ import annotations

import streamlit as st


def render(ca: dict, comments: dict[str, list[dict]]) -> None:
    if not ca["total"]:
        st.write("Nessun commento disponibile.")
    else:
        st.caption(f"{ca['total']} commenti letti, i più rilevanti di {len(comments)} video.")
        a, b = st.columns(2)
        with a:
            st.markdown("**🙋 Richieste di video**")
            for c in ca["requests"][:6] or []:
                st.markdown(f"- «{c['text'][:200]}» · 👍 {c['likes']}")
            if not ca["requests"]:
                st.write("Nessuna richiesta esplicita.")
        with b:
            st.markdown("**❓ Domande più votate**")
            for c in ca["questions"][:6]:
                st.markdown(f"- «{c['question']}» · 👍 {c['likes']}")
            if not ca["questions"]:
                st.write("Nessuna domanda.")
        if ca["topics"]:
            st.markdown("**Temi ricorrenti nei commenti:** " + ", ".join(f"«{t}» ({n})" for t, n in ca["topics"]))
        with st.expander("Tutti i commenti letti"):
            for title, cs in comments.items():
                st.markdown(f"**{title}**")
                for c in cs[:15]:
                    st.markdown(f"- {c['text'][:300]} · 👍 {c['likes']} · 💬 {c['replies']}")
