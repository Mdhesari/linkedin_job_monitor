# LinkedIn Job Monitor → Telegram Alerts

Checks your LinkedIn job-search URLs every 30 minutes, filters for
Frontend/Full-Stack roles matching your resume skills, skips blacklisted
companies, and pings you on Telegram when something new matches.

> ⚠️ Note: this logs into LinkedIn as you and reads your search results
> page, which is outside LinkedIn's Terms of Service for automated
> access. Keep the interval at 30 min or higher, run it only for your
> own personal job search, and expect to need to re-run the login step
> occasionally if LinkedIn logs you out or shows a security checkpoint.

## 1. Install Python

Install **Python 3.11 or 3.12** from https://www.python.org/downloads/
(check "Add to PATH" during install). Avoid brand-new releases like
3.13/3.14 for now — Playwright's dependencies (`greenlet`) often don't
have prebuilt wheels for them yet, which causes a C-compiler build
error during `pip install`. If you already have a newer Python
installed too, use the Windows launcher to target 3.12 specifically
when creating the venv below (`py -3.12 -m venv .venv`).

## 2. Download this folder

Put all these files in one folder, e.g. `C:\Users\<you>\linkedin-monitor\`.

## 3. Open a terminal in that folder

In File Explorer, open the folder, click the address bar, type `cmd`,
press Enter.

## 4. Create a virtual environment and install dependencies

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
```

You'll need to run `venv\Scripts\activate` every time you open a new
terminal to work with this project.

## 5. Create your Telegram bot

1. In Telegram, message **@BotFather** → `/newbot` → follow the prompts.
   You'll get a **bot token** like `123456789:AAExampleTokenHere`.
2. Message your new bot anything (e.g. "hi") so it can message you back.
3. Get your **chat id**: message **@userinfobot** on Telegram, it replies
   with your numeric chat id. (Or visit
   `https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates` after messaging
   your bot, and look for `"chat":{"id": ...}`.)

## 6. Configure the app

```
copy config.example.json config.json
```

Set the Telegram credentials as environment variables. Do not put them in a
public repository or commit them to `config.json`:

```
$env:LINKEDIN_MONITOR_TELEGRAM_BOT_TOKEN = "your-bot-token"
$env:LINKEDIN_MONITOR_TELEGRAM_CHAT_ID = "your-chat-id"
```

The monitor reads these variables at startup. `config.json` is intentionally
ignored by Git and should contain only your local search and filtering settings.

In `config.json`, configure:
- `search_urls`: paste any LinkedIn job search URLs you want monitored
  (you can add more than one — different keywords, locations, etc.)

The `title_keywords`, `skill_keywords`, and `blacklisted_companies` are
already pre-filled based on your resume and blacklist — edit freely.

## 7. Log into LinkedIn once

```
python linkedin_login.py
```

A browser window opens. Log in manually (handle any verification step
LinkedIn shows you), then press ENTER in the terminal. This saves
`storage_state.json` so the monitor can browse as you without logging
in every cycle.

## 8. Run the monitor

```
python job_monitor.py
```

It will check every URL now, then again every `check_interval_minutes`
(default 30). Leave this terminal window open, or see below to run it
in the background.

Logs are written to `monitor.log`, and jobs already alerted on are
tracked in `seen_jobs.json` (so you won't get duplicate alerts).

## Running it in the background on Windows

**Simplest option:** just minimize the terminal window and leave it
running.

**More robust option (survives reboots):** use Windows Task Scheduler:
1. Open Task Scheduler → Create Task.
2. Trigger: "At log on".
3. Action: "Start a program" →
   Program: `C:\Users\<you>\linkedin-monitor\venv\Scripts\pythonw.exe`
   Arguments: `job_monitor.py`
   Start in: `C:\Users\<you>\linkedin-monitor\`
4. Save. It'll now start silently whenever you log in; check
   `monitor.log` to confirm it's running.

## Troubleshooting

- **No jobs found / 0 job cards detected**: LinkedIn changed its page
   layout. Set `save_debug_html` to `true` temporarily, open the generated
   `debug_last_page.html` locally, then update the selectors in
   `extract_job_cards()` in `job_monitor.py`. Never commit that dump.
- **Logged out / security checkpoint**: re-run `python linkedin_login.py`.
- **No Telegram messages arrive**: double check the bot token/chat id,
  and make sure you've sent the bot at least one message first (bots
  can't message you until you've messaged them).
- **Too many/too few matches**: tune `title_keywords` and
  `skill_keywords` in `config.json`.
