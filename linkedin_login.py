"""
Run this ONCE to log into LinkedIn manually in a real browser window.
It saves your session (cookies) to storage_state.json so job_monitor.py
can reuse it without you logging in every 30 minutes.

Usage:
    python linkedin_login.py
"""
from playwright.sync_api import sync_playwright

STORAGE_STATE_FILE = "storage_state.json"


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        context = browser.new_context()
        page = context.new_page()
        page.goto("https://www.linkedin.com/login")

        print("\n" + "=" * 70)
        print("A browser window has opened.")
        print("1. Log into LinkedIn manually (enter email/password, solve any")
        print("   verification/captcha/2FA challenge LinkedIn shows you).")
        print("2. Once you can see your LinkedIn feed, come back to this")
        print("   terminal and press ENTER.")
        print("=" * 70 + "\n")
        input("Press ENTER once you are fully logged in... ")

        context.storage_state(path=STORAGE_STATE_FILE)
        print(f"Session saved to {STORAGE_STATE_FILE}. You can now run job_monitor.py")

        browser.close()


if __name__ == "__main__":
    main()
