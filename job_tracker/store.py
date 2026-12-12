"""SQLite store: replaces "Check New Job Listings" + "Save New Jobs to Data Table"."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from .models import Job

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    job_key      TEXT PRIMARY KEY,
    fuzzy_key    TEXT,
    source       TEXT,
    title        TEXT,
    company      TEXT,
    url          TEXT,
    location     TEXT,
    salary       TEXT,
    job_type     TEXT,
    tags         TEXT,
    score        INTEGER,
    score_reasons TEXT,
    posted_at    TEXT,
    first_seen   TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_jobs_fuzzy ON jobs(fuzzy_key);
"""


class JobStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.executescript(SCHEMA)

    def filter_new(self, jobs: list[Job]) -> list[Job]:
        new = []
        for j in jobs:
            hit = self.db.execute(
                "SELECT 1 FROM jobs WHERE job_key = ? OR (fuzzy_key = ? AND company != '')",
                (j.job_key, j.fuzzy_key),
            ).fetchone()
            if not hit:
                new.append(j)
        return new

    def save(self, jobs: list[Job]) -> None:
        self.db.executemany(
            """INSERT OR IGNORE INTO jobs
               (job_key, fuzzy_key, source, title, company, url, location, salary, job_type,
                tags, score, score_reasons, posted_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            [
                (j.job_key, j.fuzzy_key, j.source, j.title, j.company, j.url, j.location, j.salary,
                 j.job_type, ", ".join(j.tags), j.score, ", ".join(j.score_reasons),
                 j.posted_at.isoformat() if j.posted_at else None)
                for j in jobs
            ],
        )
        self.db.commit()

    def close(self) -> None:
        self.db.close()
