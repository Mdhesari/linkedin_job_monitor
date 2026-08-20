# LinkedIn Job Monitor

This script checks LinkedIn job search pages, filters matching jobs, and sends
new matches to Telegram.

Use it only for your own job search. LinkedIn may require you to log in again
or show a security check.

## 1. Install

Use Python 3.11 or 3.12. Open PowerShell in the project folder and run the following commands in order:

```powershell
py -3.12 -m venv .venv
```

```powershell
.\.venv\Scripts\activate
```

```powershell
python -m pip install -r requirements.txt
```

```powershell
playwright install chromium
```

Remember to always activate the environment again whenever you open a new terminal:

```powershell
.\.venv\Scripts\activate
```

## 2. Create local config

Copy the example file. This creates a local file that is ignored by Git:

```powershell
Copy-Item config.example.json config.json
```

Open `config.json` and change these settings:

- `search_urls`: LinkedIn job search URLs to monitor.
- `title_keywords`: words that must appear in a job title.
- `skill_keywords`: skills used for matching and reporting.
- `blacklisted_companies`: company names to skip.
- `check_interval_minutes_min` and `check_interval_minutes_max`: polling range.
- `max_jobs_per_search_url`: maximum jobs read from each search page.
- `headless`: use `true` for background operation or `false` while troubleshooting.

Do not put Telegram credentials in `config.json` or commit that file.

## 3. Set Telegram credentials

Create a bot with `@BotFather`, send it one message, and get its chat ID.
Create your local `.env` file from the example:

```powershell
Copy-Item .env.example .env
```

Open `.env` and set these variables:

```env
LINKEDIN_MONITOR_TELEGRAM_BOT_TOKEN=your-bot-token
LINKEDIN_MONITOR_TELEGRAM_CHAT_ID=your-chat-id
```

`.env` is ignored by Git. Never commit it or share its values.

## 4. Create a LinkedIn session

Run this once in the activated virtual environment:

```powershell
python linkedin_login.py
```

Log in manually in the browser window. Complete any verification or 2FA,
return to the terminal, and __press ENTER__. The script creates
`storage_state.json`, which contains your LinkedIn session. Keep it private.

Run `python linkedin_login.py` again if LinkedIn logs you out.

## 5. Find jobs

Start the monitor:

```powershell
python job_monitor.py
```

It checks the configured search URLs, sends new matches to Telegram, writes
logs to `monitor.log`, and stores already-seen job IDs in `seen_jobs.json`.
Stop it with `Ctrl+C`.

You can also run `run_job_monitor.bat`

