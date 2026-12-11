"""LifePilot agent core.

A small but genuine agent loop:

    user request -> LLM decides which tool(s) to call
                 -> tools execute
                 -> observations are fed back to the LLM
                 -> final answer

When a Gemini API key is configured the agent uses Google's native
function-calling (the LLM truly chooses tools). Otherwise a built-in
deterministic planner keeps the app fully functional for demos and testing.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any, Callable

from dotenv import load_dotenv

from .tools import calculator, file_manager, task_planner, web_search

load_dotenv()

SYSTEM_PROMPT = """You are LifePilot, a friendly and concise personal productivity assistant.
You have tools you can call when they help. You decide yourself whether to use a tool.

Your tools:
- calculator: evaluate math expressions (budgets, percentages, conversions).
- web_search: look up current facts, news, definitions, how-tos.
- task_planner: add/complete/list tasks in the user's to-do list.
- file_manager: save or read notes and lists in the private workspace.

Guidelines:
- Answer clearly and usefully. Be concise but complete.
- Use tools when they genuinely improve the answer; do not call them for chit-chat.
- When you use a tool, base your final answer on what the tool returned.
- If a tool fails, say so gracefully and still give the best answer you can.
- Use Markdown for structure (headings, bullet lists) when helpful.
"""

# Tool registry: name -> (callable, description)
TOOLS: dict[str, tuple[Callable[..., str], str]] = {
    calculator.TOOL_NAME: (calculator.run, calculator.TOOL_DESCRIPTION),
    web_search.TOOL_NAME: (web_search.run, web_search.TOOL_DESCRIPTION),
    task_planner.TOOL_NAME: (task_planner.run, task_planner.TOOL_DESCRIPTION),
    file_manager.TOOL_NAME: (file_manager.run, file_manager.TOOL_DESCRIPTION),
}


@dataclass
class AgentStep:
    """One recorded step of the agent's reasoning trace."""

    kind: str  # "thought" | "tool_call" | "tool_result" | "answer"
    text: str
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentResult:
    answer: str
    steps: list[AgentStep]
    model: str


# ---------------------------------------------------------------------------
# Gemini function declarations
# ---------------------------------------------------------------------------

def _gemini_declarations() -> list[dict]:
    def fn(name: str, description: str, params: dict, required: list[str]) -> dict:
        return {
            "name": name,
            "description": description,
            "parameters": {
                "type": "OBJECT",
                "properties": params,
                "required": required,
            },
        }

    return [
        fn(
            "calculator",
            calculator.TOOL_DESCRIPTION,
            {"expression": {"type": "STRING", "description": "Math expression to evaluate"}},
            ["expression"],
        ),
        fn(
            "web_search",
            web_search.TOOL_DESCRIPTION,
            {"query": {"type": "STRING", "description": "Search query"}},
            ["query"],
        ),
        fn(
            "task_planner",
            task_planner.TOOL_DESCRIPTION,
            {
                "action": {"type": "STRING", "description": "add, complete, list, or clear"},
                "task": {"type": "STRING", "description": "Task text for add"},
                "priority": {"type": "STRING", "description": "high, medium, or low"},
                "task_id": {"type": "STRING", "description": "Numeric id for complete"},
            },
            ["action"],
        ),
        fn(
            "file_manager",
            file_manager.TOOL_DESCRIPTION,
            {
                "action": {"type": "STRING", "description": "write, read, or list"},
                "filename": {"type": "STRING", "description": "Simple file name"},
                "content": {"type": "STRING", "description": "Text to write"},
            },
            ["action"],
        ),
    ]


# ---------------------------------------------------------------------------
# Main agent class
# ---------------------------------------------------------------------------

class LifePilotAgent:
    def __init__(self) -> None:
        self.model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        self.api_key: str | None = None
        self._client = None
        self._types = None
        self._model = None
        self.history: list[dict[str, Any]] = []
        self._init_error: str | None = None
        # A key from the environment / Streamlit Secrets is used automatically;
        # otherwise the user can supply one at runtime through the UI.
        env_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
        if env_key:
            self.set_api_key(env_key)

    def set_api_key(self, key: str) -> tuple[bool, str]:
        """Enable Gemini mode with a user-provided key (kept in memory only).

        Returns (success, message). The key is never written to disk or logged.
        """
        key = (key or "").strip()
        if not key:
            return False, "Please enter an API key."
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=key)
            # Validate the key with a tiny request before committing to it.
            client.models.generate_content(
                model=self.model_name,
                contents="Reply with the single word: ready",
                config=types.GenerateContentConfig(
                    max_output_tokens=8, temperature=0
                ),
            )
            self.api_key = key
            self._client = client
            self._types = types
            self._model = client.models
            self._init_error = None
            self.history.clear()
            return True, "Gemini connected. The agent is now using your key."
        except Exception as exc:
            msg = str(exc)
            self.api_key = None
            self._client = None
            self._model = None
            self._init_error = f"{type(exc).__name__}: {msg}"
            if "403" in msg or "PERMISSION_DENIED" in msg or "ACCESS_DENIED" in msg:
                return False, (
                    "The key was recognized, but the Generative Language API is "
                    "blocked for this project. Enable it at "
                    "https://console.cloud.google.com/apis/library/generativelanguage.googleapis.com "
                    "(or create a fresh key at https://aistudio.google.com/app/apikey), then try again. "
                    "The app stays in demo mode meanwhile."
                )
            if "400" in msg or "INVALID_ARGUMENT" in msg or "API_KEY_INVALID" in msg:
                return False, (
                    "That key is not valid. Check it and try again — get a free key "
                    "at https://aistudio.google.com/app/apikey. Demo mode is still active."
                )
            if "429" in msg or "RESOURCE_EXHAUSTED" in msg or "quota" in msg.lower():
                return False, (
                    "The key is valid but its quota/rate limit is exhausted. Try again "
                    "later or use another key. Demo mode is still active."
                )
            # Unknown/transient error: give the short raw message.
            return False, f"Could not verify that key ({type(exc).__name__}). Demo mode remains active: {msg[:160]}"

    @property
    def has_key(self) -> bool:
        return bool(self.api_key)

    @property
    def mode(self) -> str:
        return "gemini" if self._model is not None else "demo"

    def reset(self) -> None:
        self.history.clear()

    # -- tool execution ---------------------------------------------------
    def _call_tool(self, name: str, args: dict[str, Any]) -> str:
        func, _ = TOOLS.get(name, (None, None))
        if func is None:
            return f"Error: unknown tool '{name}'."
        # Drop arguments the function doesn't accept.
        import inspect

        valid = set(inspect.signature(func).parameters)
        clean = {k: v for k, v in args.items() if k in valid and v is not None}
        try:
            return str(func(**clean))
        except Exception as exc:
            return f"Tool error: {type(exc).__name__}: {exc}"

    # -- Gemini path -------------------------------------------------------
    def _run_gemini(self, user_input: str) -> AgentResult:
        types = self._types
        steps: list[AgentStep] = []
        contents: list[Any] = [
            types.Content(role="user", parts=[types.Part(text=SYSTEM_PROMPT)]),
            types.Content(role="model", parts=[types.Part(text="Understood. I am LifePilot.")]),
        ]
        # replay recent history for conversational continuity
        for turn in self.history[-6:]:
            contents.append(
                types.Content(role="user", parts=[types.Part(text=turn["user"])])
            )
            contents.append(
                types.Content(role="model", parts=[types.Part(text=turn["answer"])])
            )
        contents.append(
            types.Content(role="user", parts=[types.Part(text=user_input)])
        )

        config = types.GenerateContentConfig(
            tools=[types.Tool(function_declarations=_gemini_declarations())],
            temperature=0.4,
        )

        for _ in range(6):  # allow chained tool calls, with a safety bound
            response = self._model.generate_content(
                model=self.model_name, contents=contents, config=config
            )
            candidate = response.candidates[0]
            parts = candidate.content.parts
            function_calls = [
                p for p in parts if getattr(p, "function_call", None)
            ]

            if not function_calls:
                answer = "".join(
                    p.text for p in parts if getattr(p, "text", None)
                ).strip()
                if not answer:
                    answer = "I couldn't produce an answer. Please try again."
                steps.append(AgentStep("answer", answer))
                return AgentResult(answer, steps, self.model_name)

            contents.append(candidate.content)
            follow_up_parts = []
            for part in function_calls:
                call = part.function_call
                name = call.name
                args = dict(call.args or {})
                steps.append(
                    AgentStep(
                        "tool_call",
                        f"Called {name}({json.dumps(args, ensure_ascii=False)})",
                        {"tool": name, "args": args},
                    )
                )
                result = self._call_tool(name, args)
                steps.append(
                    AgentStep(
                        "tool_result", result, {"tool": name, "result": result}
                    )
                )
                follow_up_parts.append(
                    types.Part(
                        function_response=types.FunctionResponse(
                            name=name, response={"result": result}
                        )
                    )
                )
            contents.append(
                types.Content(role="tool", parts=follow_up_parts)
            )

        answer = "I reached my tool-call limit. Here is what I gathered so far."
        if steps:
            answer += "\n\n" + "\n\n".join(s.text for s in steps if s.kind == "tool_result")
        steps.append(AgentStep("answer", answer))
        return AgentResult(answer, steps, self.model_name)

    # -- Deterministic fallback path -------------------------------------
    def _decide_demo(self, user_input: str) -> list[tuple[str, dict[str, Any], str]]:
        """Return (tool, args, thought) triples chosen by simple intent rules."""
        text = user_input.lower()
        decisions: list[tuple[str, dict[str, Any], str]] = []

        # --- file manager intents (checked before planner/search) ---
        fname_match = re.search(r"\b([\w\-]+\.(?:txt|md|csv))\b", text)
        if re.search(r"\b(?:save|write|store|note down|keep a note|create a note|record)\b", text):
            fname = fname_match.group(1) if fname_match else "life_pilot_note.txt"
            # Everything after "note:" / "note that" / "this:" is the content.
            content_match = re.search(
                r"(?:note|this|that|following)\s*[:\-]\s*(.+)", user_input, re.IGNORECASE
            )
            content = content_match.group(1).strip() if content_match else user_input.strip()
            decisions.append(
                (
                    "file_manager",
                    {"action": "write", "filename": fname, "content": content},
                    "User wants to save information to a file.",
                )
            )
        elif fname_match and re.search(r"\b(?:read|open|show|load)\b", text):
            decisions.append(
                ("file_manager", {"action": "read", "filename": fname_match.group(1)},
                 "User wants to read a saved file.")
            )
        elif re.search(r"\b(?:list|show|what)\b.*?\b(?:files|notes|workspace)\b", text):
            decisions.append(
                ("file_manager", {"action": "list"}, "User wants to see saved files.")
            )

        # --- task planner intents ---
        complete_match = re.search(
            r"\b(?:complete|finish|mark|done with|check off)\b.*?(?:task\s*)?#?(\d+)",
            text,
        )
        list_match = (
            text.strip() in {"list tasks", "my tasks", "show tasks", "what tasks", "to do list", "todo list"}
            or bool(re.search(r"\b(?:what(?:'s| is| are)? on my (?:to-?do|list|plate)|list my tasks|show my tasks|show my to-?do)\b", text))
        )
        add_match = re.search(
            r"\b(?:remind me to|add (?:a )?task|add to (?:my )?(?:to-?do|list)|"
            r"put .* on my (?:to-?do|list)|remember to|create a task)\b[\s:,-]*(.+)",
            text,
        )
        if complete_match:
            decisions.append(
                ("task_planner",
                 {"action": "complete", "task_id": complete_match.group(1)},
                 "User wants to mark a task complete.")
            )
        elif list_match:
            decisions.append(("task_planner", {"action": "list"}, "User wants to see their tasks."))
        elif add_match:
            task_text = re.split(r"\s+[—–-]\s+", add_match.group(1).strip())[0]
            task_text = task_text.strip().rstrip(".!,")
            priority = "high" if re.search(r"\b(?:urgent|important|high priority)\b", text) else "medium"
            decisions.append(
                ("task_planner",
                 {"action": "add", "task": task_text, "priority": priority},
                 "User wants to remember a task.")
            )

        # --- web search intents ---
        if re.search(
            r"\b(?:search|look up|google|find out|latest|news|current|weather|"
            r"what(?:'s| is) the (?:time|date)|who is|define)\b",
            text,
        ):
            query = re.sub(
                r"^(?:please\s+)?(?:can you\s+)?(?:search (?:the web)?(?:\s+for)?|look up|google|find out about|tell me about)\s*",
                "",
                user_input,
                flags=re.IGNORECASE,
            )
            query = re.sub(r"^(?:the\s+)?(?:latest|recent|current)\s+", "", query, flags=re.IGNORECASE)
            query = query.strip().rstrip("?.")
            decisions.append(
                ("web_search", {"query": query or user_input},
                 "User wants up-to-date external information.")
            )

        # --- calculator intents ---
        # Run math extraction whenever the request contains a digit and math cues,
        # unless another tool already claimed the turn.
        has_digit = bool(re.search(r"\d", text))
        has_math_cue = bool(
            re.search(r"[+\-*/%^()]|\b(?:percent|calculate|compute|total|tax|budget|cost|price|convert|plus|minus|times|divided)\b", text)
        )
        if not decisions and has_digit and has_math_cue:
            expr = self._extract_math(user_input)
            if expr:
                decisions.append(
                    ("calculator", {"expression": expr},
                     "User wants a math calculation.")
                )
        return decisions

    @staticmethod
    def _extract_math(text: str) -> str | None:
        """Pull a clean arithmetic expression out of a natural-language request."""
        s = text.strip().rstrip("?.")
        s = re.sub(
            r"^(?:please\s+)?(?:can you\s+)?(?:calculate|compute|what is|what's|how much is|tell me)\s*",
            "", s, flags=re.IGNORECASE,
        )
        s = s.replace("plus", "+").replace("minus", "-").replace("times", "*") \
             .replace("multiplied by", "*").replace("divided by", "/").replace("^", "**")

        # "18% tax on a $240 purchase" / "15% of 200" -> "(18/100) * 240"
        pct = re.search(r"([\d.]+)%\s*(?:of|tax on|on)\s*(?:a\s+)?\$?\s*([\d.]+)", s)
        if pct:
            return f"({pct.group(1)}/100) * {pct.group(2)}"

        # Plain math expression possibly with functions like sqrt/round/abs.
        mathish = r"[\s\d$+\-*/().%a-zA-Z_]+"
        if re.fullmatch(mathish, s) and re.search(r"[+\-*/()]", s):
            clean = s.replace("$", "").replace(",", "")
            if re.search(r"\d", clean):
                return clean
        return None

    def _demo_answer(self, user_input: str, results: list[tuple[str, dict, str, str]]) -> str:
        if not results:
            return (
                "Hi! I'm LifePilot, your productivity assistant. I can help you "
                "**plan tasks**, **do math**, **search the web**, and **save notes**. "
                "Try one of the example prompts on the left!"
            )
        parts = []
        for tool, args, thought, result in results:
            if tool == "calculator":
                match = re.search(r"=\s*([-\d.]+)$", result)
                value = match.group(1) if match else result
                parts.append(f"**Result:** {value}\n\n{result}")
            elif tool == "task_planner":
                if args.get("action") == "list":
                    parts.append(result)
                else:
                    parts.append(f"Done. {result}")
            elif tool == "file_manager":
                if args.get("action") == "write":
                    parts.append(f"I've saved that for you. {result}")
                else:
                    parts.append(result)
            elif tool == "web_search":
                parts.append(
                    "Here's what I found on the web:\n\n"
                    + result
                    + "\n\n_(I couldn't verify the live pages, so double-check critical details.)_"
                )
            else:
                parts.append(result)
        if len(results) > 1:
            return "\n\n---\n\n".join(parts)
        return "\n\n".join(parts)

    def _run_demo(self, user_input: str) -> AgentResult:
        steps: list[AgentStep] = []
        results: list[tuple[str, dict, str, str]] = []
        for tool, args, thought in self._decide_demo(user_input):
            steps.append(AgentStep("thought", thought))
            steps.append(
                AgentStep(
                    "tool_call",
                    f"Called {tool}({json.dumps(args, ensure_ascii=False)})",
                    {"tool": tool, "args": args},
                )
            )
            result = self._call_tool(tool, args)
            steps.append(AgentStep("tool_result", result, {"tool": tool, "result": result}))
            results.append((tool, args, thought, result))
        answer = self._demo_answer(user_input, results)
        steps.append(AgentStep("answer", answer))
        return AgentResult(answer, steps, "LifePilot-Simulator")

    # -- public API -------------------------------------------------------
    def run(self, user_input: str) -> AgentResult:
        user_input = (user_input or "").strip()
        if not user_input:
            return AgentResult(
                "Please type a message.", [AgentStep("answer", "Please type a message.")], self.mode
            )
        result = (
            self._run_gemini(user_input)
            if self._model is not None
            else self._run_demo(user_input)
        )
        self.history.append({"user": user_input, "answer": result.answer})
        return result
