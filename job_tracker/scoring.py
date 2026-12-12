"""Normalize & Score Portfolio Fit.

Edit the weights below to match your stack. A job's score is the sum of the
skill hits plus the location bonus/penalty; jobs under MIN_SCORE are dropped.
"""
from __future__ import annotations

import re
from datetime import timedelta

from .config import Settings
from .models import Job

# (label, regex, points). Title hits count double.
SKILLS: list[tuple[str, str, int]] = [
    ("n8n", r"\bn8n\b", 5),
    ("AI agents", r"\bai agents?\b|\bagentic\b|\bllms?\b|\bgpt\b|\bclaude\b|\bopenai\b", 3),
    ("Voice AI", r"\bvoice ai\b|\bvapi\b|\bretell\b|\bvoice agents?\b|\bconversational ai\b", 3),
    ("Shopify", r"\bshopify\b", 2),
    ("API", r"\bapis?\b|\bwebhooks?\b|\bintegrations?\b|\brest\b", 1),
    ("automation", r"\bautomation\b|\bworkflows?\b|\bzapier\b|\bmake\.com\b", 2),
    ("code", r"\bpython\b|\bjavascript\b|\bnode\.?js\b|\btypescript\b", 1),
]

GOOD_LOCATIONS = r"worldwide|anywhere|global|philippines|\bph\b|apac|asia|remote\s*$"
BAD_LOCATIONS = r"\bus only\b|usa only|united states only|must be (based|located) in the us|eu only|uk only"


def score(job: Job) -> Job:
    title = job.title.lower()
    body = f"{job.description} {' '.join(job.tags)}".lower()
    total, reasons = 0, []
    for label, pattern, pts in SKILLS:
        if re.search(pattern, title):
            total += pts * 2
            reasons.append(label)
        elif re.search(pattern, body):
            total += pts
            reasons.append(label)

    loc = f"{job.location} {job.description[:500]}".lower()
    if re.search(BAD_LOCATIONS, loc):
        total -= 4
        reasons.append("location-restricted")
    elif re.search(GOOD_LOCATIONS, job.location.lower() or "remote"):
        total += 2
        reasons.append("worldwide/PH ok")

    job.score, job.score_reasons = total, reasons
    return job


def normalize_and_score(jobs: list[Job], s: Settings) -> list[Job]:
    cutoff = s.run_started_at - timedelta(days=s.max_age_days)
    seen_urls, seen_fuzzy, out = set(), set(), []
    for j in jobs:
        j.title, j.company, j.url = j.title.strip(), j.company.strip(), j.url.strip()
        if not j.title or not j.url:
            continue
        if j.posted_at and j.posted_at < cutoff:
            continue
        # dedupe within this run (the same job often appears in several sources)
        if j.job_key in seen_urls or (j.company and j.fuzzy_key in seen_fuzzy):
            continue
        seen_urls.add(j.job_key)
        seen_fuzzy.add(j.fuzzy_key)
        score(j)
        if j.score >= s.min_score:
            out.append(j)
    return sorted(out, key=lambda j: j.score, reverse=True)
