"""Capture a screenshot of the Streamlit version of LifePilot."""

from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent / "screenshots"
OUT.mkdir(exist_ok=True)


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        page.goto("http://127.0.0.1:8501/", wait_until="networkidle")
        page.wait_for_timeout(2500)

        chat = page.locator('[data-testid="stChatInput"] textarea')
        if chat.count() == 0:
            chat = page.locator("textarea")
        if chat.count():
            chat.first.fill("What is 18% tax on a $240 purchase?")
            chat.first.press("Enter")
            page.wait_for_timeout(3000)

        page.screenshot(path=str(OUT / "04_streamlit.png"), full_page=False)
        print("Saved 04_streamlit.png")
        browser.close()


if __name__ == "__main__":
    main()
