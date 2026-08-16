"""
Interactive Panopto cookie acquisition.

Not unit-tested beyond `is_panopto_url` — this opens a real browser window
and requires a human to complete institutional SSO/MFA. Verify manually via
`lecturepipe auth refresh` against a real Panopto login URL.
"""
import time
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright


def is_panopto_url(url: str) -> bool:
    return "panopto" in urlparse(url).netloc.lower()


def refresh_cookies(login_url: str, cookies_out_path: str, timeout_s: float = 300) -> str:
    deadline = time.monotonic() + timeout_s
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        context = browser.new_context()
        page = context.new_page()
        page.goto(login_url)

        while time.monotonic() < deadline:
            if is_panopto_url(page.url):
                break
            time.sleep(1)
        else:
            browser.close()
            raise TimeoutError(f"did not reach a Panopto page within {timeout_s}s")

        cookies = context.cookies()
        with open(cookies_out_path, "w") as f:
            for c in cookies:
                f.write("\t".join([
                    c["domain"], "TRUE", c["path"],
                    "TRUE" if c.get("secure") else "FALSE",
                    str(int(c.get("expires", 0)) if c.get("expires", -1) > 0 else 0),
                    c["name"], c["value"],
                ]) + "\n")

        browser.close()

    return cookies_out_path
