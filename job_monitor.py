"""
LinkedIn Job Monitor
---------------------
Checks a list of LinkedIn job-search result URLs on a schedule, filters
jobs by title/skill relevance and a company blacklist, and sends a
Telegram alert for every new match.

Setup:
    1. pip install -r requirements.txt
    2. playwright install chromium
    3. python linkedin_login.py         (one-time, saves storage_state.json)
    4. cp config.example.json config.json   and fill in your values
    5. python job_monitor.py

Notes:
    - LinkedIn's page markup changes periodically. If job cards stop being
      detected, check the DEBUG html dump (debug_last_page.html) and
      update the selectors in `extract_job_cards()`.
    - This scrapes on your behalf, logged in as you. Keep the interval
      reasonable (30 min is fine) to avoid unnecessary load/rate limiting.
"""
import json
import os
import random
import re
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

from telegram_alert import send_telegram_message, format_job_message

BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR / ".env")
CONFIG_FILE = BASE_DIR / "config.json"
STORAGE_STATE_FILE = BASE_DIR / "storage_state.json"
SEEN_JOBS_FILE = BASE_DIR / "seen_jobs.json"
LOG_FILE = BASE_DIR / "monitor.log"


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------

def log(msg: str):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def load_config() -> dict:
    if not CONFIG_FILE.exists():
        raise FileNotFoundError(
            "config.json not found. Copy config.example.json to config.json "
            "and fill in your Telegram bot token, chat id, and search URLs."
        )
    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        config = json.load(f)

    config["telegram_bot_token"] = os.environ.get(
        "LINKEDIN_MONITOR_TELEGRAM_BOT_TOKEN", ""
    ).strip()
    config["telegram_chat_id"] = os.environ.get(
        "LINKEDIN_MONITOR_TELEGRAM_CHAT_ID", ""
    ).strip()
    if not config["telegram_bot_token"] or not config["telegram_chat_id"]:
        raise ValueError(
            "Set LINKEDIN_MONITOR_TELEGRAM_BOT_TOKEN and "
            "LINKEDIN_MONITOR_TELEGRAM_CHAT_ID before running."
        )
    return config


def load_seen_jobs() -> dict:
    if SEEN_JOBS_FILE.exists():
        with open(SEEN_JOBS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_seen_jobs(seen: dict):
    with open(SEEN_JOBS_FILE, "w", encoding="utf-8") as f:
        json.dump(seen, f, indent=2)


def normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", (text or "").lower()).strip()


# ---------------------------------------------------------------------------
# Filtering logic
# ---------------------------------------------------------------------------

def is_blacklisted(company: str, blacklist: list) -> bool:
    norm_company = normalize(company)
    for entry in blacklist:
        norm_entry = normalize(entry)
        if norm_entry and norm_entry in norm_company:
            return True
    return False


def title_is_relevant(title: str, title_keywords: list) -> bool:
    norm_title = normalize(title)
    return any(normalize(kw) in norm_title for kw in title_keywords)


def matched_skill_keywords(text: str, skill_keywords: list) -> list:
    norm_text = normalize(text)
    return [kw for kw in skill_keywords if normalize(kw) in norm_text]


# ---------------------------------------------------------------------------
# Fetch full job description (best-effort, public guest endpoint)
# ---------------------------------------------------------------------------

def fetch_job_details(job_id: str) -> dict:
    """Best-effort fetch of the public job description AND applicant
    count via LinkedIn's guest job-posting endpoint.
    Returns {"description": str, "applicant_count": int | None}."""
    result = {"description": "", "applicant_count": None}
    if not job_id:
        return result
    url = f"https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
        )
    }
    try:
        resp = requests.get(url, headers=headers, timeout=10)
        if resp.status_code != 200:
            return result
        soup = BeautifulSoup(resp.text, "html.parser")

        desc_div = soup.find("div", class_=re.compile("description__text"))
        if desc_div:
            result["description"] = desc_div.get_text(separator=" ", strip=True)
        else:
            result["description"] = soup.get_text(separator=" ", strip=True)[:3000]

        applicants_el = soup.find(class_=re.compile("num-applicants__caption"))
        if applicants_el:
            m = re.search(r"(\d[\d,]*)", applicants_el.get_text())
            if m:
                result["applicant_count"] = int(m.group(1).replace(",", ""))

        return result
    except requests.RequestException:
        return result


# ---------------------------------------------------------------------------
# Scraping
# ---------------------------------------------------------------------------

def extract_job_cards(page, max_jobs: int) -> list:
    """Extract job cards from a LinkedIn job search results page.
    Uses several fallback selector strategies since LinkedIn's DOM
    changes frequently."""

    # Try to scroll the results list to load more lazy-loaded cards.
    try:
        list_container = page.locator(
            "div.scaffold-layout__list, div.jobs-search-results-list"
        ).first
        for _ in range(6):
            list_container.evaluate("el => el.scrollTo(0, el.scrollHeight)")
            page.wait_for_timeout(600)
    except Exception:
        pass

    card_selector_candidates = [
        "li[data-occludable-job-id]",
        "li.jobs-search-results__list-item",
        "div.job-card-container",
        "div.base-card",
    ]

    cards = []
    for selector in card_selector_candidates:
        found = page.locator(selector)
        count = found.count()
        if count > 0:
            cards = [found.nth(i) for i in range(min(count, max_jobs))]
            break

    results = []
    for card in cards:
        try:
            job_id = card.get_attribute("data-occludable-job-id")

            title_el = card.locator(
                "a.job-card-list__title, "
                "a.job-card-container__link, "
                "a.base-card__full-link, "
                "h3.base-search-card__title"
            ).first
            title = title_el.inner_text().strip() if title_el.count() else ""
            link = title_el.get_attribute("href") if title_el.count() else ""

            company_el = card.locator(
                ".artdeco-entity-lockup__subtitle, "
                ".job-card-container__primary-description, "
                "h4.base-search-card__subtitle"
            ).first
            company = company_el.inner_text().strip() if company_el.count() else ""

            location_el = card.locator(
                ".job-card-container__metadata-item, "
                ".job-search-card__location"
            ).first
            location = location_el.inner_text().strip() if location_el.count() else ""

            if not job_id and link:
                m = re.search(r"(\d{8,})", link)
                if m:
                    job_id = m.group(1)

            if not title or not link:
                continue

            results.append({
                "job_id": job_id or link,
                "title": title,
                "company": company,
                "location": location,
                "link": link.split("?")[0] if link else link,
            })
        except Exception as e:
            log(f"  [warn] failed to parse a job card: {e}")
            continue

    return results


def check_search_url(page, url: str, max_jobs: int, save_debug_html: bool = False) -> list:
    log(f"Checking: {url}")
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(2500)
    except PlaywrightTimeoutError:
        log("  [warn] page load timed out, continuing with whatever loaded")

    if save_debug_html:
        try:
            (BASE_DIR / "debug_last_page.html").write_text(page.content(), encoding="utf-8")
        except Exception:
            pass

    jobs = extract_job_cards(page, max_jobs)
    log(f"  found {len(jobs)} job card(s) on page")
    return jobs


# ---------------------------------------------------------------------------
# Main check cycle
# ---------------------------------------------------------------------------

def run_check_cycle(config: dict):
    seen = load_seen_jobs()
    new_matches = []

    if not STORAGE_STATE_FILE.exists():
        log("ERROR: storage_state.json not found. Run `python linkedin_login.py` first.")
        return

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=config.get("headless", True))
        context = browser.new_context(storage_state=str(STORAGE_STATE_FILE))
        page = context.new_page()

        for url in config["search_urls"]:
            try:
                jobs = check_search_url(
                    page,
                    url,
                    config.get("max_jobs_per_search_url", 25),
                    config.get("save_debug_html", False),
                )
            except Exception as e:
                log(f"  [error] failed checking {url}: {e}")
                traceback.print_exc()
                continue

            for job in jobs:
                job_id = job["job_id"]
                if job_id in seen:
                    continue  # already processed

                seen[job_id] = datetime.now(timezone.utc).isoformat()

                if is_blacklisted(job["company"], config.get("blacklisted_companies", [])):
                    log(f"  [skip-blacklist] {job['title']} @ {job['company']}")
                    continue

                if not title_is_relevant(job["title"], config.get("title_keywords", [])):
                    log(f"  [skip-not-relevant] {job['title']} @ {job['company']}")
                    continue

                details = fetch_job_details(job_id)

                applicant_count = details.get("applicant_count")
                max_applicants = config.get("max_applicants")
                if applicant_count is not None and max_applicants is not None \
                        and applicant_count > max_applicants:
                    log(f"  [skip-too-many-applicants] {job['title']} @ {job['company']} "
                        f"({applicant_count} applicants)")
                    continue

                skill_hits = []
                if config.get("fetch_full_description", True) and details.get("description"):
                    skill_hits = matched_skill_keywords(details["description"], config.get("skill_keywords", []))

                job["matched_skill_keywords"] = skill_hits
                job["applicant_count"] = applicant_count
                log(f"  [MATCH] {job['title']} @ {job['company']}")
                new_matches.append(job)

        browser.close()

    save_seen_jobs(seen)

    if new_matches:
        for job in new_matches:
            msg = format_job_message(job)
            send_telegram_message(
                config["telegram_bot_token"],
                config["telegram_chat_id"],
                msg,
            )
            time.sleep(1)  # be gentle with Telegram's rate limits
        log(f"Sent {len(new_matches)} Telegram alert(s).")
    else:
        log("No new matching jobs this cycle.")


def main():
    config = load_config()
    min_interval = config.get("check_interval_minutes_min", 5)
    max_interval = config.get("check_interval_minutes_max", 20)

    log("=" * 60)
    log("LinkedIn Job Monitor starting.")
    log(f"Checking {len(config['search_urls'])} URL(s) every {min_interval}-{max_interval} minutes (random).")
    log("Press Ctrl+C to stop.")
    log("=" * 60)

    while True:        
        try:
            config = load_config()
            min_interval = config.get("check_interval_minutes_min", 5)
            max_interval = config.get("check_interval_minutes_max", 20)
        except Exception as e:
            log(f"[warn] failed to reload config.json, using previous values: {e}")

        try:
            run_check_cycle(config)
            interval_minutes =  int(time.time()) % 18 + 1
        except Exception as e:
            log(f"[fatal-in-cycle] {e}")
            traceback.print_exc()

        interval_minutes = random.uniform(min_interval, max_interval)
        log(f"Sleeping for {interval_minutes:.1f} minutes...\n")
        time.sleep(interval_minutes * 60)


if __name__ == "__main__":
    main()
