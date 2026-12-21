"""ASK RAKTASETU — Reliable, source-referenced blood donation & general health Q&A page."""

import streamlit as st

from config import HEALTH_ASSISTANT_DISCLAIMER, IMAGES_DIR, KNOWLEDGE_CATEGORIES
from modules.health_assistant import answer_question
from modules.knowledge_base import list_articles
from utils.validators import is_safe_http_url

_STARTER_QUESTIONS = [
    "What are the different blood groups?",
    "Who can donate blood?",
    "What happens during blood donation?",
    "How should someone prepare for blood donation?",
    "What should someone know after donating blood?",
    "What is the difference between whole blood and blood components?",
    "What is Rh factor?",
    "What is blood compatibility?",
    "What are platelets?",
    "What is haemoglobin?",
    "What is anaemia?",
    "What is the purpose of a blood test?",
]


def _render_source_footer(sources: list) -> None:
    if not sources:
        return
    parts = []
    for src in sources:
        name = src.get("name", "Reference")
        date_txt = src.get("date", "")
        url = src.get("url", "")
        date_part = f" ({date_txt})" if date_txt else ""
        if url and is_safe_http_url(url):
            parts.append(f"[{name}]({url}){date_part}")
        else:
            parts.append(f"**{name}**{date_part}")
    st.caption("Source: " + " · ".join(parts))


@st.cache_data(ttl="5m", max_entries=20, show_spinner=False)
def _cached_articles(category: str, search_query: str) -> list:
    return [
        {
            "title": a.title,
            "category": a.category,
            "answer": a.answer,
            "source_name": a.source_name,
            "source_url": a.source_url or "",
            "published_date": a.published_date,
        }
        for a in list_articles(category=category, search_query=search_query, include_inactive=False)
    ]


def render_ask_raktasetu_page() -> None:
    c_img, c_txt = st.columns([0.9, 4.1], vertical_alignment="center")
    ask_img = IMAGES_DIR / "cartoon_ask_raktasetu.jpg"
    if ask_img.exists():
        c_img.image(str(ask_img), width=110, alt="ASK RAKTASETU health information assistant")
    with c_txt:
        st.markdown('<h2 class="rs-page-title">ASK RAKTASETU</h2>', unsafe_allow_html=True)
        st.caption(
            "Searchable, curated blood donation and general health information assistant "
            "backed by established public health references—no paid AI API required."
        )

    st.warning(
        "**Medical Emergency Notice:** If you or someone nearby has severe symptoms "
        "(chest pain, difficulty breathing, uncontrolled bleeding, unconsciousness, or stroke signs), "
        "do NOT wait for a chat response—call emergency services or go to the nearest hospital immediately."
    )
    st.info(HEALTH_ASSISTANT_DISCLAIMER)

    if "ask_chat_history" not in st.session_state:
        st.session_state["ask_chat_history"] = [
            {
                "role": "assistant",
                "title": "Welcome to ASK RAKTASETU",
                "answer": (
                    "Ask a question about blood donation, blood groups, preparation, recovery, "
                    "platelets, haemoglobin, anaemia, or blood tests. Pick a starter question "
                    "below or browse by topic category."
                ),
                "kind": "info",
                "sources": [],
            }
        ]

    top_c1, top_c2 = st.columns([2, 1], vertical_alignment="bottom")
    category = top_c1.selectbox(
        "Filter by Topic Category",
        options=["All"] + KNOWLEDGE_CATEGORIES,
        key="ask_cat_select",
    )
    if top_c2.button("Clear Conversation", width="stretch"):
        st.session_state["ask_chat_history"] = st.session_state["ask_chat_history"][:1]
        st.rerun()

    with st.expander("Quick Starter Questions (Click to Ask)", expanded=True):
        with st.container(horizontal=True):
            for i, q in enumerate(_STARTER_QUESTIONS):
                if st.button(q, key=f"ask_q_{i}"):
                    result = answer_question(q, category="All")
                    st.session_state["ask_chat_history"].append({"role": "user", "answer": q})
                    st.session_state["ask_chat_history"].append({"role": "assistant", **result})
                    st.rerun()

    tab_chat, tab_kb = st.tabs(["Ask in Chat", "Browse Knowledge Base"])

    with tab_chat:
        for msg in st.session_state["ask_chat_history"]:
            with st.chat_message(msg["role"]):
                if msg["role"] == "user":
                    st.write(msg["answer"])
                else:
                    kind = msg.get("kind", "answer")
                    if kind == "emergency":
                        st.error(f"**{msg.get('title', 'Emergency')}**\n\n{msg['answer']}")
                    elif kind == "medical_consult":
                        st.warning(f"**{msg.get('title', 'Medical Consultation')}**\n\n{msg['answer']}")
                    else:
                        if msg.get("title"):
                            st.markdown(f"**{msg['title']}**")
                        st.write(msg["answer"])
                    _render_source_footer(msg.get("sources", []))

        prompt = st.chat_input("Ask about blood donation, blood groups, platelets, or general health...")
        if prompt:
            result = answer_question(prompt, category=category)
            st.session_state["ask_chat_history"].append({"role": "user", "answer": prompt})
            st.session_state["ask_chat_history"].append({"role": "assistant", **result})
            st.rerun()

    with tab_kb:
        search_kb = st.text_input("Search curated health articles", placeholder="e.g. platelets, rh, prepare...")
        articles = _cached_articles(category=category, search_query=search_kb)
        st.caption(f"Showing {len(articles)} verified educational article(s)")
        for art in articles:
            with st.expander(f"{art['title']}  ·  {art['category']}"):
                st.write(art["answer"])
                _render_source_footer(
                    [{"name": art["source_name"], "url": art["source_url"], "date": art["published_date"]}]
                )
