# Portfolio & Mainstream Job Tracker (Python)

A code version of the n8n workflow "Portfolio & Mainstream Job Listings Tracker".
Every 12 hours (or on demand) it pulls remote roles from several boards, scores them
against your n8n / AI agents / Voice AI / Shopify / API stack, drops anything already
seen, then emails a digest and appends the new rows to a Google Sheet.

## n8n node → code

| n8n node | Code |
|---|---|
| Every 12 Hours / Run Manually | `python -m job_tracker --schedule` / `python -m job_tracker` |
| Prepare Run Context | `config.Settings.from_env()` |
| Fetch n8n Community Jobs | `sources.fetch_n8n_community` (Discourse JSON) |
| Fetch Remotive Jobs | `sources.fetch_remotive` |
| Fetch We Work Remotely RSS | `sources.fetch_wwr` |
| Fetch RemoteOK Jobs | `sources.fetch_remoteok` |
| Fetch Jobicy n8n / Automation Jobs | `sources.fetch_jobicy` (one call per tag in `JOBICY_TAGS`) |
| Fetch Himalayas Jobs | `sources.fetch_himalayas` |
| Build Mainstream & Niche Queries → Search Mainstream Boards (Serper) | `sources.build_serper_queries` → `sources.fetch_serper` |
| Merge All Sources | `main.fetch_all` (all sources in parallel, a failing one is skipped) |
| Normalize & Score Portfolio Fit | `scoring.normalize_and_score` |
| Check New Job Listings / Save New Jobs to Data Table | `store.JobStore` (SQLite at `data/jobs.db`) |
| Build Job Digest Email → Send Job Alert Digest | `outputs.build_digest` → `outputs.send_email` (Gmail SMTP) |
| Map Job for Google Sheet → Append New Jobs to Google Sheet | `outputs.map_for_sheet` → `outputs.append_to_sheet` (gspread) |

## Setup (Windows, PowerShell)

```powershell
cd job-tracker
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env      # then fill in the keys
python -m job_tracker --dry-run   # fetch + score + print, writes nothing
python -m job_tracker             # real run
```

Keys you need in `.env`:

- **SERPER_API_KEY** from serper.dev, for LinkedIn, Indeed, OnlineJobs.ph, Dynamite Jobs, PowerToFly, RemoteHub, Crossover, The Muse and Wellfound. Without it those boards are skipped.
- **SMTP_USER / SMTP_PASSWORD / EMAIL_TO** for the Gmail digest. `SMTP_PASSWORD` is a Gmail App Password (needs 2-Step Verification on).
- **GOOGLE_SERVICE_ACCOUNT_FILE / GOOGLE_SHEET_ID** for the sheet. Create a service account in Google Cloud, enable the Sheets API, download its JSON key, and share the sheet with the account's `client_email` as Editor.

Any of email or sheet can be left blank; that step is just skipped.

## Running every 12 hours

Pick one:

- Leave it running: `python -m job_tracker --schedule` (runs now, then every 12h).
- Windows Task Scheduler (better, survives reboots):
  ```powershell
  schtasks /Create /TN "JobTracker" /SC HOURLY /MO 12 /TR "C:\path\to\job-tracker\.venv\Scripts\python.exe -m job_tracker" /ST 08:00
  ```
  Set "Start in" to the job-tracker folder in the task's properties so it finds `.env`.
- Linux/macOS cron: `0 */12 * * * cd /path/to/job-tracker && .venv/bin/python -m job_tracker`
- GitHub Actions (included, see below): runs in the cloud, so your PC can stay off.

## GitHub Actions

`.github/workflows/job-tracker.yml` runs the tracker at 00:00 and 12:00 UTC (8 AM and 8 PM in the Philippines), and has a **Run workflow** button in the Actions tab with a dry-run checkbox. After each real run it commits `data/jobs.db` back to the repo so already-seen jobs are never sent twice.

Add these under **Settings → Secrets and variables → Actions → Secrets**:

| Secret | Value |
|---|---|
| `SERPER_API_KEY` | your serper.dev key |
| `SMTP_USER` | your Gmail address |
| `SMTP_PASSWORD` | a Gmail App Password |
| `EMAIL_TO` | where the digest goes (comma-separated for several) |
| `GOOGLE_SHEET_ID` | the long id in the sheet's URL, between `/d/` and `/edit` |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | the whole contents of the service account JSON key file |

Optional **Variables** (same page, Variables tab): `JOB_KEYWORDS`, `MIN_SCORE`, `MAX_AGE_DAYS`.

The repo should stay private, since `data/jobs.db` lists the jobs you've been sent.

## Tuning

- Scoring weights and location rules are at the top of `job_tracker/scoring.py`. Title hits count double; "US only"-style restrictions get −4; worldwide / Philippines / APAC get +2.
- `MIN_SCORE` (default 4) is the cut-off. `MAX_AGE_DAYS` (default 14) drops old posts.
- `python -m job_tracker --only remotive,wwr --dry-run` tests one source at a time.

## Tests

```
pip install pytest
python -m pytest tests -q
```

The tests feed every source a canned response, so they run offline.
