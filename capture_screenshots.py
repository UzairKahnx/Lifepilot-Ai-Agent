"""Capture demo screenshots of the running LifePilot web app.

Run while `python -m lifepilot.app` is serving on localhost:5000.
"""

from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent / "screenshots"
OUT.mkdir(exist_ok=True)
URL = "http://127.0.0.1:5000/"


def send(page, text: str) -> None:
    before = page.locator(".message.assistant").count()
    page.fill("#messageInput", text)
    page.click("#sendBtn")
    # Wait until a new assistant answer exists and no typing indicator remains.
    page.wait_for_function(
        """(n) => document.querySelectorAll('.message.assistant').length > n
                 && !document.querySelector('.typing')""",
        arg=before,
        timeout=15000,
    )
    page.wait_for_timeout(250)


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()

        # 1 — Landing page with welcome hero and capability cards
        page.goto(URL, wait_until="networkidle")
        page.screenshot(path=str(OUT / "01_landing.png"), full_page=True)
        print("Saved 01_landing.png")

        # Start from a clean conversation before the demo dialogue.
        page.click("#newChatBtn")
        page.wait_for_timeout(300)

        # 2 — Conversation showing several tool-using tasks
        send(page, "Remind me to submit the quarterly report by Friday — high priority")
        send(page, "What is 18% tax on a $240 purchase, and what's the total?")
        send(page, "Search the web for NASA Mars mission news")
        send(page, "Show my tasks")
        # Show the conversation from the first message for a clean demo shot.
        page.set_viewport_size({"width": 1440, "height": 1600})
        page.eval_on_selector("#chatArea", "el => el.scrollTop = 0")
        page.wait_for_timeout(300)
        page.screenshot(path=str(OUT / "02_conversation.png"), full_page=False)
        print("Saved 02_conversation.png")

        # 3 — Expand the tool trace on the calculator answer and zoom in
        toggles = page.query_selector_all(".trace-toggle")
        if toggles:
            toggles[1].click()  # calculator trace
            page.wait_for_timeout(300)
            page.set_viewport_size({"width": 1440, "height": 1000})
            # Centre the expanded trace in view.
            page.eval_on_selector(
                ".tool-trace:has(.trace-body.open)", "el => el.scrollIntoView({block: 'center'})"
            )
            page.wait_for_timeout(300)
            page.screenshot(path=str(OUT / "03_tool_trace.png"), full_page=False)
            print("Saved 03_tool_trace.png")

        browser.close()


if __name__ == "__main__":
    main()
