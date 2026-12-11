"""Test script: runs realistic tasks through the LifePilot agent.

Usage:  python test_agent.py
Prints each task, the tools the agent chose, and the final answer.
"""

from lifepilot import LifePilotAgent

TASKS = [
    "Remind me to submit the quarterly report by Friday — high priority",
    "What is 18% tax on a $240 purchase, and what's the total?",
    "Search the web for the latest Mars mission news",
    "Save this note: Team meeting notes — launch moved to Q3",
    "Show my tasks",
    "sqrt(144) + 2**3",
]


def main() -> None:
    import sys
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    agent = LifePilotAgent()
    print(f"Mode: {agent.mode}  |  Model: {agent.model_name}\n")
    for i, task in enumerate(TASKS, 1):
        print("=" * 72)
        print(f"TASK {i}: {task}")
        result = agent.run(task)
        tools = [s.detail.get("tool") for s in result.steps if s.kind == "tool_call"]
        print(f"TOOLS CHOSEN: {tools if tools else '(none)'}")
        print("-" * 72)
        print(result.answer)
        print()


if __name__ == "__main__":
    main()
