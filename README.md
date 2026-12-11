# LifePilot — Your Personal Productivity Assistant

An AI agent that decides for itself **when to use its tools** to help with everyday
productivity tasks: planning, math, web lookups, and saving notes.

## 🔴 Live demo

**Try the live app here:** [LifePilot on Streamlit Cloud](https://lifepilot-ai-agent-csiz4noeld9ke4hefuvdf8.streamlit.app/)

## What the agent does

LifePilot takes a natural-language request, lets the language model decide which
tool(s) to call, executes them, feeds the results back, and produces a final answer.
Every tool call is recorded and shown in the UI under **"view agent steps"** so you
can see the agent's decisions.

**Two modes**

- **Gemini mode** (when `GOOGLE_API_KEY` is set): genuine LLM function-calling with
  `google-genai`. The model reads four tool declarations and chooses tools itself.
- **Demo mode** (no key needed): a deterministic intent planner keeps the whole app
  functional offline, so the project runs and demos immediately.

## The four tools and why I picked them

| Tool | What it does | Why it's included |
|------|--------------|-------------------|
| `calculator` | Safely evaluates math expressions using Python's `ast` (no `eval`) | Productivity is full of quick math — budgets, tax, percentages, conversions. Doing it with a tool is accurate and auditable. |
| `web_search` | Keyless lookup via DuckDuckGo Instant Answer, Wikipedia API, and DDG HTML, with reference-link fallback | The agent needs current facts (news, definitions, how-tos) that a model can't know reliably. No paid API required. |
| `task_planner` | JSON-backed to-do list: add, complete, list, clear | A core productivity capability. It gives the agent *state* across turns, demonstrating memory-like behaviour. |
| `file_manager` | Sandboxed read/write/list in a private `workspace/` folder | Lets the agent persist notes, study plans, and lists — proving it can affect the outside world, not just chat. |

The tool set is deliberately small but complementary: **compute → look up → plan →
remember**. Each tool has a clear, non-overlapping purpose, which makes the agent's
tool-choice decisions easy to see and grade.

## Architecture

```
lifepilot/
  agent.py              # agent loop, Gemini function-calling + demo planner
  app.py                # Flask routes (/ , /api/chat , /api/reset)
  templates/index.html  # Flask UI markup
  static/style.css      # professional SaaS style
  static/app.js         # chat UI, Markdown renderer, tool-trace display
  tools/                # the four tools + safe registry
streamlit_app.py        # Streamlit front-end reusing the same agent
workspace/              # agent's notes and task JSON (created at runtime)
test_agent.py           # 6 realistic tasks showing tool selection
```

Agent loop (Gemini mode):

1. Send system prompt + tool declarations + conversation to Gemini.
2. If the model returns `function_call`s, execute each with the tool registry.
3. Append the `function_response`s and ask the model again (up to 6 rounds).
4. Return the final text answer plus the full trace of steps.

## Running it

```powershell
# 1. Install dependencies
pip install -r requirements.txt

# 2. (Optional) add your Gemini key for real function-calling
copy .env.example .env
#    then edit .env and paste your key after GOOGLE_API_KEY=

# 3. Start the web app
python -m lifepilot.app
```

Open <http://localhost:5000>.

To see tool decisions on the command line:

```powershell
python test_agent.py
```

## Test tasks (from `test_agent.py`)

1. *"Remind me to submit the quarterly report by Friday — high priority"* → `task_planner`
2. *"What is 18% tax on a $240 purchase, and what's the total?"* → `calculator`
3. *"Search the web for the latest Mars mission news"* → `web_search`
4. *"Save this note: Team meeting notes — launch moved to Q3"* → `file_manager`
5. *"Show my tasks"* → `task_planner` (recalling saved state)
6. *"sqrt(144) + 2**3"* → `calculator` (pure expression)

Each task selects a different tool (or a different action of the same tool), showing
that the agent chooses tools rather than following a fixed script.

## Adding a Gemini key inside the app (no .env needed)

A new user can paste their own key directly in the UI — no file editing required:

- **Flask:** click **"Add API key"** in the top bar → paste key → **Connect**.
  The server validates it with a tiny test request, then switches to live
  Gemini function-calling. The badge changes to "Powered by Gemini".
- **Streamlit:** open **"🔑 Your Gemini API key"** in the sidebar → paste → **Connect**.

The key is held **only in server memory for that session**. It is never written
to a file, never committed, and never returned to the browser — only a
`has_key: true/false` flag is exposed. "Remove key" returns the app to demo mode.

## Deployment

### Streamlit Cloud (recommended for a live demo link)

The `streamlit_app.py` front-end reuses the **same agent and tools** as the Flask app.
It has a native Streamlit chat UI, sidebar examples, and expandable tool-step traces.

1. Push this folder to a GitHub repo (e.g. `lifepilot-ai-agent`).
2. Go to <https://share.streamlit.io> and connect the repo.
3. Set **Main file path** to `app.py` (the root entrypoint). `streamlit_app.py`
   also works directly. ⚠️ Do **not** pick `lifepilot/app.py` — that is the Flask
   server, not the Streamlit UI.
4. In the app's **Settings → Secrets**, add (only if you want real Gemini calling):
   ```toml
   GOOGLE_API_KEY = "your_gemini_key_here"
   ```
5. Deploy. Without a secret the app still runs in demo mode.

**Troubleshooting the key**

- `403 PERMISSION_DENIED`: the key is valid, but the *Generative Language API*
  is disabled for its Google Cloud project. Enable it at
  <https://console.cloud.google.com/apis/library/generativelanguage.googleapis.com>,
  or paste a fresh key from <https://aistudio.google.com/app/apikey> (that
  console auto-enables the API). The app stays in demo mode until it works.
- `400 API_KEY_INVALID`: the key is malformed — copy it again.
- `429 RESOURCE_EXHAUSTED`: the key's free quota is used up; try later.

Requirements are in `requirements.txt`. Runtime note/file state lives in
`lifepilot/workspace/`, which Streamlit Cloud can write (ephemeral per instance).

Locally:
```powershell
python -m streamlit run streamlit_app.py
```

### Flask (local / Render / PythonAnywhere / Hugging Face Spaces)

```powershell
python -m lifepilot.app
```
Flask hosts need no code changes; set `GOOGLE_API_KEY` as an environment variable.

## Notes on grading criteria

- **Clear purpose:** personal productivity assistant with four complementary tools.
- **Relevant tools:** every tool maps to a common productivity need.
- **Actually calls tools:** the UI shows a trace of each tool call and its result;
  `test_agent.py` prints the chosen tools for each task.
- **Clear output:** answers use Markdown, tool results are surfaced, failures are
  graceful, and reference links are provided when the web is unavailable.
