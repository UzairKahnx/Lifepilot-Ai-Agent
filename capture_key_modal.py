"""Capture a screenshot of the 'Add API key' modal in the Flask UI."""

from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent / "screenshots"
OUT.mkdir(exist_ok=True)


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        page.goto("http://127.0.0.1:5000/", wait_until="networkidle")
        page.click("#openKeyModal")
        page.wait_for_timeout(600)
        page.screenshot(path=str(OUT / "05_api_key_input.png"), full_page=False)
        print("Saved 05_api_key_input.png")
        browser.close()


if __name__ == "__main__":
    main()
