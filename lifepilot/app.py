"""Web interfaces for LifePilot.

This module normally provides the Flask app (``python -m lifepilot.app``).
If Streamlit Cloud happens to execute *this* file as its entrypoint, it
delegates to the Streamlit UI instead so the app always renders correctly.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent


def _running_under_streamlit() -> bool:
    """True when Streamlit is executing this file as its main script."""
    script = str(Path(__file__).resolve()).lower()
    # Streamlit runs as `streamlit run <script>` -> argv = [streamlit, run, script]
    argv = " ".join(sys.argv).lower()
    if "streamlit" in argv and script in argv:
        return True
    # Also detect when Streamlit has imported us while running any UI script.
    return "streamlit.runtime.scriptrunner" in sys.modules


if _running_under_streamlit():
    if str(_ROOT) not in sys.path:
        sys.path.insert(0, str(_ROOT))
    # Execute the Streamlit UI in this module's namespace, then stop defining
    # the Flask app by returning early via the guard below.
    _UI = _ROOT / "streamlit_app.py"
    exec(compile(_UI.read_text(encoding="utf-8"), str(_UI), "exec"), {"__name__": "__main__"})
else:
    from flask import Flask, jsonify, render_template, request

    try:  # package context (python -m lifepilot.app)
        from .agent import LifePilotAgent
    except ImportError:  # direct-script context: make the repo root importable
        if str(_ROOT) not in sys.path:
            sys.path.insert(0, str(_ROOT))
        from lifepilot.agent import LifePilotAgent

    app = Flask(__name__)
    agent = LifePilotAgent()

    EXAMPLE_PROMPTS = [
        "Remind me to submit the report by Friday — mark it high priority",
        "Calculate 18% tax on a $240 purchase, and the total",
        "Search the web for the latest NASA Mars mission news",
        "Save this study note: Photosynthesis converts light to chemical energy",
        "Show my tasks",
    ]

    @app.route("/")
    def index():
        return render_template(
            "index.html",
            examples=EXAMPLE_PROMPTS,
            mode=agent.mode,
            model=agent.model_name,
        )

    @app.route("/api/chat", methods=["POST"])
    def chat():
        data = request.get_json(silent=True) or {}
        message = data.get("message", "")
        result = agent.run(message)
        return jsonify(
            {
                "answer": result.answer,
                "model": result.model,
                "mode": agent.mode,
                "steps": [
                    {
                        "kind": s.kind,
                        "text": s.text,
                        "detail": getattr(s, "detail", {}),
                    }
                    for s in result.steps
                ],
            }
        )

    @app.route("/api/reset", methods=["POST"])
    def reset():
        agent.reset()
        return jsonify({"status": "ok", "mode": agent.mode})

    @app.route("/api/key/status", methods=["GET"])
    def key_status():
        """Report only whether a key is active — never the key itself."""
        return jsonify({"has_key": agent.has_key, "mode": agent.mode})

    @app.route("/api/key/set", methods=["POST"])
    def set_key():
        """Accept a Gemini key from the browser and enable it server-side."""
        data = request.get_json(silent=True) or {}
        ok, message = agent.set_api_key(data.get("api_key", ""))
        return jsonify({"ok": ok, "message": message, "mode": agent.mode}), (200 if ok else 400)

    @app.route("/api/key/clear", methods=["POST"])
    def clear_key():
        """Forget the runtime key, returning the agent to demo mode."""
        agent.api_key = None
        agent._client = None
        agent._model = None
        agent.history.clear()
        return jsonify({"ok": True, "mode": agent.mode})

    if __name__ == "__main__":
        # debug=False keeps the process stable (no watchdog restart) so an
        # in-memory key is not lost and background hosting stays reliable.
        app.run(debug=False, host="0.0.0.0", port=int(os.getenv("PORT", 5000)))
