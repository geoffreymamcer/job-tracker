"""Settings, read from environment variables (or a .env file next to the project).

This replaces the "Prepare Run Context" node: everything the run needs is collected here once.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    """Tiny .env loader so python-dotenv isn't required. Real env vars win."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _list(name: str, default: str) -> list[str]:
    return [x.strip() for x in os.getenv(name, default).split(",") if x.strip()]


@dataclass
class Settings:
    # Search terms used by the API sources and Serper
    keywords: list[str] = field(default_factory=list)
    # Minimum fit score for a job to be kept
    min_score: int = 4
    # Only keep jobs posted within this many days (when the source gives a date)
    max_age_days: int = 14
    http_timeout: int = 25

    # Storage (replaces the n8n "Portfolio_Job_Listings" Data Table)
    db_path: Path = PROJECT_ROOT / "data" / "jobs.db"

    # Sources
    n8n_community_url: str = "https://community.n8n.io/c/jobs/l/latest.json"
    wwr_feeds: list[str] = field(default_factory=list)
    jobicy_tags: list[str] = field(default_factory=list)
    serper_api_key: str = ""
    serper_sites: list[str] = field(default_factory=list)
    serper_terms: list[str] = field(default_factory=list)

    # Gmail digest
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 465
    smtp_user: str = ""
    smtp_password: str = ""  # a Gmail App Password, not your normal password
    email_to: list[str] = field(default_factory=list)

    # Google Sheets
    google_service_account_file: str = ""
    google_sheet_id: str = ""
    google_sheet_tab: str = "Jobs"

    run_started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @classmethod
    def from_env(cls) -> "Settings":
        _load_dotenv(PROJECT_ROOT / ".env")
        return cls(
            keywords=_list("JOB_KEYWORDS", "n8n,ai automation,ai agent,voice ai,shopify,api integration"),
            min_score=int(os.getenv("MIN_SCORE", "4")),
            max_age_days=int(os.getenv("MAX_AGE_DAYS", "14")),
            http_timeout=int(os.getenv("HTTP_TIMEOUT", "25")),
            db_path=Path(os.getenv("DB_PATH", str(PROJECT_ROOT / "data" / "jobs.db"))),
            n8n_community_url=os.getenv("N8N_COMMUNITY_URL", "https://community.n8n.io/c/jobs/l/latest.json"),
            wwr_feeds=_list(
                "WWR_FEEDS",
                "https://weworkremotely.com/categories/remote-programming-jobs.rss,"
                "https://weworkremotely.com/categories/remote-back-end-programming-jobs.rss,"
                "https://weworkremotely.com/categories/remote-full-stack-programming-jobs.rss",
            ),
            jobicy_tags=_list("JOBICY_TAGS", "n8n,automation"),
            serper_api_key=os.getenv("SERPER_API_KEY", ""),
            serper_sites=_list(
                "SERPER_SITES",
                "linkedin.com/jobs,indeed.com,onlinejobs.ph,dynamitejobs.com,powertofly.com,"
                "remotehub.com,crossover.com,themuse.com,wellfound.com",
            ),
            serper_terms=_list("SERPER_TERMS", "n8n,\"ai automation\",\"ai agent\",\"voice ai\""),
            smtp_host=os.getenv("SMTP_HOST", "smtp.gmail.com"),
            smtp_port=int(os.getenv("SMTP_PORT", "465")),
            smtp_user=os.getenv("SMTP_USER", ""),
            smtp_password=os.getenv("SMTP_PASSWORD", ""),
            email_to=_list("EMAIL_TO", os.getenv("SMTP_USER", "")),
            google_service_account_file=os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE", ""),
            google_sheet_id=os.getenv("GOOGLE_SHEET_ID", ""),
            google_sheet_tab=os.getenv("GOOGLE_SHEET_TAB", "Jobs"),
        )
