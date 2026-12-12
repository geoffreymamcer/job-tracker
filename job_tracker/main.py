"""Entry point: the whole n8n canvas, left to right.

    python -m job_tracker                 # "Run Manually": one run now
    python -m job_tracker --schedule      # "Every 12 Hours": runs now, then every 12h
    python -m job_tracker --dry-run       # fetch + score + print, no DB/email/sheet writes
    python -m job_tracker --only remotive,wwr
"""
from __future__ import annotations

import argparse
import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

from .config import Settings
from .models import Job
from .outputs import append_to_sheet, send_email
from .scoring import normalize_and_score
from .sources import SOURCES
from .store import JobStore

log = logging.getLogger("job_tracker")


def fetch_all(s: Settings, only: list[str] | None = None) -> list[Job]:
    """All fetch nodes in parallel, then "Merge All Sources" (append)."""
    selected = {k: f for k, f in SOURCES.items() if not only or k in only}
    merged: list[Job] = []
    with ThreadPoolExecutor(max_workers=len(selected) or 1) as pool:
        futures = {pool.submit(fn, s): name for name, fn in selected.items()}
        for fut in as_completed(futures):
            name = futures[fut]
            try:
                jobs = fut.result()
                log.info("%-14s %4d jobs", name, len(jobs))
                merged.extend(jobs)
            except Exception as e:  # continue on fail
                log.error("%-14s FAILED: %s", name, e)
    return merged


def run_once(dry_run: bool = False, only: list[str] | None = None) -> list[Job]:
    s = Settings.from_env()  # Prepare Run Context
    log.info("Run started %s", s.run_started_at.isoformat(timespec="seconds"))

    raw = fetch_all(s, only)
    scored = normalize_and_score(raw, s)
    log.info("Fetched %d, %d match your stack (score >= %d)", len(raw), len(scored), s.min_score)

    store = JobStore(s.db_path)
    try:
        new = store.filter_new(scored)  # Check New Job Listings
        log.info("%d are new since last run", len(new))
        if dry_run:
            for j in new:
                print(f"[{j.score:>2}] {j.title} | {j.company} | {j.location} | {j.source}\n     {j.url}")
            return new
        if not new:
            return new
        # The three branches after "Check New Job Listings"
        for name, step in (("email", send_email), ("sheet", append_to_sheet)):
            try:
                step(new, s)
            except Exception as e:
                log.error("%s step FAILED: %s", name, e)
        store.save(new)  # saved last, so a failed email doesn't lose jobs on the next run
        return new
    finally:
        store.close()


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="job_tracker", description="Portfolio & Mainstream Job Tracker")
    p.add_argument("--schedule", action="store_true", help="run now, then every --every hours")
    p.add_argument("--every", type=float, default=12, help="hours between runs (default 12)")
    p.add_argument("--dry-run", action="store_true", help="print matches, write nothing")
    p.add_argument("--only", help=f"comma list of sources: {','.join(SOURCES)}")
    p.add_argument("-v", "--verbose", action="store_true")
    a = p.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if a.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    only = [x.strip() for x in a.only.split(",")] if a.only else None

    if not a.schedule:
        run_once(a.dry_run, only)
        return
    while True:
        try:
            run_once(a.dry_run, only)
        except Exception:
            log.exception("Run crashed; will retry next cycle")
        nxt = datetime.now(timezone.utc).timestamp() + a.every * 3600
        log.info("Next run at %s", datetime.fromtimestamp(nxt).strftime("%Y-%m-%d %H:%M"))
        time.sleep(a.every * 3600)


if __name__ == "__main__":
    main()
