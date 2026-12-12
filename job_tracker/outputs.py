"""Build Job Digest Email -> Send Job Alert Digest, and Map Job -> Append to Google Sheet."""
from __future__ import annotations

import html
import logging
import smtplib
from email.message import EmailMessage

from .config import Settings
from .models import Job

log = logging.getLogger(__name__)

SHEET_COLUMNS = [
    "first_seen", "score", "title", "company", "location", "salary", "job_type",
    "source", "url", "score_reasons", "posted_at", "status",
]


def build_digest(jobs: list[Job], s: Settings) -> tuple[str, str, str]:
    """Returns (subject, plain_text, html)."""
    when = s.run_started_at.strftime("%b %d, %H:%M UTC")
    subject = f"Job Tracker: {len(jobs)} new n8n / AI Automation role{'s' if len(jobs) != 1 else ''} ({when})"

    text_lines, rows = [], []
    for j in jobs:
        meta = " · ".join(x for x in [j.company, j.location, j.salary, j.source] if x)
        text_lines.append(f"[{j.score}] {j.title}\n    {meta}\n    {j.url}\n")
        e = html.escape
        rows.append(
            f"<tr><td style='padding:8px;font-weight:bold;color:#0a7'>{j.score}</td>"
            f"<td style='padding:8px'><a href='{e(j.url)}' style='font-weight:bold'>{e(j.title)}</a><br>"
            f"<span style='color:#555'>{e(meta)}</span><br>"
            f"<span style='color:#888;font-size:12px'>{e(', '.join(j.score_reasons))}</span></td></tr>"
        )
    body_html = (
        f"<div style='font-family:Arial,sans-serif;max-width:720px'>"
        f"<h2>{len(jobs)} new roles matched your stack</h2>"
        f"<table style='border-collapse:collapse;width:100%'>{''.join(rows)}</table></div>"
    )
    return subject, "\n".join(text_lines), body_html


def send_email(jobs: list[Job], s: Settings) -> bool:
    if not (s.smtp_user and s.smtp_password and s.email_to):
        log.warning("Email: SMTP_USER / SMTP_PASSWORD / EMAIL_TO not set, skipping")
        return False
    subject, text, body_html = build_digest(jobs, s)
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, s.smtp_user, ", ".join(s.email_to)
    msg.set_content(text)
    msg.add_alternative(body_html, subtype="html")
    with smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=30) as smtp:
        smtp.login(s.smtp_user, s.smtp_password)
        smtp.send_message(msg)
    log.info("Email: sent digest with %d jobs to %s", len(jobs), ", ".join(s.email_to))
    return True


def map_for_sheet(j: Job, s: Settings) -> list:
    row = j.to_row()
    row["first_seen"] = s.run_started_at.strftime("%Y-%m-%d %H:%M")
    row["status"] = "New"
    return [row.get(c, "") for c in SHEET_COLUMNS]


def append_to_sheet(jobs: list[Job], s: Settings) -> bool:
    if not (s.google_service_account_file and s.google_sheet_id):
        log.warning("Sheets: GOOGLE_SERVICE_ACCOUNT_FILE / GOOGLE_SHEET_ID not set, skipping")
        return False
    import gspread  # imported lazily so the rest works without it

    gc = gspread.service_account(filename=s.google_service_account_file)
    sh = gc.open_by_key(s.google_sheet_id)
    try:
        ws = sh.worksheet(s.google_sheet_tab)
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet(s.google_sheet_tab, rows=1000, cols=len(SHEET_COLUMNS))
    if not ws.row_values(1):
        ws.append_row(SHEET_COLUMNS)
    ws.append_rows([map_for_sheet(j, s) for j in jobs], value_input_option="USER_ENTERED")
    log.info("Sheets: appended %d rows", len(jobs))
    return True
