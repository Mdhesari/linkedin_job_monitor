"""Small helper for sending Telegram messages via the Bot API."""
import requests

TELEGRAM_API = "https://api.telegram.org/bot{token}/sendMessage"


def send_telegram_message(bot_token: str, chat_id: str, text: str) -> bool:
    """Send a message via Telegram bot. Returns True on success."""
    url = TELEGRAM_API.format(token=bot_token)
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "Markdown",
        "disable_web_page_preview": False,
    }
    try:
        resp = requests.post(url, data=payload, timeout=15)
        if resp.status_code != 200:
            print(f"[telegram] Failed to send message: {resp.status_code} {resp.text}")
            return False
        return True
    except requests.RequestException as e:
        print(f"[telegram] Exception sending message: {e}")
        return False


def format_job_message(job: dict) -> str:
    title = job.get("title", "Unknown title")
    company = job.get("company", "Unknown company")
    location = job.get("location", "")
    link = job.get("link", "")
    matched = job.get("matched_skill_keywords", [])

    lines = [
        f"*{title}*",
        f"{company}",
    ]
    if location:
        lines.append(f"{location}")
    if job.get("applicant_count") is not None:
        lines.append(f"{job['applicant_count']} Applicants")
    if matched:
        lines.append(f"Skills matched: {', '.join(matched)}")
    if link:
        lines.append(f"https://www.linkedin.com{link}")

    return "\n".join(lines)
