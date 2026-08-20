"""
app.py — Streamlit entrypoint. Full UI: enter up to 5 sites, run the
pipeline, then chat with grounded, cited answers about them.
"""
import streamlit as st
from db import test_connection, init_schema
import orchestrator
import chat
import config

st.set_page_config(page_title="Site Compare", page_icon="🔎", layout="wide")
st.title("🔎 Site Compare")
st.caption("Compare up to 5 websites — text analyzed locally, with grounded, cited answers.")

# --- DB health check + schema setup, runs once per session ---
if "db_ready" not in st.session_state:
    if test_connection():
        try:
            init_schema()
            st.session_state.db_ready = True
        except Exception as e:
            st.session_state.db_ready = False
            st.session_state.db_error = str(e)
    else:
        st.session_state.db_ready = False
        st.session_state.db_error = "Could not connect to MySQL"

if st.session_state.db_ready:
    st.sidebar.success("MySQL connected + schema ready")
else:
    st.sidebar.error(f"Database error: {st.session_state.get('db_error', 'unknown')}")
    st.stop()

# --- Session state for the current comparison and chat history ---
if "comparison_id" not in st.session_state:
    st.session_state.comparison_id = None
if "comparison_results" not in st.session_state:
    st.session_state.comparison_results = None
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []
if "url_count" not in st.session_state:
    st.session_state.url_count = 2

# ---------------------------------------------------------------------------
# Step 1: URL input
# ---------------------------------------------------------------------------
st.subheader("1. Enter websites to compare")

urls = []
for i in range(st.session_state.url_count):
    url = st.text_input(f"Website {i + 1}", key=f"url_{i}")
    urls.append(url)

col1, col2, col3 = st.columns([1, 1, 4])
with col1:
    if st.button("➕ Add site", disabled=st.session_state.url_count >= config.MAX_SITES):
        st.session_state.url_count += 1
        st.rerun()
with col2:
    if st.button("➖ Remove site", disabled=st.session_state.url_count <= config.MIN_SITES):
        st.session_state.url_count -= 1
        st.rerun()

if st.button("Compare", type="primary"):
    real_urls = [u.strip() for u in urls if u.strip()]

    if len(real_urls) < config.MIN_SITES:
        st.warning("Enter at least one URL.")
    else:
        with st.spinner(f"Processing {len(real_urls)} site(s) — this can take a few minutes..."):
            result = orchestrator.run_comparison(real_urls)

        st.session_state.comparison_id = result["comparison_id"]
        st.session_state.comparison_results = result["sites"]
        st.session_state.chat_history = []  # reset chat for a new comparison
        st.rerun()

# ---------------------------------------------------------------------------
# Step 2: show per-site results
# ---------------------------------------------------------------------------
if st.session_state.comparison_results:
    st.subheader("2. Site processing results")

    for site in st.session_state.comparison_results:
        if site["success"]:
            st.success(f"✓ {site['url']} — {site['chunk_count']} chunks analyzed")
        else:
            st.error(f"✗ {site['url']} — {site['error']}")

    successful_sites = [s for s in st.session_state.comparison_results if s["success"]]

    if not successful_sites:
        st.warning("No sites were successfully analyzed — nothing to chat about yet.")
        st.stop()

# ---------------------------------------------------------------------------
# Step 3: chat interface
# ---------------------------------------------------------------------------
if st.session_state.comparison_id and any(s["success"] for s in st.session_state.comparison_results):
    st.subheader("3. Ask about these sites")

    # show past chat history
    for entry in st.session_state.chat_history:
        with st.chat_message("user"):
            st.write(entry["question"])
        with st.chat_message("assistant"):
            st.write(entry["answer"])
            if entry["citations"]:
                with st.expander(f"📎 {len(entry['citations'])} source(s) cited"):
                    for c in entry["citations"]:
                        st.markdown(f"**{c['site_url']}** — *{c.get('source_section', '')}*")
                        st.text(c["content"][:400] + ("..." if len(c["content"]) > 400 else ""))
                        st.divider()
            if entry["unverified_citations"]:
                st.warning(f"⚠ Model referenced source(s) not found in retrieved content: {entry['unverified_citations']}")

    question = st.chat_input("Ask a question about the compared sites...")

    if question:
        with st.chat_message("user"):
            st.write(question)

        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                result = chat.ask_question(question, st.session_state.comparison_id)

            st.write(result["answer"])

            if result["citations"]:
                with st.expander(f"📎 {len(result['citations'])} source(s) cited"):
                    for c in result["citations"]:
                        st.markdown(f"**{c['site_url']}** — *{c.get('source_section', '')}*")
                        st.text(c["content"][:400] + ("..." if len(c["content"]) > 400 else ""))
                        st.divider()

            if result["unverified_citations"]:
                st.warning(f"⚠ Model referenced source(s) not found in retrieved content: {result['unverified_citations']}")

        st.session_state.chat_history.append({
            "question": question,
            "answer": result["answer"],
            "citations": result["citations"],
            "unverified_citations": result["unverified_citations"],
        })