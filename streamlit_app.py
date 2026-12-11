"""Streamlit deployment of LifePilot.

Reuses the exact same agent core and four tools as the Flask app. Run with:

    streamlit run streamlit_app.py

On Streamlit Cloud, set the Gemini key in Settings -> Secrets as:

    GOOGLE_API_KEY = "your_key_here"
"""

from __future__ import annotations

import os

import streamlit as st

from lifepilot import LifePilotAgent

st.set_page_config(
    page_title="LifePilot — Your Productivity Assistant",
    page_icon="✅",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Styling — professional look consistent with the Flask interface
# ---------------------------------------------------------------------------
st.markdown(
    """
    <style>
      .stApp { background: #f7f8fb; }
      .lp-hero {
        text-align: center; padding: 26px 0 6px;
      }
      .lp-hero h1 {
        font-family: 'Plus Jakarta Sans', sans-serif;
        font-size: 30px; font-weight: 800; letter-spacing: -.8px;
        margin: 0 0 6px; color: #1d2433;
      }
      .lp-hero p { color: #6b7488; font-size: 15px; margin: 0; }
      .lp-badge {
        display: inline-block; background: #eef0ff; color: #5b6ef5;
        padding: 6px 12px; border-radius: 999px;
        font-size: 11.5px; font-weight: 700; margin-top: 10px;
      }
      [data-testid="stChatMessage"] { background: #fff; border: 1px solid #e7eaf1;
        border-radius: 16px; padding: 10px 14px; box-shadow: 0 8px 30px rgba(23,32,61,.07); }
      .lp-cap { display: flex; justify-content: center; gap: 12px; flex-wrap: wrap; margin-top: 18px; }
      .lp-cap div {
        background: #fff; border: 1px solid #e7eaf1; border-radius: 14px;
        padding: 12px 18px; text-align: center; min-width: 120px;
        box-shadow: 0 8px 30px rgba(23,32,61,.07);
      }
      .lp-cap strong { display: block; font-size: 13px; color: #1d2433; }
      .lp-cap small { font-size: 10.5px; color: #6b7488; }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# Agent (one per session, with key from env or Streamlit secrets)
# ---------------------------------------------------------------------------
if "GOOGLE_API_KEY" not in os.environ:
    try:
        secret_key = st.secrets.get("GOOGLE_API_KEY")
        if secret_key:
            os.environ["GOOGLE_API_KEY"] = secret_key
    except Exception:
        pass  # no secrets.toml locally — demo mode still works

if "agent" not in st.session_state:
    st.session_state.agent = LifePilotAgent()
agent: LifePilotAgent = st.session_state.agent

if "messages" not in st.session_state:
    st.session_state.messages = []

# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown("### ✅ LifePilot")
    st.caption("Productivity, simplified.")

    if st.button("＋  New conversation", use_container_width=True):
        agent.reset()
        st.session_state.messages = []
        st.rerun()

    st.markdown("#### Try an example")
    examples = [
        ("🧮", "Remind me to submit the report by Friday — high priority"),
        ("📐", "What is 18% tax on a $240 purchase?"),
        ("🔍", "Search the web for NASA Mars mission news"),
        ("📝", "Save this note: Team meeting — launch moved to Q3"),
        ("☑️", "Show my tasks"),
    ]
    for icon, prompt in examples:
        if st.button(f"{icon} {prompt}", key=f"ex_{prompt}", use_container_width=True):
            st.session_state.pending_prompt = prompt
            st.rerun()

    st.divider()
    st.markdown("#### 🔑 Your Gemini API key")
    st.caption("Paste your key to enable live tool-calling. It stays in memory only — never saved to a file.")
    with st.expander("Add / change key"):
        entered_key = st.text_input(
            "Gemini API key", type="password", key="gemini_key_input",
            placeholder="AIza...", label_visibility="collapsed",
        )
        if st.button("Connect", use_container_width=True):
            ok, message = agent.set_api_key(entered_key)
            (st.success if ok else st.error)(message)
            if ok:
                st.session_state.messages = []
                st.rerun()
        if agent.has_key:
            if st.button("Remove key", use_container_width=True):
                agent.api_key = None
                agent._client = None
                agent._model = None
                agent.history.clear()
                st.session_state.messages = []
                st.rerun()
    st.markdown(
        f"**Status:** {'🟢 Gemini live' if agent.mode == 'gemini' else '🟡 Demo mode'}"
    )
    st.caption(f"Model: {agent.model_name}")

# ---------------------------------------------------------------------------
# Main area
# ---------------------------------------------------------------------------
st.markdown(
    """
    <div class="lp-hero">
      <h1>Good to see you.</h1>
      <p>What can I help you get done today?</p>
    </div>
    <div class="lp-cap">
      <div><strong>🧮 Calculate</strong><small>Budgets &amp; numbers</small></div>
      <div><strong>🔍 Search</strong><small>Web &amp; facts</small></div>
      <div><strong>☑️ Plan</strong><small>Tasks &amp; reminders</small></div>
      <div><strong>📝 Remember</strong><small>Notes &amp; lists</small></div>
    </div>
    """,
    unsafe_allow_html=True,
)

# Render conversation
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg["role"] == "assistant" and msg.get("steps"):
            tool_calls = [s for s in msg["steps"] if s.kind == "tool_call"]
            if tool_calls:
                with st.expander(f"⚙️ {len(tool_calls)} tool call(s) — view agent steps"):
                    for step in msg["steps"]:
                        if step.kind == "thought":
                            st.caption(f"💭 Thought: {step.text}")
                        elif step.kind == "tool_call":
                            st.code(step.text, language="text")
                        elif step.kind == "tool_result":
                            st.caption(f"✅ Result: {step.text}")

# Handle a queued example prompt or the chat input
prompt = st.session_state.pop("pending_prompt", None) or st.chat_input(
    "Ask LifePilot anything…"
)

if prompt:
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("LifePilot is thinking…"):
            result = agent.run(prompt)
        st.markdown(result.answer)
        tool_calls = [s for s in result.steps if s.kind == "tool_call"]
        if tool_calls:
            with st.expander(f"⚙️ {len(tool_calls)} tool call(s) — view agent steps"):
                for step in result.steps:
                    if step.kind == "thought":
                        st.caption(f"💭 Thought: {step.text}")
                    elif step.kind == "tool_call":
                        st.code(step.text, language="text")
                    elif step.kind == "tool_result":
                        st.caption(f"✅ Result: {step.text}")

    st.session_state.messages.append(
        {
            "role": "assistant",
            "content": result.answer,
            "steps": result.steps,
        }
    )
