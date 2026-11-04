"""Keep the Streamlit Community Cloud app awake (run by .github/workflows/keep-alive.yml).

Opens APP_URL in headless Chromium. If Streamlit shows its sleep page, clicks the wake-up button
("Yes, get this app back up!") and waits for the app to load. Succeeds only when the product name is
visible in the page or one of its frames. If it is not visible after the first 150 s, the page is reloaded and
gets another 150 s; only when both attempts fail does it exit 1, so the workflow fails and GitHub emails.
"""
import os
import re
import sys
import time

from playwright.sync_api import TimeoutError as PWTimeout
from playwright.sync_api import sync_playwright

URL = os.environ.get("APP_URL", "").strip()
NAMES = ("财报数字核验", "Earnings Verifier")
WAKE = re.compile(r"get this app back up|wake (it|this app) up", re.I)
ATTEMPT_SECONDS = 150  # per attempt; a cold start (pip install + boot) can take a few minutes
ATTEMPTS = 2           # the second attempt reloads the page first


def name_visible(page):
    for frame in page.frames:  # the app runs in nested iframes
        try:
            text = frame.evaluate("() => document.title + '\\n' + (document.body ? document.body.innerText : '')")
        except Exception:  # noqa: BLE001  (frame navigated away while reading)
            continue
        if any(n in text for n in NAMES):
            return True
    return False


def wait_for_app(page, attempt):
    """Up to ATTEMPT_SECONDS: press the wake-up button if shown, return True once the product name is visible."""
    woke = False
    deadline = time.time() + ATTEMPT_SECONDS
    while time.time() < deadline:
        if name_visible(page):
            print(f"OK: product name visible (attempt {attempt}{', after waking the app' if woke else ''})")
            return True
        button = page.get_by_role("button", name=WAKE)
        if not woke and button.count():
            print("app is asleep: clicking", repr(button.first.inner_text().strip()))
            button.first.click()
            woke = True
        try:
            page.wait_for_load_state("networkidle", timeout=10_000)
        except PWTimeout:
            pass
        time.sleep(5)
    return False


def main():
    if not URL:
        sys.exit("APP_URL is empty: set the repository variable APP_URL (Settings → Secrets and variables → Actions → Variables)")
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")  # Google Chrome preinstalled on GitHub's Ubuntu runners
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        for attempt in range(1, ATTEMPTS + 1):
            if attempt == 1:
                page.goto(URL, wait_until="domcontentloaded", timeout=120_000)
            else:
                print(f"attempt {attempt}: product name not visible yet, reloading the page")
                page.reload(wait_until="domcontentloaded", timeout=120_000)
            print(f"attempt {attempt}: opened", page.url)
            if wait_for_app(page, attempt):
                browser.close()
                return
        page.screenshot(path="keep-alive-failure.png", full_page=True)
        print(f"FAIL: product name not visible after {ATTEMPTS} attempts of {ATTEMPT_SECONDS} s; last URL", page.url)
        browser.close()
        sys.exit(1)


if __name__ == "__main__":
    main()
